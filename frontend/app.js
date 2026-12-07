// Pôle D
const USE_MOCK = false;  // true : pas besoin du back-end
// Base de l'API, partagée avec game.js : servi par Flask (port 5000) ou ouvert à part.
const API_BASE = location.port === "5000" ? "/api" : "http://localhost:5000/api";
const API_URL = API_BASE + "/analyze";

const RANKS = "AKQJT98765432";
const SUITS = { s: "♠︎", h: "♥︎", d: "♦︎", c: "♣︎" };
const RED = new Set(["h", "d"]);

const $ = (id) => document.getElementById(id);
const pct = (x) => (100 * x).toFixed(1) + " %";
const fmt = (x) => (x >= 0 ? "+" : "") + x.toFixed(1);
const signedPct = (x) => (x >= 0 ? "+" : "−") + pct(Math.abs(x));

// ---------- Variantes ----------
// Source unique : backend/engine/variants.py, lue au démarrage via GET /api/variants.
// Le front n'en garde aucune copie : ajouter une variante côté serveur suffit.
let VARIANTS = {};
let VARIANT = null;

// Réponse de l'API (snake_case) -> noms utilisés par le front.
function toFrontVariant(key, v) {
  return {
    key, name: v.name, hole: v.n_hole, board: v.final_board, maxDraw: v.max_draw,
    maxPlayers: v.max_players, boardSizes: v.board_sizes, streets: v.streets,
    drawStreets: v.draw_streets, boardLabel: v.final_board ? "Board" : "",
  };
}

async function loadVariants() {
  const r = await fetch(USE_MOCK ? "mock/variants.json" : API_BASE + "/variants");
  if (!r.ok) throw new Error("GET /api/variants a échoué");
  const data = await r.json();
  VARIANTS = Object.fromEntries(Object.entries(data).map(([k, v]) => [k, toFrontVariant(k, v)]));
}

// État : `hole` cases pour la main + `board` cases pour les cartes communes (aucune en 5 cartes).
// Poker 5 cartes : `drawHint` = indices des cartes à jeter conseillées, `dead` = cartes déjà jetées.
const state = { hand: [], board: [], active: { zone: "hand", i: 0 }, drawHint: null, dead: [] };

const blank = (n) => Array(n).fill(null);
const label = (c) => (c[0] === "T" ? "10" : c[0]) + SUITS[c[1]];
const colorClass = (c) => (RED.has(c[1]) ? "red" : "black");
const faceHTML = (c) => `<span class="rk">${c[0] === "T" ? "10" : c[0]}</span><span class="st">${SUITS[c[1]]}</span>`;
const used = () => new Set([...state.hand, ...state.board, ...state.dead].filter(Boolean));

function resetCards() {
  state.hand = blank(VARIANT.hole);
  state.board = blank(VARIANT.board);
  state.drawHint = null;
  state.dead = [];
  if ($("can_draw")) $("can_draw").value = "1";
}

function setVariant(key) {
  VARIANT = VARIANTS[key] || VARIANTS.holdem;
  document.body.dataset.variant = VARIANT.key;
  $("board-label").textContent = VARIANT.boardLabel;
  const max = VARIANT.maxPlayers - 1;
  for (const id of ["n_opponents", "players_behind"]) {
    $(id).max = max;
    if (Number($(id).value) > max) $(id).value = max;
  }
  resetCards();
  oppCards = [];
}

function nextEmpty() {
  const i = state.hand.indexOf(null);
  if (i >= 0) return { zone: "hand", i };
  const j = state.board.indexOf(null);
  if (j >= 0) return { zone: "board", i: j };
  return null;
}

function renderSlots() {
  for (const zone of ["hand", "board"]) {
    const el = $(zone + "-slots");
    el.innerHTML = "";
    state[zone].forEach((c, i) => {
      const d = document.createElement("div");
      d.className = "slot";
      if (c) { d.classList.add("filled", colorClass(c)); d.innerHTML = faceHTML(c); }
      if (state.active && state.active.zone === zone && state.active.i === i) d.classList.add("active");
      // mode JEU : cartes sélectionnées pendant un tour de tirage (voir game.js)
      if (typeof slotSelected === "function" && slotSelected(zone, i)) d.classList.add("selected");
      // mode TRICHE : cartes à jeter conseillées
      if (state.drawHint && zone === "hand" && state.drawHint.includes(i)) d.classList.add("hint-give");
      d.onclick = () => {
        if (document.body.dataset.mode === "game") {
          if (typeof gameSlotClick === "function") gameSlotClick(zone, i);
          return;
        }
        if (c) state[zone][i] = null;
        state.active = { zone, i };
        state.drawHint = null;
        render();
      };
      el.appendChild(d);
    });
  }
}

