"use strict";

/* ============================ tiny DOM helpers ============================ */
function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "html") node.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined) node.setAttribute(k, v);
  }
  for (const c of [].concat(children)) {
    if (c == null) continue;
    node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return node;
}
const $ = (sel) => document.querySelector(sel);
const api = {
  get: (url) => fetch(url).then((r) => r.json()),
  post: (url, body) => fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  }).then((r) => r.json()),
};
function toast(msg) {
  const t = el("div", { class: "toast" }, msg);
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 2200);
}
const suitClass = (s) => "suit-" + s;

/* ============================ tab switching ============================ */
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    tab.classList.add("active");
    $("#view-" + tab.dataset.tab).classList.add("active");
    if (tab.dataset.tab === "cards") Cards.ensureLoaded();
  });
});

/* ============================ card rendering ============================ */
function toRoman(n) {
  if (n === 0) return "0";
  const map = [[10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]];
  let out = "";
  for (const [v, sym] of map) while (n >= v) { out += sym; n -= v; }
  return out;
}
const COURT_BADGE = { Page: "P", Knight: "N", Queen: "Q", King: "K" };

function cardBadge(card) {
  if (card.type === "Invocation") return toRoman(card.value);
  if (card.type === "Court") return COURT_BADGE[card.name.split(" ")[0]] || "\u2726";
  return String(card.value); // Familiar pip value
}
function typeLine(card) {
  if (card.type === "Invocation") return "Major Arcana";
  const lead = card.type === "Court" ? card.name.split(" ")[0] : "Familiar";
  return lead + " \u2014 " + card.suit;
}

function fullCard(card, opts = {}) {
  const ptBox = card.isUnit
    ? el("div", { class: "tc-pt" }, [
        el("span", { class: "atk" }, String(card.attack)),
        document.createTextNode(" / "),
        el("span", { class: "hp" }, String(card.health)),
      ])
    : null;
  const node = el("div", { class: "tcard " + suitClass(card.suit) + (opts.actionable ? " actionable" : "") }, [
    el("div", { class: "tc-inner" }, [
      el("div", { class: "tc-header" }, [
        el("span", { class: "tc-name" }, card.name),
        el("span", { class: "tc-cost" }, String(card.cost)),
      ]),
      el("div", { class: "tc-art" }, [el("span", { class: "tc-sym" }, card.symbol)]),
      el("div", { class: "tc-type" }, [
        el("span", { class: "tc-typename" }, typeLine(card)),
        el("span", { class: "tc-badge" }, cardBadge(card)),
      ]),
      el("div", { class: "tc-text" }, [
        el("p", { class: "tc-rules" }, card.text || ""),
        ptBox,
      ]),
    ]),
  ]);
  if (opts.onClick) node.addEventListener("click", opts.onClick);
  return node;
}

function miniCard(perm, opts = {}) {
  const cls = ["mini", suitClass(perm.suit)];
  if (perm.summoningSick) cls.push("sick");
  if (perm.stunned) cls.push("stunned");
  if (opts.selectable) cls.push("selectable");
  if (opts.selected) cls.push("selected");
  if (opts.attacking) cls.push("attacking");
  const badge = perm.stunned ? "\u{1F4A4}" : (perm.summoningSick ? "\u23F3" : null);
  const node = el("div", { class: cls.join(" "), title: perm.text }, [
    badge ? el("span", { class: "badge" }, badge) : null,
    el("div", { class: "m-sym" }, perm.symbol),
    el("div", { class: "m-name" }, perm.name),
    el("div", { class: "m-stats" }, [
      el("span", { class: "atk" }, String(perm.attack)),
      el("span", { class: "hp" }, perm.health + "/" + perm.maxHealth),
    ]),
    el("div", { class: "m-kw" }, (perm.keywords || []).join(" ")),
  ]);
  if (opts.onClick) node.addEventListener("click", opts.onClick);
  return node;
}

