// 3단계 보정 — 수평 · 회전, 자동 레벨 + 커브 + 스포이트, 색온도 · 채도.
// 미리보기는 캔버스에서 바로 그린다 (core/imaging.apply_adjust 와 같은 계산). 값은 사진마다 서버에 저장.
"use strict";

// ---------------------------------------------------------------- 커브 계산 (core/curves.py 와 같음)
const LINEAR = [[0, 0], [255, 255]];
const isLinear = (p) => p.length === 2 && p[0][0] === 0 && p[0][1] === 0 && p[1][0] === 255 && p[1][1] === 255;
function curveLut(points) {
  const p = points.map(([x, y]) => [Math.round(x), Math.round(y)]).sort((a, b) => a[0] - b[0]);
  if (p.length < 2) return Array.from({ length: 256 }, (_, i) => i);
  const xs = p.map((q) => q[0]), ys = p.map((q) => q[1]), n = p.length;
  const d = []; for (let i = 0; i < n - 1; i++) d.push((ys[i + 1] - ys[i]) / ((xs[i + 1] - xs[i]) || 1));
  const m = new Array(n).fill(0);
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) { m[i] = m[i + 1] = 0; continue; }
    const a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
    if (s > 9) { const t = 3 / Math.sqrt(s); m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]; }
  }
  const lut = []; let seg = 0;
  for (let x = 0; x < 256; x++) {
    let v;
    if (x <= xs[0]) v = ys[0];
    else if (x >= xs[n - 1]) v = ys[n - 1];
    else {
      while (x > xs[seg + 1]) seg++;
      const h = xs[seg + 1] - xs[seg], t = (x - xs[seg]) / h, t2 = t * t, t3 = t2 * t;
      v = (2 * t3 - 3 * t2 + 1) * ys[seg] + (t3 - 2 * t2 + t) * h * m[seg] + (-2 * t3 + 3 * t2) * ys[seg + 1] + (t3 - t2) * h * m[seg + 1];
    }
    lut.push(Math.round(Math.max(0, Math.min(255, v))));
  }
  return lut;
}
const defaultAdj = () => ({ curves: { rgb: [[0, 0], [255, 255]], r: [[0, 0], [255, 255]], g: [[0, 0], [255, 255]], b: [[0, 0], [255, 255]] },
                            temperature: 0, saturation: 0, rotate: 0, angle: 0, flip: false, auto_crop: true });
const isIdentity = (a) => !a || (!a.temperature && !a.saturation && !a.rotate && !a.angle && !a.flip && ["rgb", "r", "g", "b"].every((c) => isLinear(a.curves[c])));
const straightenScale = (w, h, angle) => { const th = (Math.abs(angle) * Math.PI) / 180; return Math.cos(th) + Math.max(w / h, h / w) * Math.sin(th); };

// ---------------------------------------------------------------- 커브 편집기 (포토샵 방식)
// 캔버스 안 색은 CSS 변수에서 읽는다 — 다크/라이트 테마를 따라가게 (DESIGN.md 7장 "색은 항상 변수")
const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const themeColor = () => ({ field: cssVar("--field"), line: cssVar("--row-line"), border: cssVar("--border"), text: cssVar("--text") });