function renderPicker() {
  const el = $("picker");
  el.innerHTML = "";
  const u = used();
  for (const s of Object.keys(SUITS)) {
    for (const r of RANKS) {
      const c = r + s;
      const d = document.createElement("div");
      d.className = "card " + colorClass(c) + (u.has(c) ? " used" : "");
      d.textContent = label(c);
      d.onclick = () => {
        if (u.has(c)) return;
        const target = state.active || nextEmpty();
        if (!target) return;
        state[target.zone][target.i] = c;
        state.active = nextEmpty();
        state.drawHint = null;
        render();
      };
      el.appendChild(d);
    }
  }
}

const ALL_CARDS = [...RANKS].flatMap((r) => Object.keys(SUITS).map((s) => r + s));
const STREETS = ["Flop →", "Turn →", "River →", "Board complet"];

function drawRandom(n) {
  const pool = ALL_CARDS.filter((c) => !used().has(c));
  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  return pool.slice(0, n);
}

function boardCount() { return state.board.filter(Boolean).length; }

function compactBoard() {
  const b = state.board.filter(Boolean);
  state.board = [...b, ...blank(VARIANT.board - b.length)];
}

function updateDealButton() {
  const btn = $("deal-next");
  if (VARIANT.key === "draw") {   // 5 cartes : on tire les cartes conseillées
    const k = state.drawHint ? state.drawHint.length : 0;
    btn.textContent = state.drawHint && !k ? "Servi ✓" : `🔄 Tirer${k ? " " + k : ""}`;
    btn.title = "Jette les cartes conseillées et en tire autant dans la pioche";
    btn.disabled = !k;
    return;
  }
  const n = boardCount();
  const idx = n === 0 ? 0 : n === 3 ? 1 : n === 4 ? 2 : n === 5 ? 3 : 0;
  btn.textContent = STREETS[idx];
  btn.disabled = n === 5;
}

// ---------- Animation de distribution ----------
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let dealing = false;

function dealerEl() {
  const photo = $("dealer-photo");
  return photo && !photo.hidden ? photo : $("dealer");
}

function slotEl(zone, i) { return $(zone + "-slots").children[i]; }

// Une carte part du sabot, vole jusqu'à sa case, se retourne, puis est posée.
async function flyCard(zone, i, card) {
  const dealer = dealerEl();
  dealer.classList.add("dealing");
  await sleep(REDUCED ? 0 : 140);

  const from = $("deck").getBoundingClientRect();
  const to = slotEl(zone, i).getBoundingClientRect();
  const el = document.createElement("div");
  el.className = "flying";
  Object.assign(el.style, { left: to.left + "px", top: to.top + "px", width: to.width + "px", height: to.height + "px" });
  el.innerHTML = `<div class="inner"><div class="card-back"></div><div class="face ${colorClass(card)}">${faceHTML(card)}</div></div>`;
  document.body.appendChild(el);

  const dx = from.left + from.width / 2 - (to.left + to.width / 2);
  const dy = from.top + from.height / 2 - (to.top + to.height / 2);
  const spin = (Math.random() - 0.5) * 40;
  const flight = el.animate(
    [
      { transform: `translate(${dx}px, ${dy}px) rotate(${spin - 90}deg) scale(.8)` },
      { transform: `translate(${dx * 0.4}px, ${dy * 0.4 - 18}px) rotate(${spin / 2}deg) scale(1.05)`, offset: 0.6 },
      { transform: "translate(0, 0) rotate(0) scale(1)" },
    ],
    { duration: REDUCED ? 1 : 420, easing: "cubic-bezier(.2,.7,.3,1)", fill: "forwards" }
  );
  setTimeout(() => dealer.classList.remove("dealing"), REDUCED ? 0 : 200);
  await flight.finished;

  const inner = el.querySelector(".inner");
  await inner.animate([{ transform: "rotateY(0)" }, { transform: "rotateY(180deg)" }],
    { duration: REDUCED ? 1 : 260, easing: "ease-in-out", fill: "forwards" }).finished;

  state[zone][i] = card;
  renderSlots();
  el.remove();
}