/* ============================ Cards view ============================ */
const Cards = (() => {
  let all = [];
  let loaded = false;
  let typeFilter = "all", suitFilter = "all", query = "";

  function render() {
    const grid = $("#cardGrid");
    grid.innerHTML = "";
    all
      .filter((c) => typeFilter === "all" || c.type === typeFilter)
      .filter((c) => suitFilter === "all" || c.suit === suitFilter)
      .filter((c) => !query || c.name.toLowerCase().includes(query) || (c.text || "").toLowerCase().includes(query))
      .forEach((c) => grid.appendChild(fullCard(c)));
  }

  async function ensureLoaded() {
    if (loaded) return;
    const data = await api.get("/api/cards");
    all = data.cards;
    loaded = true;
    render();
  }

  $("#cardSearch").addEventListener("input", (e) => { query = e.target.value.toLowerCase(); render(); });
  $("#typeFilter").addEventListener("click", (e) => {
    if (!e.target.dataset.type) return;
    $("#typeFilter .chip.active").classList.remove("active");
    e.target.classList.add("active");
    typeFilter = e.target.dataset.type; render();
  });
  $("#suitFilter").addEventListener("click", (e) => {
    if (!e.target.dataset.suit) return;
    $("#suitFilter .chip.active").classList.remove("active");
    e.target.classList.add("active");
    suitFilter = e.target.dataset.suit; render();
  });

  return { ensureLoaded };
})();
Cards.ensureLoaded();

/* ============================ shared board ============================ */
function findPerm(state, uid) {
  for (const pl of state.players) for (const p of pl.board) if (p.uid === uid) return p;
  return null;
}

function renderStrip(state, seat, opts) {
  const pl = state.players[seat];
  const you = seat === opts.perspective;
  const isActive = state.active === seat && state.winner === null;
  const head = el("div", { class: "player-head" }, [
    el("div", { class: "who" + (you ? " you" : "") }, you ? "You" : "Opponent"),
    el("div", { class: "spirit" }, [el("span", { class: "heart" }, "\u2665"), " " + pl.spirit]),
    pl.shield > 0 ? el("div", { class: "shield-badge" }, "\u{1F6E1} " + pl.shield) : null,
    el("div", { class: "pips" }, [
      el("span", {}, [el("b", {}, String(pl.fontCount)), " Fonts"]),
      el("span", {}, [el("b", {}, String(pl.handCount)), " Hand"]),
      el("span", {}, [el("b", {}, String(pl.deckCount)), " Deck"]),
      el("span", {}, [el("b", {}, String(pl.aetherCount)), " Aether"]),
    ]),
  ]);
  const fonts = el("div", { class: "fonts" },
    Object.entries(pl.fontColors).map(([s, n]) => el("div", { class: "font-pip" }, s + " \u00D7" + n)));

  const minis = pl.board.length
    ? pl.board.map((perm) => {
        const o = opts.miniOpts ? opts.miniOpts(perm, seat) : {};
        return miniCard(perm, o);
      })
    : [el("div", { class: "empty-row" }, "no Familiars in play")];
  const battlerow = el("div", { class: "battlerow" }, minis);

  const strip = el("div", { class: "player-strip" + (isActive ? " active-turn" : "") }, [head, fonts, battlerow]);

  // revealed hand (your hand in play; both in watch)
  if (opts.showHands && pl.hand) {
    const hand = el("div", { class: "hand" },
      pl.hand.map((c, i) => {
        const ho = opts.handOpts ? opts.handOpts(c, i, seat) : {};
        return fullCard(c, ho);
      }));
    strip.appendChild(el("div", { class: "hand-zone" }, [
      el("h4", {}, (you ? "Your" : "Opponent's") + " hand"), hand,
    ]));
  }
  return strip;
}

function renderBoard(container, state, opts) {
  const persp = opts.perspective;
  const other = 1 - persp;
  container.innerHTML = "";
  const banner = el("div", { class: "turn-banner" }, [
    "Turn " + state.turn + " \u2014 ",
    el("span", { class: "phase" }, state.active === persp ? "your move" : "opponent's move"),
  ]);
  const board = el("div", { class: "board" }, [
    renderStrip(state, other, opts),
    banner,
    renderStrip(state, persp, opts),
  ]);
  container.appendChild(board);
}

function renderLog(events) {
  const entries = (events || []).slice(-40);
  return el("div", { class: "log" }, entries.map((e) => el("div", { class: "entry" }, e)));
}