class CurveEditor {
  constructor(cv, onChange, onSelect) {
    this.cv = cv; this.ctx = cv.getContext("2d"); this.points = [[0, 0], [255, 255]]; this.sel = 1; this.hist = [];
    this.color = null; this.drag = null; this.onChange = onChange; this.onSelect = onSelect;   // color null = 테마 글자색
    cv.addEventListener("pointerdown", (e) => this.down(e));
    cv.addEventListener("pointermove", (e) => this.move(e));
    cv.addEventListener("pointerup", (e) => this.up(e));
    cv.addEventListener("dblclick", (e) => { const h = this.hit(e); if (h != null) { this.sel = h; this.del(); } });
    cv.tabIndex = 0;
    cv.addEventListener("keydown", (e) => { if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); this.del(); } });
    new ResizeObserver(() => this.draw()).observe(cv);
    // 설정에서 테마를 바꾸면 다시 그린다 (색을 CSS 변수에서 읽으므로)
    new MutationObserver(() => this.draw()).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  }
  set(points, keepSel) { this.points = points.map((p) => [...p]).sort((a, b) => a[0] - b[0]); if (!keepSel) this.sel = Math.min(1, this.points.length - 1); this.sel = Math.min(this.sel, this.points.length - 1); this.draw(); }
  setHist(h) { if (!h || !h.length) { this.hist = []; } else { const v = h.map((x) => Math.sqrt(x)); const m = Math.max(...v) || 1; this.hist = v.map((x) => x / m); } this.draw(); }
  plot() { const r = this.cv.getBoundingClientRect(); const s = Math.min(r.width, r.height) - 2; return { x: (r.width - s) / 2, y: 1, s, w: r.width, h: r.height }; }
  toPx(x, y) { const p = this.plot(); return [p.x + (x / 255) * p.s, p.y + p.s - (y / 255) * p.s]; }
  fromEv(e) { const r = this.cv.getBoundingClientRect(), p = this.plot(); const x = Math.round(((e.clientX - r.left - p.x) / p.s) * 255), y = Math.round(((p.y + p.s - (e.clientY - r.top)) / p.s) * 255); return [Math.max(0, Math.min(255, x)), Math.max(0, Math.min(255, y))]; }
  hit(e) { const r = this.cv.getBoundingClientRect(); for (let i = 0; i < this.points.length; i++) { const [px, py] = this.toPx(...this.points[i]); if (Math.abs(px - (e.clientX - r.left)) <= 9 && Math.abs(py - (e.clientY - r.top)) <= 9) return i; } return null; }
  down(e) {
    if (e.button !== 0) return;
    let h = this.hit(e);
    if (h == null) {
      const [x] = this.fromEv(e);
      if (this.points.some(([px]) => Math.abs(px - x) < 3)) return;
      const y = curveLut(this.points)[x];
      this.points.push([x, y]); this.points.sort((a, b) => a[0] - b[0]);
      h = this.points.findIndex((p) => p[0] === x);
      this.onChange();
    }
    this.sel = this.drag = h; this.cv.setPointerCapture(e.pointerId); this.onSelect(); this.draw();
  }
  move(e) {
    if (this.drag == null) { this.cv.style.cursor = this.hit(e) != null ? "pointer" : "crosshair"; return; }
    const i = this.drag, [x, y] = this.fromEv(e), n = this.points.length;
    const lo = i === 0 ? 0 : this.points[i - 1][0] + 1, hi = i === n - 1 ? 255 : this.points[i + 1][0] - 1;
    this.points[i] = [Math.max(lo, Math.min(hi, x)), y];
    this.onChange(); this.onSelect(); this.draw();
  }
  up() { this.drag = null; }
  setSel(x, y) {
    const i = this.sel, n = this.points.length;
    if (x != null) { const lo = i === 0 ? 0 : this.points[i - 1][0] + 1, hi = i === n - 1 ? 255 : this.points[i + 1][0] - 1; this.points[i][0] = Math.max(lo, Math.min(hi, x | 0)); }
    if (y != null) this.points[i][1] = Math.max(0, Math.min(255, y | 0));
    this.onChange(); this.draw();
  }
  del() { if (this.sel > 0 && this.sel < this.points.length - 1) { this.points.splice(this.sel, 1); this.sel--; this.onChange(); this.onSelect(); this.draw(); } }
  draw() {
    const cv = this.cv, dpr = window.devicePixelRatio || 1, r = cv.getBoundingClientRect();
    if (!r.width) return;
    cv.width = Math.round(r.width * dpr); cv.height = Math.round(r.height * dpr);
    const c = this.ctx; c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, r.width, r.height);
    const p = this.plot();
    const T = themeColor(), curveColor = this.color || T.text;
    c.fillStyle = T.field; c.fillRect(p.x, p.y, p.s, p.s);
    if (this.hist.length) {
      c.beginPath(); c.moveTo(p.x, p.y + p.s);
      this.hist.forEach((v, i) => c.lineTo(p.x + (i / (this.hist.length - 1)) * p.s, p.y + p.s - v * p.s * 0.85));
      c.lineTo(p.x + p.s, p.y + p.s); c.closePath(); c.fillStyle = T.border; c.globalAlpha = 0.8; c.fill(); c.globalAlpha = 1;
    }
    c.strokeStyle = T.line; c.lineWidth = 1;
    for (const k of [1, 2, 3]) { const x = p.x + (p.s * k) / 4, y = p.y + (p.s * k) / 4; c.beginPath(); c.moveTo(x, p.y); c.lineTo(x, p.y + p.s); c.moveTo(p.x, y); c.lineTo(p.x + p.s, y); c.stroke(); }
    c.setLineDash([4, 4]); c.strokeStyle = T.border; c.beginPath(); c.moveTo(p.x, p.y + p.s); c.lineTo(p.x + p.s, p.y); c.stroke(); c.setLineDash([]);
    c.strokeStyle = T.line; c.strokeRect(p.x + 0.5, p.y + 0.5, p.s - 1, p.s - 1);
    const lut = curveLut(this.points);
    c.strokeStyle = curveColor; c.lineWidth = 2; c.beginPath();
    lut.forEach((v, x) => { const [px, py] = this.toPx(x, v); if (x) c.lineTo(px, py); else c.moveTo(px, py); }); c.stroke();
    this.points.forEach(([x, y], i) => { const [px, py] = this.toPx(x, y); c.beginPath(); c.arc(px, py, 5, 0, Math.PI * 2); c.fillStyle = i === this.sel ? curveColor : T.field; c.fill(); c.lineWidth = 2; c.strokeStyle = curveColor; c.stroke(); });
  }
}