// ---------- Adversaires ----------
const nOpp = () => Math.min(VARIANT.maxPlayers - 1, Math.max(1, Number($("n_opponents").value) || 1));
let oppCards = [];  // nombre de cartes (face cachée) devant chaque adversaire

// Positions sur l'ellipse : moitié à gauche, moitié à droite, espacées à distance égale
// le long du bord (sens horaire depuis le bas gauche, en laissant libres notre place et le croupier).
function arcPoints(a0, a1, count) {
  if (count === 0) return [];
  const felt = document.querySelector(".felt").getBoundingClientRect();
  const rx = felt.width / 2, ry = felt.height / 2, N = 300;
  const pts = [], cum = [0];
  for (let j = 0; j <= N; j++) {
    const r = ((a0 + ((a1 - a0) * j) / N) * Math.PI) / 180;
    pts.push([Math.cos(r), Math.sin(r)]);
    if (j) cum.push(cum[j - 1] + Math.hypot(rx * (pts[j][0] - pts[j - 1][0]), ry * (pts[j][1] - pts[j - 1][1])));
  }
  const out = [];
  for (let k = 0; k < count; k++) {
    const target = (cum[N] * (k + 0.5)) / count;
    const j = cum.findIndex((c) => c >= target);
    out.push({ left: 50 + 50 * pts[j][0], top: 50 + 50 * pts[j][1] });
  }
  return out;
}

function seatPositions(n) {
  const left = Math.ceil(n / 2);
  return [...arcPoints(120, 240, left), ...arcPoints(300, 420, n - left)];
}

function renderSeats(animate = false) {
  const n = nOpp();
  const el = $("seats");
  el.innerHTML = "";
  const pos = seatPositions(n);
  for (let k = 0; k < n; k++) {
    const p = pos[k];
    const s = document.createElement("div");
    s.className = "seat" + (animate ? " pop" : "");
    s.style.left = p.left + "%"; s.style.top = p.top + "%";
    if (animate) s.style.animationDelay = k * 70 + "ms";
    const cards = Array.from({ length: VARIANT.hole }, (_, j) =>
      `<div class="mini ${j < (oppCards[k] || 0) ? "card-back" : "empty"}"></div>`).join("");
    s.innerHTML = `<div class="who"><div class="avatar">J${k + 1}</div><div class="seat-name">Joueur ${k + 1}</div></div><div class="seat-cards">${cards}</div>`;
    el.appendChild(s);
  }
}

async function flyToSeat(k) {
  const dealer = dealerEl();
  dealer.classList.add("dealing");
  const target = $("seats").children[k].querySelectorAll(".mini")[oppCards[k] || 0];
  const from = $("deck").getBoundingClientRect();
  const to = target.getBoundingClientRect();
  const el = document.createElement("div");
  el.className = "flying";
  Object.assign(el.style, { left: to.left + "px", top: to.top + "px", width: to.width + "px", height: to.height + "px" });
  el.innerHTML = `<div class="inner"><div class="card-back"></div></div>`;
  document.body.appendChild(el);
  const dx = from.left + from.width / 2 - (to.left + to.width / 2);
  const dy = from.top + from.height / 2 - (to.top + to.height / 2);
  setTimeout(() => dealer.classList.remove("dealing"), REDUCED ? 0 : 150);
  await el.animate(
    [{ transform: `translate(${dx}px, ${dy}px) rotate(-120deg) scale(1.4)` }, { transform: "translate(0,0) rotate(0) scale(1)" }],
    { duration: REDUCED ? 1 : 300, easing: "cubic-bezier(.2,.7,.3,1)", fill: "forwards" }
  ).finished;
  oppCards[k] = (oppCards[k] || 0) + 1;
  target.className = "mini card-back";
  el.remove();
}

function setDealButtons(disabled) {
  for (const id of ["deal-new", "deal-hand", "deal-next", "reset", "open-setup"]) $(id).disabled = disabled;
  if (!disabled) updateDealButton();
}