/* ============================ Watch view ============================ */
const Watch = (() => {
  let frames = [], idx = 0, timer = null, winner = null;

  function show(i) {
    idx = Math.max(0, Math.min(frames.length - 1, i));
    const f = frames[idx];
    const container = $("#watchBoard");
    container.innerHTML = "";
    if (winner !== null && idx === frames.length - 1) {
      container.appendChild(el("div", { class: "banner win" }, "Player " + winner + " wins!"));
    }
    renderBoard(container, f.state, { perspective: 0, showHands: true });
    container.appendChild(el("div", { class: "turn-banner" }, [el("span", { class: "phase" }, f.note)]));
    container.appendChild(renderLog(frames.slice(0, idx + 1).map((x) => x.note)));
    $("#wProgress").textContent = `Step ${idx + 1} / ${frames.length}`;
  }

  function stop() { if (timer) { clearInterval(timer); timer = null; $("#wPlay").innerHTML = "&#9654; Play"; } }
  function play() {
    if (timer) { stop(); return; }
    $("#wPlay").innerHTML = "&#10073;&#10073; Pause";
    const speed = parseInt($("#wSpeed").value, 10);
    timer = setInterval(() => {
      if (idx >= frames.length - 1) { stop(); return; }
      show(idx + 1);
    }, speed);
  }

  async function start() {
    stop();
    const btn = $("#watchStart");
    btn.disabled = true; btn.textContent = "Simulating\u2026";
    const seedInput = $("#watchSeed").value;
    const body = { mode: $("#watchMode").value };
    if (seedInput) body.seed = parseInt(seedInput, 10);
    const data = await api.post("/api/watch", body);
    frames = data.frames; winner = data.winner; idx = 0;
    $("#watchSeed").value = data.seed;
    $("#watchPlayback").hidden = false;
    btn.disabled = false; btn.textContent = "New Simulation";
    show(0);
    play();
  }

  $("#watchStart").addEventListener("click", start);
  $("#wPlay").addEventListener("click", play);
  $("#wStepFwd").addEventListener("click", () => { stop(); show(idx + 1); });
  $("#wStepBack").addEventListener("click", () => { stop(); show(idx - 1); });
  return {};
})();

