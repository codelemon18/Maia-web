"use strict";

const PRESETS = [
  ["시작 국면", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"],
  ["1.e4 e5 2.Nf3 Nc6 (백 차례)", "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"],
  ["1.e4 (흑 차례)", "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"],
  ["이탈리안 게임 중반", "r1bq1rk1/pppp1ppp/2n2n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 b - - 0 6"],
  ["룩 엔드게임", "8/5pk1/6p1/8/8/6P1/5PK1/3R4 w - - 0 1"],
  ["폰 승급 직전", "8/P6k/8/8/8/8/6K1/8 w - - 0 1"],
];

const PIECE_GLYPHS = { k: "\u265A", q: "\u265B", r: "\u265C", b: "\u265D", n: "\u265E", p: "\u265F" };
const TEXT_VARIANT = "\uFE0E";
const FILES = "abcdefgh";
const SVG_NS = "http://www.w3.org/2000/svg";

const $ = (id) => document.getElementById(id);

const state = {
  flip: false,
  meta: null,
  position: null,
  result: null,
  highlight: null,
  timer: null,
  seq: 0,
};

function parseFen(fen) {
  const fields = fen.trim().split(/\s+/);
  const rows = (fields[0] || "").split("/");
  if (rows.length !== 8) throw new Error("FEN 의 기물 배치는 8개 랭크여야 합니다");
  const grid = [];
  for (const row of rows) {
    const cells = [];
    for (const ch of row) {
      if (/[1-8]/.test(ch)) {
        for (let i = 0; i < Number(ch); i++) cells.push(null);
      } else if (/[pnbrqkPNBRQK]/.test(ch)) {
        cells.push(ch);
      } else {
        throw new Error(`FEN 에 알 수 없는 문자가 있습니다: ${ch}`);
      }
    }
    if (cells.length !== 8) throw new Error("FEN 의 랭크 하나가 8칸이 아닙니다");
    grid.push(cells);
  }
  const turn = fields[1] === "b" ? "b" : "w";
  return { grid, turn };
}

function squareName(file, rank) {
  return FILES[file] + String(rank + 1);
}

function renderBoard() {
  const board = $("board");
  board.replaceChildren();
  const grid = state.position ? state.position.grid : null;
  for (let row = 0; row < 8; row++) {
    for (let col = 0; col < 8; col++) {
      const file = state.flip ? 7 - col : col;
      const rank = state.flip ? row : 7 - row;
      const el = document.createElement("div");
      const light = (file + rank) % 2 === 1;
      el.className = "sq " + (light ? "light" : "dark");
      const name = squareName(file, rank);
      el.dataset.sq = name;
      if (state.highlight && (state.highlight.from === name || state.highlight.to === name)) el.classList.add("hl");
      const piece = grid ? grid[7 - rank][file] : null;
      if (piece) {
        const span = document.createElement("span");
        const white = piece === piece.toUpperCase();
        span.className = "piece " + (white ? "w" : "b");
        span.textContent = PIECE_GLYPHS[piece.toLowerCase()] + TEXT_VARIANT;
        el.appendChild(span);
      }
      if (col === 0) {
        const c = document.createElement("span");
        c.className = "coord rank";
        c.textContent = String(rank + 1);
        el.appendChild(c);
      }
      if (row === 7) {
        const c = document.createElement("span");
        c.className = "coord file";
        c.textContent = FILES[file];
        el.appendChild(c);
      }
      board.appendChild(el);
    }
  }
  const label = $("turn-label");
  label.textContent = state.position ? (state.position.turn === "w" ? "백 차례" : "흑 차례") : "";
  renderArrows();
}

function center(square) {
  const file = FILES.indexOf(square[0]);
  const rank = Number(square[1]) - 1;
  const x = (state.flip ? 7 - file : file) * 10 + 5;
  const y = (state.flip ? rank : 7 - rank) * 10 + 5;
  return [x, y];
}

function renderArrows() {
  const svg = $("arrows");
  svg.replaceChildren();
  if (!$("show-arrows").checked || !state.result) return;
  const moves = state.result.moves.slice(0, 5);
  const top = moves.length ? moves[0].prob : 1;
  for (const move of [...moves].reverse()) {
    const [x1, y1] = center(move.uci.slice(0, 2));
    const [x2, y2] = center(move.uci.slice(2, 4));
    const rel = top > 0 ? move.prob / top : 0;
    const width = 0.9 + 2.2 * rel;
    const opacity = 0.35 + 0.55 * rel;
    const dx = x2 - x1;
    const dy = y2 - y1;
    const len = Math.hypot(dx, dy) || 1;
    const ux = dx / len;
    const uy = dy / len;
    const head = 2.6 + width;
    const tipX = x2 - ux * 1.2;
    const tipY = y2 - uy * 1.2;
    const baseX = tipX - ux * head;
    const baseY = tipY - uy * head;
    const color = move === moves[0] ? "#2f6f4f" : "#3b82a8";

    const line = document.createElementNS(SVG_NS, "line");
    line.setAttribute("x1", x1);
    line.setAttribute("y1", y1);
    line.setAttribute("x2", baseX);
    line.setAttribute("y2", baseY);
    line.setAttribute("stroke", color);
    line.setAttribute("stroke-width", width);
    line.setAttribute("stroke-linecap", "round");
    line.setAttribute("opacity", opacity);
    svg.appendChild(line);

    const px = -uy;
    const py = ux;
    const half = head * 0.55;
    const poly = document.createElementNS(SVG_NS, "polygon");
    poly.setAttribute(
      "points",
      `${tipX},${tipY} ${baseX + px * half},${baseY + py * half} ${baseX - px * half},${baseY - py * half}`
    );
    poly.setAttribute("fill", color);
    poly.setAttribute("opacity", opacity);
    svg.appendChild(poly);
  }
}

function pct(prob) {
  const value = prob * 100;
  if (value >= 10) return value.toFixed(1) + "%";
  if (value >= 0.1) return value.toFixed(2) + "%";
  return value.toExponential(1) + "%";
}

function setHighlight(uci) {
  state.highlight = uci ? { from: uci.slice(0, 2), to: uci.slice(2, 4) } : null;
  renderBoard();
}

function renderResult() {
  const list = $("moves");
  list.replaceChildren();
  const result = state.result;
  $("empty").hidden = Boolean(result);
  const summary = $("summary");
  if (!result) {
    summary.textContent = "";
    return;
  }
  const maxProb = result.moves.length ? result.moves[0].prob : 1;
  let shown = 0;
  for (const move of result.moves) {
    shown += move.prob;
    list.appendChild(moveRow(move.san || move.uci, move.san ? move.uci : "", move.prob, maxProb, move.uci));
  }
  const rest = 1 - shown;
  if (rest > 1e-4) list.appendChild(moveRow("기타", "", rest, maxProb, null, true));

  const parts = [];
  if (typeof result.value === "number") parts.push(`기대 점수(승−패) ${result.value >= 0 ? "+" : ""}${result.value.toFixed(3)}`);
  parts.push(result.model);
  parts.push(`${result.latencyMs} ms`);
  summary.textContent = parts.join(" · ");
}

function moveRow(label, sub, prob, maxProb, uci, isRest) {
  const li = document.createElement("li");
  li.className = "move" + (isRest ? " rest" : "");
  const name = document.createElement("span");
  name.className = "san";
  name.textContent = label;
  if (sub) {
    const small = document.createElement("small");
    small.textContent = sub;
    name.appendChild(small);
  }
  const track = document.createElement("span");
  track.className = "track";
  const fill = document.createElement("span");
  fill.className = "fill";
  fill.style.width = `${Math.max(0.5, (prob / (maxProb || 1)) * 100)}%`;
  track.appendChild(fill);
  const value = document.createElement("span");
  value.className = "pct";
  value.textContent = pct(prob);
  li.append(name, track, value);
  if (uci) {
    li.addEventListener("mouseenter", () => {
      li.classList.add("active");
      setHighlight(uci);
    });
    li.addEventListener("mouseleave", () => {
      li.classList.remove("active");
      setHighlight(null);
    });
  }
  return li;
}

function setStatus(text, isError) {
  const el = $("status");
  el.textContent = text || "";
  el.classList.toggle("err", Boolean(isError));
}

function authHeaders() {
  const token = sessionStorage.getItem("maia_token") || "";
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  let body = null;
  try {
    body = await response.json();
  } catch (_) {
    body = null;
  }
  if (!response.ok) {
    const message = body && body.error ? body.error : `HTTP ${response.status}`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return body;
}

async function loadMeta() {
  try {
    state.meta = await fetchJson("/v1/meta", { headers: authHeaders() });
    const m = state.meta;
    $("model-badge").textContent = `${m.model} · ${m.backend}${m.backend === "mock" ? " (목)" : ""} · Elo ${m.eloMin}~${m.eloMax}`;
    for (const id of ["elo-self-range", "elo-oppo-range"]) {
      $(id).min = m.eloMin;
      $(id).max = m.eloMax;
    }
    $("license-note").textContent = `코드 ${m.license.code} · 가중치 라이선스: ${m.license.weights}`;
    updateEloNote();
    return true;
  } catch (error) {
    state.meta = null;
    $("model-badge").textContent = "모델 정보 없음";
    setStatus(error.status === 401 ? "토큰이 필요하거나 올바르지 않습니다. 상단에 공유 토큰을 입력하세요." : error.message, true);
    return false;
  }
}

function updateEloNote() {
  const note = $("elo-note");
  const meta = state.meta;
  const values = [Number($("elo-self").value), Number($("elo-oppo").value)];
  const lo = meta ? meta.eloMin : 600;
  const hi = meta ? meta.eloMax : 2600;
  const outside = values.some((v) => Number.isFinite(v) && (v < lo || v > hi));
  note.classList.toggle("warn", outside);
  note.textContent = outside
    ? `${lo}~${hi} 밖의 값은 서버에서 이 범위로 잘립니다 (학습 구간 바깥).`
    : `Maia-2 Elo 입력: ${lo}~${hi} (모델은 <1100, 1100–1999, ≥2000 범주로 구분)`;
}

async function analyze() {
  const fen = $("fen").value.trim();
  const seq = ++state.seq;
  const eloSelf = Number($("elo-self").value);
  const eloOppo = Number($("elo-oppo").value);
  if (!Number.isFinite(eloSelf) || !Number.isFinite(eloOppo)) {
    setStatus("Elo 를 숫자로 입력하세요.", true);
    return;
  }
  const body = { fen, eloSelf, eloOppo, includeSan: true, temperature: Number($("temperature").value) };
  const topK = $("topk").value;
  if (topK) body.topK = Number(topK);

  const button = $("analyze");
  button.disabled = true;
  setStatus("분석 중…");
  try {
    if (!state.meta) await loadMeta();
    const result = await fetchJson("/v1/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
    if (seq !== state.seq) return;
    state.result = result;
    renderResult();
    renderArrows();
    let text = "완료";
    if (result.clamped) text += ` (Elo 를 ${result.eloSelfUsed}/${result.eloOppoUsed} 로 조정해 계산)`;
    setStatus(text);
  } catch (error) {
    if (seq !== state.seq) return;
    state.result = null;
    renderResult();
    renderArrows();
    setStatus(error.status === 401 ? "토큰이 필요하거나 올바르지 않습니다." : error.message, true);
  } finally {
    if (seq === state.seq) button.disabled = false;
  }
}

function scheduleAnalyze() {
  if (!$("auto").checked) return;
  clearTimeout(state.timer);
  state.timer = setTimeout(analyze, 350);
}

function onFenChanged(schedule = true) {
  const error = $("fen-error");
  try {
    state.position = parseFen($("fen").value);
    error.textContent = "";
  } catch (e) {
    state.position = null;
    error.textContent = e.message;
  }
  state.result = null;
  renderResult();
  renderBoard();
  if (state.position && schedule) scheduleAnalyze();
}

function bindElo(numberId, rangeId, otherNumberId, otherRangeId) {
  const number = $(numberId);
  const range = $(rangeId);
  const sync = (source) => {
    if (source === "range") number.value = range.value;
    else range.value = number.value;
    if ($("elo-link").checked) {
      $(otherNumberId).value = number.value;
      $(otherRangeId).value = number.value;
    }
    updateEloNote();
    scheduleAnalyze();
  };
  number.addEventListener("input", () => sync("number"));
  range.addEventListener("input", () => sync("range"));
}

function init() {
  for (const [label, fen] of PRESETS) {
    const option = document.createElement("option");
    option.value = fen;
    option.textContent = label;
    $("preset").appendChild(option);
  }
  $("fen").value = PRESETS[0][1];
  $("token").value = sessionStorage.getItem("maia_token") || "";

  $("preset").addEventListener("change", (event) => {
    if (!event.target.value) return;
    $("fen").value = event.target.value;
    event.target.value = "";
    onFenChanged();
  });
  $("fen").addEventListener("input", () => onFenChanged());
  $("flip").addEventListener("click", () => {
    state.flip = !state.flip;
    renderBoard();
  });
  $("show-arrows").addEventListener("change", renderArrows);
  $("topk").addEventListener("change", scheduleAnalyze);
  $("temperature").addEventListener("input", () => {
    $("temperature-out").textContent = Number($("temperature").value).toFixed(1);
    scheduleAnalyze();
  });
  $("elo-link").addEventListener("change", () => {
    if ($("elo-link").checked) {
      $("elo-oppo").value = $("elo-self").value;
      $("elo-oppo-range").value = $("elo-self").value;
      updateEloNote();
      scheduleAnalyze();
    }
  });
  bindElo("elo-self", "elo-self-range", "elo-oppo", "elo-oppo-range");
  bindElo("elo-oppo", "elo-oppo-range", "elo-self", "elo-self-range");
  $("analyze").addEventListener("click", analyze);
  $("token-save").addEventListener("click", async () => {
    sessionStorage.setItem("maia_token", $("token").value.trim());
    setStatus("");
    if (await loadMeta()) analyze();
  });
  $("token").addEventListener("keydown", (event) => {
    if (event.key === "Enter") $("token-save").click();
  });

  onFenChanged(false);
  loadMeta().then((ok) => {
    if (ok && $("auto").checked) analyze();
  });
}

document.addEventListener("DOMContentLoaded", init);