// targets : [{zone, i}] dans l'ordre de distribution
async function animateDeal(targets) {
  if (dealing) return;
  dealing = true;
  setDealButtons(true);
  const cards = drawRandom(targets.filter((t) => t.seat === undefined).length);
  state.active = null;
  state.drawHint = null;
  renderSlots();
  try {
    let c = 0;
    for (const t of targets) {
      if (t.seat !== undefined) { await flyToSeat(t.seat); if (!REDUCED) await sleep(30); continue; }
      await flyCard(t.zone, t.i, cards[c++]);
      if (!REDUCED) await sleep(90);
    }
  } finally {
    dealing = false;
    setDealButtons(false);
    afterDeal();
  }
}

function afterDeal() {
  state.active = nextEmpty();
  render();
  if ($("auto").checked && state.hand.every(Boolean) && VARIANT.boardSizes.includes(boardCount())) runAnalysis();
}

function dealHand() {
  state.hand = blank(VARIANT.hole);
  state.dead = [];                       // 5 cartes : nouvelle main, rien n'a encore été jeté
  $("can_draw").value = "1";
  animateDeal(state.hand.map((_, i) => ({ zone: "hand", i })));
}

function dealNext() {
  if (VARIANT.key === "draw") {   // tirage : on jette les cartes conseillées, on en tire autant
    const idx = state.drawHint || [];
    if (!idx.length || !state.hand.every(Boolean)) return;
    state.dead = [...state.dead, ...idx.map((i) => state.hand[i])];
    idx.forEach((i) => { state.hand[i] = null; });
    $("can_draw").value = "0";     // le tirage est fait : la main est figée
    render();
    animateDeal(idx.map((i) => ({ zone: "hand", i })));
    return;
  }
  compactBoard();
  const n = boardCount();
  if (n === 5) return;
  const targets = [];
  state.hand.forEach((c, i) => { if (!c) targets.push({ zone: "hand", i }); });
  // board incomplet (1 ou 2 cartes) -> on complète jusqu'au flop
  const k = n < 3 ? 3 - n : 1;
  for (let j = 0; j < k; j++) targets.push({ zone: "board", i: n + j });
  render();
  animateDeal(targets);
}

function newDeal() {
  resetCards();
  $("result").hidden = true;
  oppCards = [];
  renderSeats();
  render();
  const targets = [];
  for (let round = 0; round < VARIANT.hole; round++) {
    for (let k = 0; k < nOpp(); k++) targets.push({ seat: k });
    targets.push({ zone: "hand", i: round });
  }
  animateDeal(targets);
}

function render() { renderSlots(); renderPicker(); updateDealButton(); }

async function callApi(payload) {
  if (USE_MOCK) return (await fetch("mock/analyze.json")).json();
  const r = await fetch(API_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || "Erreur serveur");
  return data;
}

// Conseil de tirage (Poker 5 cartes) : cartes à jeter, gain d'équité, autres écarts possibles.
function renderDrawAdvice(d) {
  const box = $("r-draw");
  const t = d.draw;
  if (!t) { box.hidden = true; state.drawHint = null; return; }
  box.hidden = false;
  state.drawHint = [...t.discard];
  const chips = (list) => list.map((c) => `<span class="chip-card ${colorClass(c)}">${label(c)}</span>`).join("");
  const alt = t.options.slice(1, 4).map((o) =>
    `${o.discarded.length ? "jeter " + o.discarded.map(label).join(" ") : "servi"} : ${pct(o.equity)}`).join(" · ");
  const head = t.discard.length
    ? `Jette ${chips(t.discarded)} <span class="sw-arrow">→</span> tire ${t.discard.length} carte${t.discard.length > 1 ? "s" : ""}`
    : "Reste servi : ne jette rien";
  box.innerHTML = `<div class="sw-title">${head}</div>
    <div class="sw-detail">équité servi ${pct(t.equity_before)} → avec ce tirage ${pct(d.equity)}
      <span class="sw-gain">${signedPct(t.gain)}</span></div>
    ${alt ? `<div class="sw-detail sw-alt">Autres choix : ${alt}</div>` : ""}`;
}