/* ============================ Play view ============================ */
const Play = (() => {
  let sid = null, humanSeat = 0;
  let poll = null;
  let lastStateKey = "", lastPendingKey = "";
  let attackerSel = new Set();
  let blockAssign = {}; // attackerUid -> blockerUid

  function miniOpts(pending) {
    return (perm, seat) => {
      if (!pending) return {};
      if (pending.type === "attackers" && seat === humanSeat && pending.candidates.includes(perm.uid)) {
        return {
          selectable: true,
          selected: attackerSel.has(perm.uid),
          attacking: attackerSel.has(perm.uid),
          onClick: () => {
            if (attackerSel.has(perm.uid)) attackerSel.delete(perm.uid);
            else attackerSel.add(perm.uid);
            rebuildPanel(currentSnap);
            renderBoard($("#playBoard"), currentSnap.state, { perspective: humanSeat, showHands: true, miniOpts: miniOpts(pending), handOpts: handOpts(pending) });
          },
        };
      }
      return {};
    };
  }

  function handOpts(pending) {
    return (card, i, seat) => {
      if (pending && pending.type === "channel" && seat === humanSeat) {
        return { actionable: true, onClick: () => act({ handIndex: i }) };
      }
      return {};
    };
  }

  let currentSnap = null;

  function rebuildPanel(snap) {
    const panel = $("#actionPanel");
    panel.innerHTML = "";
    const pending = snap.pending;
    const state = snap.state;

    if (snap.gameOver) {
      const won = snap.winner === humanSeat;
      panel.appendChild(el("div", { class: "banner " + (won ? "win" : "lose") },
        won ? "Victory! You won the duel." : "Defeat. The opponent prevailed."));
      panel.appendChild(el("button", { class: "btn primary", onclick: reset }, "New Duel"));
      panel.appendChild(renderLog(snap.events));
      return;
    }

    if (!pending) {
      panel.appendChild(el("div", { class: "waiting" }, "Opponent is thinking\u2026"));
      panel.appendChild(renderLog(snap.events));
      return;
    }

    if (pending.type === "mulligan") {
      panel.appendChild(el("div", { class: "prompt" },
        "Opening hand" + (pending.mulligans ? ` (mulligan #${pending.mulligans})` : "") + " \u2014 keep it?"));
      panel.appendChild(el("div", { class: "action-list" }, [
        el("button", { class: "btn primary", onclick: () => act({ keep: true }) }, "Keep"),
        el("button", { class: "btn", onclick: () => act({ keep: false }) }, "Mulligan"),
      ]));
    } else if (pending.type === "channel") {
      panel.appendChild(el("div", { class: "prompt" }, "Channel a card as a Font (click a card in your hand), or skip."));
      panel.appendChild(el("div", { class: "action-list" }, [
        el("button", { class: "btn", onclick: () => act({ handIndex: null }) }, "Skip channel"),
      ]));
    } else if (pending.type === "action") {
      panel.appendChild(el("div", { class: "prompt" }, "Main phase \u2014 choose a play."));
      const list = el("div", { class: "action-list" },
        pending.actions.map((a) => el("button", {
          class: "btn" + (a.kind === "pass" ? "" : " primary"),
          onclick: () => act({ actionIndex: a.index }),
        }, a.label + (a.cardCost != null && a.kind !== "pass" ? `  (${a.cardCost})` : ""))));
      panel.appendChild(list);
    } else if (pending.type === "attackers") {
      panel.appendChild(el("div", { class: "prompt" }, "Declare attackers \u2014 click your ready Familiars, then confirm."));
      panel.appendChild(el("div", { class: "action-list" }, [
        el("button", { class: "btn primary", onclick: () => { const uids = [...attackerSel]; attackerSel = new Set(); act({ uids }); } },
          "Attack with " + attackerSel.size),
        el("button", { class: "btn", onclick: () => { attackerSel = new Set(); act({ uids: [] }); } }, "No attack"),
      ]));
    } else if (pending.type === "blocks") {
      panel.appendChild(el("div", { class: "prompt" }, "Declare blockers \u2014 assign your Familiars to incoming attackers."));
      const myBlockers = state.players[humanSeat].board.filter((b) => !b.stunned);
      const rows = pending.attackers.map((auid) => {
        const atk = findPerm(state, auid);
        const used = new Set(Object.entries(blockAssign).filter(([k]) => k != String(auid)).map(([, v]) => v).filter(Boolean));
        const sel = el("select", { class: "input", onchange: (e) => { blockAssign[auid] = e.target.value || null; rebuildPanel(currentSnap); } }, [
          el("option", { value: "" }, "\u2014 no block \u2014"),
          ...myBlockers.map((b) => {
            const o = el("option", { value: String(b.uid) }, `${b.name} (${b.attack}/${b.health})`);
            if (used.has(String(b.uid))) o.disabled = true;
            if (blockAssign[auid] === String(b.uid)) o.selected = true;
            return o;
          }),
        ]);
        return el("div", { class: "block-row" }, [
          el("span", {}, `${atk ? atk.name : "?"} (${atk ? atk.attack : "?"} dmg)`),
          el("span", { class: "vs" }, "blocked by"),
          sel,
        ]);
      });
      panel.appendChild(el("div", { class: "block-assign" }, rows));
      panel.appendChild(el("button", {
        class: "btn primary", onclick: () => {
          const assignments = {};
          for (const [k, v] of Object.entries(blockAssign)) if (v) assignments[k] = parseInt(v, 10);
          blockAssign = {};
          act({ assignments });
        },
      }, "Confirm blocks"));
    }
    panel.appendChild(renderLog(snap.events));
  }

  async function act(decision) {
    if (!sid) return;
    await api.post("/api/act?sid=" + sid, decision);
    lastPendingKey = ""; // force panel refresh on next poll
    setTimeout(tick, 120);
  }

  async function tick() {
    if (!sid) return;
    const snap = await api.get("/api/state?sid=" + sid);
    if (snap.error) return;
    currentSnap = snap;
    const stateKey = JSON.stringify(snap.state) + snap.gameOver;
    const pendingKey = JSON.stringify(snap.pending) + snap.gameOver + snap.events.length;
    if (stateKey !== lastStateKey) {
      renderBoard($("#playBoard"), snap.state, {
        perspective: humanSeat, showHands: true,
        miniOpts: miniOpts(snap.pending), handOpts: handOpts(snap.pending),
      });
      lastStateKey = stateKey;
    }
    if (pendingKey !== lastPendingKey) {
      rebuildPanel(snap);
      lastPendingKey = pendingKey;
    }
  }

  async function start() {
    humanSeat = parseInt($("#playSeat").value, 10);
    const opponent = $("#playOpponent").value;
    const data = await api.post("/api/new", { humanSeat, opponent });
    sid = data.sid;
    attackerSel = new Set(); blockAssign = {};
    lastStateKey = ""; lastPendingKey = "";
    $("#playSetup").hidden = true;
    $("#playArea").hidden = false;
    if (poll) clearInterval(poll);
    poll = setInterval(tick, 650);
    tick();
  }

  function reset() {
    if (poll) clearInterval(poll);
    poll = null; sid = null;
    $("#playArea").hidden = true;
    $("#playSetup").hidden = false;
  }

  $("#playStart").addEventListener("click", start);
  return {};
})();
