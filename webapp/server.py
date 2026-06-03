"""Zero-dependency web server for Tarot Arcana.

Wraps the pure-Python engine so a browser UI can:
  * browse every card           -> GET  /api/cards
  * watch an AI vs AI game       -> POST /api/watch   (returns an animatable timeline)
  * play against the computer    -> POST /api/new + GET /api/state + POST /api/act

Play mode runs each game on a worker thread; the human's turns are driven by a
``HumanPolicy`` whose hooks block until the frontend posts a decision.

Run:  python -m webapp.server   (then open http://localhost:8000)
"""

from __future__ import annotations

import json
import os
import queue
import random
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from tarot_arcana.cards import build_deck
from tarot_arcana.game import Game
from tarot_arcana.ai import SkilledPolicy, NaivePolicy, HumanPolicy
from tarot_arcana.serialize import all_cards, state_dict

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


# --------------------------------------------------------------------------- #
# Watch mode: record an AI vs AI game into a timeline of frames
# --------------------------------------------------------------------------- #
def simulate_timeline(seed: int, skilled_a=True, skilled_b=True) -> dict:
    rng = random.Random(seed)
    frames: list[dict] = []

    def recorder(game, note, phase):
        frames.append({
            "note": note,
            "phase": phase,
            "state": state_dict(game.s, reveal=(True, True)),
        })

    def make(skilled):
        return SkilledPolicy(rng) if skilled else NaivePolicy(rng)

    policies = [make(skilled_a), make(skilled_b)]
    game = Game([build_deck(), build_deck()], policies, rng=rng, recorder=recorder)
    winner = game.play()
    # final frame
    frames.append({
        "note": f"Player {winner} wins!",
        "phase": "gameover",
        "state": state_dict(game.s, reveal=(True, True)),
    })
    return {"frames": frames, "winner": winner}


# --------------------------------------------------------------------------- #
# Play mode: a live, human-interactive session on a worker thread
# --------------------------------------------------------------------------- #
class Session:
    def __init__(self, human_seat: int, opponent: str, seed: int):
        self.id = uuid.uuid4().hex
        self.human_seat = human_seat
        self.events: list[str] = []
        self.pending: dict | None = None       # current decision request for the human
        self._response: queue.Queue = queue.Queue()
        self._ready = threading.Event()         # set whenever pending changes / game ends
        self.winner: int | None = None
        self.lock = threading.Lock()

        rng = random.Random(seed)
        ai_cls = SkilledPolicy if opponent == "skilled" else NaivePolicy
        human = HumanPolicy(self, rng)
        ai = ai_cls(rng)
        policies = [None, None]
        policies[human_seat] = human
        policies[1 - human_seat] = ai
        self.game = Game([build_deck(), build_deck()], policies, rng=rng,
                         recorder=self._record)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    # ---- engine callbacks ---- #
    def _record(self, game, note, phase):
        with self.lock:
            self.events.append(note)
            self.events = self.events[-200:]

    def _run(self):
        try:
            self.winner = self.game.play()
        except Exception as exc:  # surface engine crashes to the client log
            with self.lock:
                self.events.append(f"[engine error] {exc!r}")
            self.winner = -1
        with self.lock:
            self.pending = None
        self._ready.set()

    # ---- HumanPolicy bridge ---- #
    def ask(self, request: dict) -> dict:
        """Called from the game thread. Publish a decision request and block."""
        with self.lock:
            self.pending = request
        self._ready.set()
        response = self._response.get()      # blocks the game thread
        with self.lock:
            self.pending = None
        return response

    def answer(self, decision: dict):
        self._response.put(decision)

    # ---- snapshot for the client ---- #
    def snapshot(self) -> dict:
        with self.lock:
            pending = self.pending
            events = list(self.events)
        st = state_dict(self.game.s, reveal=(self.human_seat == 0, self.human_seat == 1),
                        human_seat=self.human_seat)
        return {
            "state": st,
            "pending": pending,
            "events": events,
            "winner": self.winner,
            "gameOver": self.winner is not None,
        }


SESSIONS: dict[str, Session] = {}


# --------------------------------------------------------------------------- #
# HTTP handler
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet console
        pass

    # ---- helpers ---- #
    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path, content_type):
        try:
            with open(path, "rb") as f:
                body = f.read()
        except FileNotFoundError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    # ---- routing ---- #
    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path
        if route == "/" or route == "/index.html":
            return self._send_file(os.path.join(STATIC_DIR, "index.html"), "text/html; charset=utf-8")
        if route == "/app.js":
            return self._send_file(os.path.join(STATIC_DIR, "app.js"), "application/javascript; charset=utf-8")
        if route == "/styles.css":
            return self._send_file(os.path.join(STATIC_DIR, "styles.css"), "text/css; charset=utf-8")
        if route == "/api/cards":
            return self._send_json({"cards": all_cards()})
        if route == "/api/state":
            sid = parse_qs(parsed.query).get("sid", [None])[0]
            sess = SESSIONS.get(sid)
            if not sess:
                return self._send_json({"error": "no such session"}, 404)
            return self._send_json(sess.snapshot())
        self.send_error(404)

    def do_POST(self):
        parsed = urlparse(self.path)
        route = parsed.path
        body = self._read_body()
        if route == "/api/watch":
            seed = int(body.get("seed", random.randint(1, 10 ** 9)))
            mode = body.get("mode", "skilled-skilled")
            sa = not mode.startswith("naive")
            sb = not mode.endswith("naive")
            result = simulate_timeline(seed, sa, sb)
            result["seed"] = seed
            return self._send_json(result)
        if route == "/api/new":
            human_seat = int(body.get("humanSeat", 0))
            opponent = body.get("opponent", "skilled")
            seed = int(body.get("seed", random.randint(1, 10 ** 9)))
            sess = Session(human_seat, opponent, seed)
            SESSIONS[sess.id] = sess
            return self._send_json({"sid": sess.id})
        if route == "/api/act":
            sid = parse_qs(parsed.query).get("sid", [None])[0]
            sess = SESSIONS.get(sid)
            if not sess:
                return self._send_json({"error": "no such session"}, 404)
            sess.answer(body)
            return self._send_json({"ok": True})
        self.send_error(404)


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Tarot Arcana UI running at http://localhost:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