function renderResult(d) {
  renderDrawAdvice(d);
  render();

  const reco = $("r-reco");
  reco.textContent = d.recommendation.toUpperCase();
  reco.className = "reco " + d.recommendation;
  const avant = d.draw ? " — équité en jouant le tirage conseillé" : "";
  $("r-hand-name").textContent = d.hand_name ? "Main actuelle : " + d.hand_name + avant : "Préflop";

  $("bar-win").style.width = pct(d.win).replace(" ", "");
  $("bar-tie").style.width = pct(d.tie).replace(" ", "");
  $("bar-lose").style.width = pct(d.lose).replace(" ", "");
  $("r-win").textContent = pct(d.win);
  $("r-tie").textContent = pct(d.tie);
  $("r-lose").textContent = pct(d.lose);

  $("r-equity").textContent = pct(d.equity);
  $("r-ci").textContent = "± " + pct(d.equity_ci);
  $("r-pot-odds").textContent = pct(d.pot_odds);

  const passive = "check" in d.ev ? "check" : "call";
  $("r-ev-fold").textContent = fmt(d.ev.fold);
  $("r-ev-passive-label").textContent = "EV " + passive;
  $("r-ev-passive").textContent = fmt(d.ev[passive]);
  $("r-ev-raise-label").textContent = "EV raise " + d.raise_size.toFixed(0);
  $("r-ev-raise").textContent = fmt(d.ev.raise);
  $("r-allfold").textContent = "tous couchés : " + pct(d.p_all_fold);
  const implied = d.ev_call_implied != null && d.ev_call_implied > d.ev_call_direct;
  $("r-ev-passive").parentElement.querySelector("small")?.remove();
  if (d.ev_call_implied != null) {
    const sm = document.createElement("small");
    sm.textContent = implied ? `implicite (direct ${fmt(d.ev_call_direct)})` : `implicite ${fmt(d.ev_call_implied)}`;
    $("r-ev-passive").after(sm);
  }
  const extra = [`Pot attendu si je suis : ${d.expected_pot.toFixed(0)}`];
  if (d.p_set != null) extra.push(`P(brelan à la prochaine rue) : ${pct(d.p_set)}`);
  $("r-extra").textContent = extra.join(" · ");

  const cells = { fold: "r-ev-fold", call: "r-ev-passive", check: "r-ev-passive", raise: "r-ev-raise" };
  for (const id of ["r-ev-fold", "r-ev-passive", "r-ev-raise"]) $(id).parentElement.classList.remove("best");
  $(cells[d.recommendation]).parentElement.classList.add("best");
  $("result").hidden = false;
}

function analyzePayload(hand, board) {
  return {
    variant: VARIANT.key, hand, board,
    n_opponents: Number($("n_opponents").value),
    pot: Number($("pot").value),
    to_call: Number($("to_call").value),
    n_sims: Number($("n_sims").value),
    raise_size: $("raise_size").value === "" ? null : Number($("raise_size").value),
    fold_equity: Number($("fold_equity").value) / 100,
    players_behind: Math.min(Number($("players_behind").value) || 0, Number($("n_opponents").value)),
    effective_stack: $("effective_stack").value === "" ? null : Number($("effective_stack").value),
    implied_fraction: Number($("implied_fraction").value) / 100,
    can_draw: $("can_draw").value === "1",
    dead: VARIANT.key === "draw" ? state.dead : [],
  };
}

async function runAnalysis() {
  const status = $("status");
  const btn = $("analyze");
  status.className = "";
  const hand = state.hand.filter(Boolean);
  const board = state.board.filter(Boolean);
  if (hand.length !== VARIANT.hole) {
    status.className = "error";
    status.textContent = `Choisis ${VARIANT.hole} cartes pour ta main.`;
    return;
  }
  if (!VARIANT.boardSizes.includes(board.length)) {
    status.className = "error";
    status.textContent = "Le board doit avoir 0, 3, 4 ou 5 cartes.";
    return;
  }

  status.textContent = "Simulation en cours…";
  btn.disabled = true;
  try {
    const d = await callApi(analyzePayload(hand, board));
    status.textContent = "";
    renderResult(d);
  } catch (err) {
    status.className = "error";
    status.textContent = err.message === "Failed to fetch"
      ? "Back-end injoignable : lance `python app.py` dans backend/."
      : err.message;
  } finally {
    btn.disabled = false;
  }
}