// ---------------------------------------------------------------- 보정 화면
const Edit = (() => {
  const CH = [["rgb", "RGB", null], ["r", K("빨강"), "#E5736B"], ["g", K("초록"), "#7BC48E"], ["b", K("파랑"), "#6FA0E0"]];   // null = 테마 글자색
  const S = { photos: [], idx: 0, ch: "rgb", adj: null, mono: false, img: null, before: false, grid: 3, gridHold: false,
              filter: "all", sel: [], anchor: 0, undo: [], last: "null", dropper: null, hist: null, loadSeq: 0 };
  let curve;
  const cv = $("eCanvas"), gcv = $("eGrid"), geo = document.createElement("canvas");
  const msg = (t, ok) => { const m = $("msg2"); m.textContent = t || ""; m.style.color = ok ? "var(--ok)" : ""; };
  const adj = (create) => { if (!S.adj && create) S.adj = defaultAdj(); return S.adj; };

  // ------------------------------------------------------------ 사진 목록 (아래 필름 스트립)
  function buildStrip() {
    const st = $("strip"); st.innerHTML = "";
    S.photos.forEach((p, i) => {
      const b = el("button", "sthumb"); b.type = "button"; b.setAttribute("role", "option");
      const img = el("img"); img.loading = "lazy"; img.alt = ""; img.src = thumbUrl(i, 160, p.v + p.name);
      const dot = el("span", "dot");
      b.append(img, dot, el("span", "num", pad2(i + 1)));
      b.onclick = (e) => pick(i, e);
      st.append(b);
    });
    refreshStrip();
  }
  // 클릭 = 그 사진 열기, Ctrl · Shift + 클릭 = 여러 장 고르기 ('여러 장에 적용'의 대상)
  function pick(i, e) {
    const visible = (k) => !$("strip").children[k].hidden;
    if (e.shiftKey) {
      const [a, b] = [Math.min(S.anchor, i), Math.max(S.anchor, i)];
      S.sel = Array.from({ length: b - a + 1 }, (_, k) => a + k).filter(visible); refreshStrip(); return;
    }
    if (e.ctrlKey || e.metaKey) {
      const cur = S.sel.length ? S.sel : [S.idx];
      S.sel = cur.includes(i) ? cur.filter((x) => x !== i) : [...cur, i].sort((x, y) => x - y);
      S.anchor = i; refreshStrip(); return;
    }
    S.anchor = i; load(i);
  }
  function refreshStrip() {
    const kids = $("strip").children;
    S.photos.forEach((p, i) => {
      const b = kids[i]; if (!b) return;
      b.classList.toggle("sel", i === S.idx); b.classList.toggle("multi", S.sel.length > 1 && S.sel.includes(i)); b.classList.toggle("ex", !!p.ex); b.setAttribute("aria-selected", i === S.idx || S.sel.includes(i));
      b.querySelector(".dot").hidden = !p.edited;
      b.title = `${p.name} · ${p.edited ? p.desc : T("원본")}`;
      b.hidden = (S.filter === "done" && !p.edited) || (S.filter === "todo" && p.edited);
    });
    const nDone = S.photos.filter((p) => p.edited).length, nTot = S.photos.length;
    $("eCount").textContent = T("보정 {0} / {1}", nDone, nTot) + (S.sel.length > 1 ? " · " + T("{0}장 선택", S.sel.length) : "");
    $("eProg").style.width = (nTot ? Math.round(nDone / nTot * 100) : 0) + "%";
  }

  // ------------------------------------------------------------ 사진 열기
  async function load(i) {
    if (!S.photos.length) return;
    flushSave();
    msg("");
    S.idx = (i + S.photos.length) % S.photos.length;
    if (!(S.sel.length > 1 && S.sel.includes(S.idx))) S.sel = [];
    $("prevAdj").disabled = !S.idx;
    refreshStrip();
    const kid = $("strip").children[S.idx]; if (kid) kid.scrollIntoView({ block: "nearest", inline: "nearest" });
    const seq = ++S.loadSeq;
    const j = await api("edit_photo", { row: S.idx });
    if (seq !== S.loadSeq || j.error) return;
    $("eName").textContent = j.name; $("eInfo").textContent = j.info;
    S.adj = j.adjust; S.mono = j.mono; S.last = JSON.stringify(j.adjust);
    for (const k of ["r", "g", "b"]) $("chSeg").querySelector(`[data-ch=${k}]`).disabled = S.mono;
    $$("[data-drop=gray]")[0].disabled = S.mono;
    if (S.mono && S.ch !== "rgb") setChannel("rgb");
    const img = new Image();
    img.onload = () => { if (seq !== S.loadSeq) return; S.img = img; S.hist = histograms(img); $("eEmpty").hidden = true; sync(); render(); };
    img.onerror = () => { $("eEmpty").hidden = false; $("eEmpty").textContent = T("미리보기를 열 수 없습니다"); };
    img.src = imgUrl(`/preview/${S.idx}`, 0, j.v);
  }
  function histograms(img) {
    const c = document.createElement("canvas"), k = Math.min(1, 320 / Math.max(img.width, img.height));
    c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
    const x = c.getContext("2d"); x.drawImage(img, 0, 0, c.width, c.height);
    const d = x.getImageData(0, 0, c.width, c.height).data, h = { rgb: new Array(256).fill(0), r: new Array(256).fill(0), g: new Array(256).fill(0), b: new Array(256).fill(0) };
    for (let i = 0; i < d.length; i += 4) {
      h.r[d[i]]++; h.g[d[i + 1]]++; h.b[d[i + 2]]++;
      h.rgb[Math.floor((d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000)]++;
    }
    return h;
  }

  // ------------------------------------------------------------ 그리기
  function geometrySize(a, before) {
    const w0 = S.img.width, h0 = S.img.height, r90 = ((a && a.rotate) || 0) % 180 !== 0;
    const w = r90 ? h0 : w0, h = r90 ? w0 : h0;
    if (before || !a || !a.angle || !a.auto_crop) return [w, h, w, h];
    const s = straightenScale(w, h, a.angle);
    return [Math.max(1, Math.floor(w / s)), Math.max(1, Math.floor(h / s)), w, h];
  }
  function render() {
    if (!S.img) return;
    const a = S.adj, before = S.before;
    const [ow, oh] = geometrySize(a, before);
    const box = $("viewer").getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const k = Math.min(1, ((box.width - 2) * dpr) / ow, ((box.height - 2) * dpr) / oh);
    const W = Math.max(1, Math.round(ow * k)), H = Math.max(1, Math.round(oh * k));
    geo.width = W; geo.height = H;
    const g = geo.getContext("2d", { willReadFrequently: true });
    g.fillStyle = "#000"; g.fillRect(0, 0, W, H);
    g.save(); g.translate(W / 2, H / 2); g.scale(k, k);
    if (!before && a) { g.rotate(((a.angle || 0) * Math.PI) / 180); if (a.flip) g.scale(-1, 1); }
    if (a && a.rotate) g.rotate((a.rotate * Math.PI) / 180);
    g.imageSmoothingQuality = "high";
    g.drawImage(S.img, -S.img.width / 2, -S.img.height / 2);
    g.restore();
    cv.width = W; cv.height = H;
    cv.style.width = W / dpr + "px"; cv.style.height = H / dpr + "px";
    const c = cv.getContext("2d");
    if (before || isIdentity(a) || (!a.temperature && !a.saturation && ["rgb", "r", "g", "b"].every((x) => isLinear(a.curves[x])))) { c.drawImage(geo, 0, 0); drawGrid(); return; }
    const id = g.getImageData(0, 0, W, H), d = id.data;
    const master = curveLut(a.curves.rgb);
    let lr, lg, lb;
    if (S.mono) { lr = lg = lb = master; }
    else { const cr = curveLut(a.curves.r), cg = curveLut(a.curves.g), cb = curveLut(a.curves.b); lr = cr.map((v) => master[v]); lg = cg.map((v) => master[v]); lb = cb.map((v) => master[v]); }
    const sat = S.mono ? 0 : a.saturation, f = 1 + sat / 100;
    const kt = S.mono ? 0 : (a.temperature / 100) * 0.12;
    const tr = Array.from({ length: 256 }, (_, v) => Math.min(255, Math.floor(v * (1 + kt)))), tb = Array.from({ length: 256 }, (_, v) => Math.min(255, Math.floor(v * (1 - kt))));
    for (let i = 0; i < d.length; i += 4) {
      let r = lr[d[i]], gg = lg[d[i + 1]], b = lb[d[i + 2]];
      if (sat) {
        const L = Math.floor((r * 299 + gg * 587 + b * 114) / 1000);
        r = L + f * (r - L); gg = L + f * (gg - L); b = L + f * (b - L);
        r = r < 0 ? 0 : r > 255 ? 255 : Math.round(r); gg = gg < 0 ? 0 : gg > 255 ? 255 : Math.round(gg); b = b < 0 ? 0 : b > 255 ? 255 : Math.round(b);
      }
      if (kt) { r = tr[r]; b = tb[b]; }
      d[i] = r; d[i + 1] = gg; d[i + 2] = b;
    }
    c.putImageData(id, 0, 0);
    drawGrid();
  }
  let raf = 0;
  const renderSoon = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(render); };
  function drawGrid() {
    const r = cv.getBoundingClientRect(), box = $("viewer").getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    gcv.width = Math.round(box.width * dpr); gcv.height = Math.round(box.height * dpr);
    const c = gcv.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, box.width, box.height);
    const n = S.gridHold && S.grid !== 8 ? 8 : S.grid;
    if (!n || !S.img) return;
    const x0 = r.left - box.left, y0 = r.top - box.top;
    c.strokeStyle = n === 8 ? "rgba(255,255,255,.22)" : "rgba(255,255,255,.35)"; c.lineWidth = 1;
    c.beginPath();
    for (let k = 1; k < n; k++) {
      const x = Math.round(x0 + (r.width * k) / n) + 0.5, y = Math.round(y0 + (r.height * k) / n) + 0.5;
      c.moveTo(x, y0); c.lineTo(x, y0 + r.height); c.moveTo(x0, y); c.lineTo(x0 + r.width, y);
    }
    c.stroke();
  }

  // ------------------------------------------------------------ 컨트롤 ↔ 값
  function sync() {
    const a = S.adj || defaultAdj();
    const ch = CH.find((c) => c[0] === S.ch);
    curve.color = ch[2]; curve.set(a.curves[S.ch]);
    curve.setHist(S.hist ? (S.ch === "rgb" || S.mono ? S.hist.rgb : S.hist[S.ch]) : []);
    syncSpins();
    $("temp").value = a.temperature; $("sat").value = a.saturation;
    $("tempVal").textContent = a.temperature ? (a.temperature > 0 ? "+" : "") + a.temperature : "0";
    $("satVal").textContent = a.saturation ? (a.saturation > 0 ? "+" : "") + a.saturation : "0";
    showAngle(a.angle);
    $("autoCrop").checked = a.auto_crop;
    labels(); geomLabels();
  }
  function syncSpins() {
    const p = curve.points[curve.sel] || [0, 0];
    if (document.activeElement !== $("cIn")) $("cIn").value = p[0];
    if (document.activeElement !== $("cOut")) $("cOut").value = p[1];
    $("cDel").disabled = !(curve.sel > 0 && curve.sel < curve.points.length - 1);
  }
  function labels() {
    const a = S.adj, changed = [];
    for (const [k, n] of CH) {
      const on = !!a && !isLinear(a.curves[k]);
      $("chSeg").querySelector(`[data-ch=${k}]`).textContent = T(n) + (on ? " •" : "");
      if (on) changed.push(T(n));
    }
    $("curveStatus").textContent = a && a.auto && a.auto.level ? T("자동") : changed.join(" · ");
    const col = [["temperature", K("색온도")], ["saturation", K("채도")]].filter(([k]) => a && a[k]).map(([k, n]) => `${T(n)} ${a[k] > 0 ? "+" : ""}${a[k]}`);
    $("colorStatus").textContent = col.join(" · ");
    $("sec1").classList.toggle("has", !!changed.length); $("sec2").classList.toggle("has", !!col.length);
    autoState();
    const e = !isIdentity(a);
    $("eChip").textContent = e ? T("개별 보정됨") : T("원본"); $("eChip").classList.toggle("on", e);
  }
  function geomLabels() {
    const a = S.adj || defaultAdj();
    const parts = a.angle ? [`${a.angle > 0 ? "+" : ""}${a.angle.toFixed(1)}°`] : [];
    if (a.rotate) parts.push(T("회전 {0}°", a.rotate));
    if (a.flip) parts.push(T("반전"));
    $("angleStatus").textContent = parts.join(" · "); $("sec0").classList.toggle("has", parts.length > 0 || !a.auto_crop);
    let t;
    if (!a.angle) t = T("기울기가 0이면 자르지 않아요.");
    else if (a.auto_crop && S.img) { const [, , w, h] = geometrySize(a, false); const s = straightenScale(w, h, a.angle); t = T("가장자리 약 {0}% 잘림 · 빈 모서리 없음", Math.round((1 - 1 / (s * s)) * 100)); }
    else t = T("모서리에 빈 공간(검정)이 생겨요.");
    $("cropInfo").textContent = t;
  }

  // 자동 버튼 — 켜져 있으면 색이 켜지고, 다시 누르면 누르기 전 값으로. 손으로 바꾸면 값은 두고 표시만 꺼진다
  function autoState() {
    const au = (S.adj && S.adj.auto) || {};
    $("autoTilt").setAttribute("aria-pressed", String(!!au.tilt)); $("autoLevel").setAttribute("aria-pressed", String(!!au.level));
    $("autoInfo").hidden = !au.level; $("autoInfo").textContent = au.level ? au.level.text : "";
    if (au.level) $("autoMode").value = au.level.mode;
  }
  const manual = (key) => { if (S.adj && S.adj.auto) { delete S.adj.auto[key]; if (!Object.keys(S.adj.auto).length) delete S.adj.auto; } };
  const setAuto = (key, v) => { const a = adj(true); a.auto = { ...(a.auto || {}), [key]: v }; };
  async function tiltToggle() {
    if (!S.img) return;
    const row = S.idx, on = S.adj && S.adj.auto && S.adj.auto.tilt;
    if (on) { manual("tilt"); putAngle(on.prev); return; }
    const a = S.adj || defaultAdj(), j = await api("edit_auto_tilt", { row, rotate: a.rotate, flip: a.flip });
    if (j.angle == null || row !== S.idx) return;
    App.status(j.msg, "ok");
    if (j.angle) setAuto("tilt", { prev: a.angle });
    putAngle(j.angle);
  }
  async function levelOn() {
    if (!S.img) return;
    const row = S.idx, mode = $("autoMode").value, j = await api("edit_auto_level", { row, mode });
    if (!j.curves || row !== S.idx) return;
    const a = adj(true), prev = a.auto && a.auto.level ? a.auto.level.prev : a.curves;
    a.curves = j.curves;
    if (["rgb", "r", "g", "b"].every((c) => isLinear(j.curves[c]))) { manual("level"); App.status(T("자동 레벨: 이미 맞아요"), "ok"); }
    else setAuto("level", { mode, prev, text: j.text });
    setChannel(mode === "rgb" || S.mono ? "rgb" : "r"); changed();
  }
  function levelToggle() {
    const on = S.adj && S.adj.auto && S.adj.auto.level;
    if (!on) return levelOn();
    S.adj.curves = on.prev; manual("level"); setChannel(S.ch); changed();
  }
  // 구역 하나만 원래대로
  function resetSec(sec) {
    const a = adj(true), d = defaultAdj();
    for (const k of { geo: ["rotate", "angle", "flip", "auto_crop"], tone: ["curves"], color: ["temperature", "saturation"] }[sec]) a[k] = d[k];
    manual({ geo: "tilt", tone: "level" }[sec]); sync(); changed();
  }

  // 값이 바뀐 뒤 공통: 표시 · 다시 그리기 · 저장 예약
  let saveTimer = null;
  function changed() {
    labels(); geomLabels(); renderSoon();
    const p = S.photos[S.idx];
    if (p) { p.edited = !isIdentity(S.adj); refreshStrip(); }
    clearTimeout(saveTimer); saveTimer = setTimeout(save, 250);
  }
  async function save() {
    saveTimer = null;
    const row = S.idx, a = isIdentity(S.adj) ? null : S.adj, now = JSON.stringify(a);
    if (now !== S.last) { remember([[row, JSON.parse(S.last)]]); S.last = now; }
    const j = await api("edit_set", { row, adjust: a }, { quiet: true });
    if (j.rows) for (const r of j.rows) Object.assign(S.photos[r.i], r);
    refreshStrip();
  }
  function flushSave() { if (saveTimer) { clearTimeout(saveTimer); return save(); } return null; }

  // ------------------------------------------------------------ 되돌리기 (Ctrl+Z) — 보정은 작업 기록에 안 남아서 여기서 따로. 폴더를 닫을 때까지
  function remember(items) {
    if (!items.length) return;
    S.undo.push(items); if (S.undo.length > 60) S.undo.shift();
    $("undoAdj").disabled = false;
  }
  async function undo() {
    await flushSave();
    const items = S.undo.pop();
    $("undoAdj").disabled = !S.undo.length;
    if (!items) { App.status(T("되돌릴 보정이 없어요")); return; }
    const j = await api("edit_restore", { items });
    if (!j.rows) return;
    for (const r of j.rows) Object.assign(S.photos[r.i], r);
    await load(items.length === 1 ? items[0][0] : S.idx);
    const t = items.length > 1 ? T("{0}장의 보정을 되돌렸어요", items.length) : T("마지막 보정을 되돌렸어요");
    msg(t, true); App.status(t, "ok");
  }

  // ------------------------------------------------------------ 여러 장에 적용
  const chosen = (name) => (document.querySelector(`#applyDlg input[name=${name}]:checked`) || {}).value;
  const parts = () => $$("#apParts input").filter((x) => x.checked).map((x) => x.value);
  function applyRows() {
    const copy = chosen("apWhat") === "copy";
    const all = S.photos.map((p, i) => i).filter((i) => !S.photos[i].ex);
    const rows = chosen("apWhere") === "sel" ? S.sel : all;
    return copy ? rows.filter((i) => i !== S.idx) : rows;          // 이 사진은 이미 그 값
  }
  function applyRefresh() {
    const copy = chosen("apWhat") === "copy", n = applyRows().length, none = copy && isIdentity(S.adj);
    $("apParts").classList.toggle("off", !copy); $$("#apParts input").forEach((x) => (x.disabled = !copy));
    $("apGo").textContent = T("{0}장에 적용", n); $("apGo").disabled = !n || (copy && !parts().length);
    $("apNote").hidden = !none;
    $("apNote").querySelector("span").textContent = none ? T("이 사진은 보정 값이 없어요. 적용하면 고른 구역이 원본으로 돌아가요.") : "";
  }
  async function applyOpen() {
    if (!S.photos.length) return;
    await flushSave();
    const multi = S.sel.length > 1, all = S.photos.filter((p) => !p.ex).length, ex = S.photos.length - all;
    const d = await api("edit_describe", { adjust: isIdentity(S.adj) ? null : S.adj });
    $("apDesc").textContent = d.text || "";
    $("apSel").textContent = multi ? T("고른 사진 {0}장", S.sel.length) : T("고른 사진 — 필름 스트립에서 Ctrl · Shift + 클릭으로 골라요");
    $("apAll").textContent = T("전체 사진 {0}장", all) + (ex ? " · " + T("제외 {0}장은 빼고", ex) : "");
    for (const x of $$("#applyDlg input[name=apWhere]")) { x.checked = x.value === (multi ? "sel" : "all"); if (x.value === "sel") x.disabled = !multi; }
    applyRefresh(); modal($("applyDlg"));
  }
  async function applyRun() {
    const rows = applyRows(), copy = chosen("apWhat") === "copy";
    $("applyDlg").close(); $("applyMany").disabled = true;
    let j;
    if (copy) j = await api("edit_apply", { rows, adjust: S.adj || defaultAdj(), parts: parts() });
    else {
      j = await api("edit_auto_all", { rows, mode: $("autoMode").value });
      if (!j.error) { const r = await pollJob("auto_all", (st) => App.status(st.msg, "keep")); j = r.result || { error: r.error }; }
    }
    $("applyMany").disabled = false;
    if (j.error || !j.rows) { App.status(j.error || "", "bad"); return; }
    for (const r of j.rows) if (S.photos[r.i]) Object.assign(S.photos[r.i], r);
    remember(j.undo || []);
    await load(S.idx);
    const bad = (j.errors || []).length, t = T("{0}장에 적용했어요 · Ctrl+Z 로 되돌려요", j.rows.length);
    msg(IS_MAC ? t.replace("Ctrl+Z", "⌘Z") : t, !bad); App.status(bad ? j.errors[0] : IS_MAC ? t.replace("Ctrl+Z", "⌘Z") : t, bad ? "bad" : "ok");
  }

  function setChannel(ch) { S.ch = ch; pressSeg($("chSeg"), "data-ch", ch); sync(); }
  const showAngle = (deg) => { $("angle").value = Math.round(Math.max(-15, Math.min(15, deg)) * 10); if (document.activeElement !== $("angleIn")) $("angleIn").value = deg.toFixed(1); };
  function putAngle(deg) {
    deg = Math.round(Math.max(-45, Math.min(45, deg || 0)) * 10) / 10;
    adj(true).angle = deg; showAngle(deg); changed();
  }
  function setAngle(deg) { manual("tilt"); putAngle(deg); }     // 손으로
  function setDropper(kind) {
    S.dropper = S.dropper === kind ? null : kind;
    for (const b of $$("[data-drop]")) b.setAttribute("aria-pressed", String(b.dataset.drop === S.dropper));
    cv.style.cursor = S.dropper ? "crosshair" : "";
    const names = { black: T("검정점"), gray: T("회색점"), white: T("흰점") };
    $("eHint").hidden = !S.dropper;
    if (S.dropper) $("eHint").textContent = T("{0} 스포이트: 사진에서 기준이 될 곳을 클릭하세요.", names[S.dropper]);
  }
  async function picked(e) {
    if (!S.dropper || !S.img) return;
    const r = cv.getBoundingClientRect();
    const x = Math.round(((e.clientX - r.left) / r.width) * (geo.width - 1)), y = Math.round(((e.clientY - r.top) / r.height) * (geo.height - 1));
    const d = geo.getContext("2d").getImageData(Math.max(0, x - 2), Math.max(0, y - 2), 5, 5).data;
    const s = [0, 0, 0]; let n = 0;
    for (let i = 0; i < d.length; i += 4) { s[0] += d[i]; s[1] += d[i + 1]; s[2] += d[i + 2]; n++; }
    const sample = s.map((v) => Math.round(v / n));
    const a = adj(true), kind = S.dropper;
    const j = await api("edit_dropper", { curves: a.curves, kind, sample, mono: S.mono });
    if (j.curves) { manual("level"); a.curves = j.curves; msg(j.text, true); setDropper(kind); sync(); changed(); }
  }

  // ------------------------------------------------------------ 연결
  function init() {
    curve = new CurveEditor($("curve"), () => { manual("level"); adj(true).curves[S.ch] = curve.points.map((p) => [...p]); syncSpins(); changed(); }, syncSpins);
    $("ePrev").onclick = () => load(S.idx - 1); $("eNext").onclick = () => load(S.idx + 1);
    $("undoAdj").onclick = undo; $("applyMany").onclick = applyOpen; $("apGo").onclick = applyRun;
    $$("#applyDlg input").forEach((x) => (x.onchange = applyRefresh));
    onSeg($("gridSeg"), "data-g", (v) => { S.grid = Number(v); drawGrid(); });
    onSeg($("filterSeg"), "data-f", (v) => { S.filter = v; refreshStrip(); });
    onSeg($("chSeg"), "data-ch", setChannel);
    $("beforeBtn").onclick = () => { S.before = !S.before; $("beforeBtn").setAttribute("aria-pressed", S.before); $("beforeBtn").textContent = S.before ? T("보정 후 보기") : T("보정 전 보기"); render(); };
    for (const b of $$("[data-resetsec]")) b.onclick = (e) => { e.preventDefault(); e.stopPropagation(); resetSec(b.dataset.resetsec); };
    $("autoTilt").onclick = tiltToggle;
    $("angleIn").onchange = () => { setAngle(Number($("angleIn").value)); $("angleIn").value = S.adj.angle.toFixed(1); };
    $("angleIn").onkeydown = (e) => { if (e.key === "Enter") $("angleIn").blur(); };
    const ang = $("angle");
    ang.oninput = () => setAngle(Number(ang.value) / 10);
    ang.onpointerdown = () => { S.gridHold = true; drawGrid(); };
    ang.onpointerup = ang.onpointercancel = () => { S.gridHold = false; drawGrid(); };
    for (const b of $$("[data-rot]")) b.onclick = () => { const a = adj(true), d = Number(b.dataset.rot) * (a.flip ? -1 : 1); a.rotate = (((a.rotate + d) % 360) + 360) % 360; changed(); };
    $("flipBtn").onclick = () => { const a = adj(true); a.flip = !a.flip; a.angle = -a.angle || 0;          // 맞춰 둔 수평이 틀어지지 않게
      if (a.auto && a.auto.tilt) a.auto.tilt.prev = -a.auto.tilt.prev || 0; showAngle(a.angle); changed(); };
    $("autoCrop").onchange = () => { adj(true).auto_crop = $("autoCrop").checked; changed(); };
    $("autoLevel").onclick = levelToggle;
    $("autoMode").onchange = () => { if (S.adj && S.adj.auto && S.adj.auto.level) levelOn(); };   // 켜져 있으면 바로 다시 계산
    $("fine").ontoggle = () => { if (!$("fine").open && S.dropper) setDropper(S.dropper); };
    $("curvePreset").onchange = () => { const v = $("curvePreset").value; $("curvePreset").value = ""; const p = (S.presets || []).find((x) => x[0] === v); if (p) { manual("level"); curve.set(p[2]); adj(true).curves[S.ch] = p[2].map((q) => [...q]); syncSpins(); changed(); } };
    $("cIn").onchange = () => curve.setSel(Number($("cIn").value), null);
    $("cOut").onchange = () => curve.setSel(null, Number($("cOut").value));
    $("cDel").onclick = () => curve.del();
    $("resetCh").onclick = () => { manual("level"); curve.set(LINEAR); adj(true).curves[S.ch] = LINEAR.map((p) => [...p]); syncSpins(); changed(); };
    for (const b of $$("[data-drop]")) b.onclick = () => setDropper(b.dataset.drop);
    cv.addEventListener("click", picked);
    for (const [id, key, lab] of [["temp", "temperature", "tempVal"], ["sat", "saturation", "satVal"]]) {
      $(id).oninput = () => { const v = Number($(id).value); adj(true)[key] = v; $(lab).textContent = v ? (v > 0 ? "+" : "") + v : "0"; changed(); };
    }
    $("prevAdj").onclick = async () => {
      if (!S.idx) return;
      const j = await api("edit_photo", { row: S.idx - 1 });
      S.adj = j.adjust ? { ...j.adjust, auto: undefined } : null; sync(); changed();
    };
    $("resetAdj").onclick = () => {
      if (isIdentity(S.adj)) return;
      S.adj = null; sync(); changed();
      const t = T("이 사진의 보정을 초기화했어요 · Ctrl+Z 로 되돌려요"); msg(IS_MAC ? t.replace("Ctrl+Z", "⌘Z") : t, true);
    };
    new ResizeObserver(() => renderSoon()).observe($("viewer"));
    document.addEventListener("keydown", (e) => {
      if (App.step !== 2 || e.target.closest("input, textarea, select, dialog, canvas")) return;
      if (e.key === "ArrowRight") load(S.idx + 1);
      if (e.key === "ArrowLeft") load(S.idx - 1);
    });
  }

  return {
    init,
    async enter() {
      const j = await api("edit_init");
      S.presets = j.presets || [];
      opt($("curvePreset"), [["", T("프리셋…")], ...S.presets.map(([k, n]) => [k, n])], "");
      const same = S.photos.length === (j.photos || []).length && S.photos.every((p, i) => p.name === j.photos[i].name && p.v === j.photos[i].v);
      S.photos = j.photos || [];
      if (!same) buildStrip(); else refreshStrip();
      const has = S.photos.length > 0;
      $("eEmpty").hidden = has; cv.hidden = !has;
      if (!has) { $("eName").textContent = ""; $("eEmpty").textContent = T("이 폴더에는 사진이 없어요"); $("eInfo").textContent = ""; S.img = null; refreshStrip(); return; }
      if (!same) S.idx = Math.min(S.idx, S.photos.length - 1);
      load(S.idx);
    },
    undo,
    async leave() { await flushSave(); await api("edit_flush", {}, { quiet: true }); },
    stateChanged() { S.idx = 0; S.photos = []; S.img = null; S.sel = []; S.anchor = 0; S.undo = []; $("undoAdj").disabled = true; msg(""); },
  };
})();
App.pages[2] = Edit;