$("analyze").onclick = runAnalysis;
$("fold_equity").oninput = () => { $("fe-val").textContent = $("fold_equity").value + " %"; };
$("implied_fraction").oninput = () => { $("if-val").textContent = $("implied_fraction").value + " %"; };
$("deal-new").onclick = newDeal;
$("deal-hand").onclick = dealHand;
$("deal-next").onclick = dealNext;

$("reset").onclick = () => {
  resetCards();
  state.active = { zone: "hand", i: 0 };
  $("result").hidden = true;
  $("status").textContent = "";
  oppCards = [];
  renderSeats();
  render();
};

// ---------- Écran de départ : variante, puis mode, puis options ----------
const SETUP_DEFAULTS = { stack: 1000, sb: 5, bb: 10 };

function setupScreen(html, back) {
  const box = $("setup-box");
  box.innerHTML = (back ? '<button class="back" id="setup-back">← Retour</button>' : "") + html;
  if (back) $("setup-back").onclick = back;
  $("setup").hidden = false;
}

// 1) choix de la variante de poker
function openSetup() {
  setupScreen(`
    <h2>♠ Poker Bot</h2>
    <p>Choisis ta variante de poker</p>
    <div class="modes">
      <button class="mode-card" id="v-holdem"><span>🂡🂮</span><b>TEXAS HOLD'EM</b>
        <small>2 cartes en main, un board commun de 5 cartes (flop, turn, river).</small></button>
      <button class="mode-card" id="v-draw"><span>🖐️</span><b>POKER 5 CARTES</b>
        <small>5 cartes en main, pas de carte commune : au tirage, tu jettes autant de
        cartes que tu veux et tu en reprends autant dans la pioche.</small></button>
    </div>`);
  $("v-holdem").onclick = () => chooseVariant("holdem");
  $("v-draw").onclick = () => chooseVariant("draw");
}

function chooseVariant(key) {
  setVariant(key);
  setupMode();
}

// 2) choix du mode (les deux variantes ont exactement les mêmes options)
function setupMode() {
  setupScreen(`
    <h2>${VARIANT.name}</h2>
    <p>Choisis un mode</p>
    <div class="modes">
      <button class="mode-card" id="m-cheat"><span>🕵️</span><b>TRICHE</b>
        <small>Entre tes cartes${VARIANT.board ? " et le board" : ""} : le bot te dit quoi faire${VARIANT.maxDraw ? " et quoi jeter" : ""}.</small></button>
      <button class="mode-card" id="m-game"><span>🃏</span><b>JEU</b>
        <small>Une vraie partie : contre l'ordinateur ou entre amis.</small></button>
    </div>`, openSetup);
  $("m-cheat").onclick = setupCheat;
  $("m-game").onclick = setupGameKind;
}

function setupCheat() {
  setupScreen(`<h2>Mode TRICHE — ${VARIANT.name}</h2>
    <p>Combien d'adversaires autour de toi ?</p><div class="setup-grid" id="setup-grid"></div>`, setupMode);
  const grid = $("setup-grid");
  for (let n = 1; n <= VARIANT.maxPlayers - 1; n++) {
    const b = document.createElement("button");
    b.innerHTML = `${n}<small>${n === 1 ? "heads-up" : n + 1 + " joueurs"}</small>`;
    b.onclick = () => enterCheat(n);
    grid.appendChild(b);
  }
}

function enterCheat(n) {
  document.body.dataset.mode = "cheat";
  $("subtitle").textContent = `Mode TRICHE — ${VARIANT.name} — entre ta main, le bot te dit quoi faire`;
  $("hand-label").textContent = "Ma main";
  $("banner").hidden = true;
  $("result").hidden = true;
  $("n_opponents").value = n;
  $("setup").hidden = true;
  resetCards();
  state.active = { zone: "hand", i: 0 };
  oppCards = [];
  renderSeats(true);
  render();
}

function setupGameKind() {
  setupScreen(`
    <h2>Mode JEU — ${VARIANT.name}</h2><p>Avec qui ?</p>
    <div class="modes">
      <button class="mode-card" id="k-solo"><span>🤖</span><b>Solo</b><small>Toi contre des joueurs ordinateur.</small></button>
      <button class="mode-card" id="k-local"><span>👥</span><b>Multijoueur local</b><small>Entre amis, sur le même ordinateur, chacun son tour.</small></button>
    </div>`, setupMode);
  $("k-solo").onclick = setupSolo;
  $("k-local").onclick = setupLocal;
}

const optionList = (a, b, sel) => Array.from({ length: b - a + 1 }, (_, k) => a + k)
  .map((v) => `<option ${v === sel ? "selected" : ""}>${v}</option>`).join("");

const stakesHTML = () => `
  <div class="form-row">
    <label>Tapis de départ <input type="number" id="f-stack" min="20" value="${SETUP_DEFAULTS.stack}"></label>
    <label>Petite blinde <input type="number" id="f-sb" min="1" value="${SETUP_DEFAULTS.sb}"></label>
    <label>Grosse blinde <input type="number" id="f-bb" min="1" value="${SETUP_DEFAULTS.bb}"></label>
  </div>`;

const readStakes = () => ({ stack: Number($("f-stack").value), sb: Number($("f-sb").value), bb: Number($("f-bb").value) });

function setupSolo() {
  const maxBots = VARIANT.maxPlayers - 1;
  setupScreen(`
    <h2>Solo — ${VARIANT.name}</h2>
    <div class="form">
      <label>Ton prénom <input id="f-name" maxlength="16" value="Moi"></label>
      <label>Joueurs ordinateur <select id="f-bots">${optionList(1, maxBots, Math.min(3, maxBots))}</select></label>
      ${stakesHTML()}
      <button class="primary" id="f-go">Lancer la partie</button>
    </div>`, setupGameKind);
  $("f-go").onclick = () => {
    const n = Number($("f-bots").value);
    const players = [{ name: $("f-name").value.trim() || "Moi", bot: false }];
    for (let k = 1; k <= n; k++) players.push({ name: "Bot " + k, bot: true });
    $("setup").hidden = true;
    startGame({ mode: "solo", players, variant: VARIANT.key, ...readStakes() });
  };
}

function setupLocal() {
  const maxP = VARIANT.maxPlayers;
  setupScreen(`
    <h2>Multijoueur local — ${VARIANT.name}</h2>
    <div class="form">
      <label>Nombre de joueurs humains <select id="f-humans">${optionList(2, maxP - 1, 2)}</select></label>
      <div id="f-names" class="names"></div>
      <label>Joueurs ordinateur en plus <select id="f-bots"></select></label>
      ${stakesHTML()}
      <button class="primary" id="f-go">Lancer la partie</button>
    </div>`, setupGameKind);
  const names = () => {
    const h = Number($("f-humans").value);
    const old = [...document.querySelectorAll("#f-names input")].map((i) => i.value);
    $("f-names").innerHTML = Array.from({ length: h }, (_, k) =>
      `<input maxlength="16" placeholder="Joueur ${k + 1}" value="${old[k] || ""}">`).join("");
    const cur = Number($("f-bots").value) || 0;
    $("f-bots").innerHTML = optionList(0, maxP - h, Math.min(cur, maxP - h));
  };
  $("f-humans").onchange = names;
  names();
  $("f-go").onclick = () => {
    const players = [...document.querySelectorAll("#f-names input")]
      .map((inp, k) => ({ name: inp.value.trim() || `Joueur ${k + 1}`, bot: false }));
    for (let k = 1; k <= Number($("f-bots").value); k++) players.push({ name: "Bot " + k, bot: true });
    $("setup").hidden = true;
    startGame({ mode: "local", players, variant: VARIANT.key, ...readStakes() });
  };
}

$("open-setup").onclick = openSetup;
window.addEventListener("resize", () => {
  if (document.body.dataset.mode === "game") { if (typeof renderGame === "function") renderGame(); }
  else if (!dealing) renderSeats();
});
$("n_opponents").oninput = () => {
  const n = nOpp();
  oppCards = oppCards.slice(0, n)
    .concat(Array(Math.max(0, n - oppCards.length)).fill(state.hand.every(Boolean) ? VARIANT.hole : 0));
  renderSeats(true);
};

// Démarrage : on attend la table des variantes avant de dessiner quoi que ce soit.
(async () => {
  try {
    await loadVariants();
  } catch (e) {
    $("subtitle").textContent = "Serveur injoignable : lance « python backend/app.py » "
      + "(ou passe USE_MOCK à true dans app.js).";
    return;
  }
  setVariant("holdem");
  renderSeats();
  render();
  openSetup();
})();
