// Still+ 웹 화면 — 공통: 서버 호출, 번역, 작은 도구, 창(확인 · 입력), 단계 이동, 작업 기록.
// 파이썬 서버(/api/*)와 JSON으로 이야기한다. 사진별 값의 원본은 서버에 있고, 화면은 보여 주기만 한다.
"use strict";

const TOKEN = new URLSearchParams(location.search).get("t") || "";
// 화면 오류는 파이썬 쪽 기록 파일(stillplus.log)에도 남긴다
const logJs = (msg) => { try { fetch("/api/log_js", { method: "POST", headers: { "Content-Type": "application/json", "X-Token": TOKEN }, body: JSON.stringify({ msg }) }); } catch { /* 기록 실패는 무시 */ } };
window.addEventListener("error", (e) => logJs(`${e.message} @ ${e.filename}:${e.lineno}`));
window.addEventListener("unhandledrejection", (e) => logJs("promise: " + (e.reason && (e.reason.stack || e.reason.message) || e.reason)));
const $ = (id) => document.getElementById(id);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
// 아이콘 — index.html 의 SVG 스프라이트(#i-이름)를 가리킨다. 색은 글자색(currentColor)을 따라간다.
// cls: "f" 채운 아이콘(star · crown) · "sm" 12px · "lg" 18px
function icon(name, cls) {
  const NS = "http://www.w3.org/2000/svg";
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("class", cls ? "ic " + cls : "ic");
  s.setAttribute("aria-hidden", "true");
  const u = document.createElementNS(NS, "use");
  u.setAttribute("href", "#i-" + name);
  s.append(u);
  return s;
}
const pad2 = (n) => String(n).padStart(2, "0");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const imgUrl = (path, w, v) => `${path}?t=${encodeURIComponent(TOKEN)}${w ? "&w=" + w : ""}${v != null ? "&v=" + v : ""}`;
const thumbUrl = (i, w, v) => imgUrl(`/thumb/${i}`, w, v);

// ================================================================ 번역
// 화면 문구는 한국어 원문을 그대로 키로 쓴다 (파이썬 tr() 과 같은 카탈로그 assets/locales/<언어>.json).
let CAT = {};
const K = (s) => s;   // 번역할 문구 표시 (상수 목록용 — 쓸 때 T()로 번역)
function T(s, ...args) {
  const t = CAT[s] || s;
  return args.length ? t.replace(/\{(\d+)\}/g, (m, i) => (args[i] ?? m)) : t;
}
const IS_MAC = /Mac/i.test(navigator.platform || navigator.userAgent || "");
const TR_ATTRS = ["title", "placeholder", "aria-label", "data-none"];
function translateDOM(root = document.body) {
  if (!Object.keys(CAT).length) return;
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walk.nextNode()) nodes.push(walk.currentNode);
  for (const n of nodes) {
    if (n.parentElement && /^(SCRIPT|STYLE)$/.test(n.parentElement.tagName)) continue;
    const raw = n.nodeValue, key = raw.trim();
    if (key && CAT[key]) n.nodeValue = raw.replace(key, CAT[key]);
  }
  for (const a of TR_ATTRS) for (const e of root.querySelectorAll(`[${a}]`)) { const v = e.getAttribute(a); if (CAT[v]) e.setAttribute(a, CAT[v]); }
}

// ================================================================ 서버
async function api(name, body = {}, opt = {}) {
  let j;
  try {
    const r = await fetch("/api/" + name, { method: "POST", headers: { "Content-Type": "application/json", "X-Token": TOKEN }, body: JSON.stringify(body) });
    j = await r.json();
  } catch (e) { j = { error: T("앱과 연결이 끊겼어요. 창을 닫고 다시 열어 주세요.") }; }
  if (j.error && !opt.quiet) App.status(j.error, "bad");
  return j;
}
async function pollJob(name, onTick, every = 250) {
  for (;;) {
    const j = await api("job", { name }, { quiet: true });
    if (onTick) onTick(j);
    if (!j.running) return j;
    await sleep(every);
  }
}
// 진행 표시 (오른쪽 아래): .prog > .bar > div, .ptext, 중지 버튼
function progress(box) {
  return {
    show(on = true) { box.hidden = !on; },
    set(n, total, text) {
      box.querySelector(".bar > div").style.width = total ? `${Math.min(100, (100 * n) / total)}%` : "0";
      box.querySelector(".ptext").textContent = text || "";
    },
  };
}

// ================================================================ 작은 도구
function opt(sel, items, keep) {
  sel.innerHTML = "";
  for (const [v, t] of items) { const o = el("option", "", t); o.value = v; sel.append(o); }
  if (keep != null && items.some(([v]) => v === keep)) sel.value = keep;
}
function pressSeg(seg, attr, val) { for (const b of seg.querySelectorAll(`[${attr}]`)) b.setAttribute("aria-pressed", String(b.getAttribute(attr) === String(val))); }
function onSeg(seg, attr, fn) { seg.addEventListener("click", (e) => { const b = e.target.closest(`[${attr}]`); if (b && !b.disabled) { pressSeg(seg, attr, b.getAttribute(attr)); fn(b.getAttribute(attr)); } }); }
function radio(name) { const r = document.querySelector(`input[name=${name}]:checked`); return r ? r.value : ""; }
function setRadio(name, v) { for (const r of $$(`input[name=${name}]`)) r.checked = r.value === v; }
function fmtSize(b) { return b > 1048576 ? `${(b / 1048576).toFixed(1)}MB` : `${Math.round(b / 1024)}KB`; }

function makeStars(box, onPick) {
  box.innerHTML = "";
  const btns = [1, 2, 3, 4, 5].map((n) => {
    const b = el("button"); b.append(icon("star", "f lg")); b.type = "button"; b.setAttribute("aria-label", T("{0}점", n));
    b.onclick = () => onPick(box._v === n && !box._mixed ? 0 : n);
    box.append(b); return b;
  });
  const state = el("span", "state"); const x = el("button", "x"); x.append(icon("close"));
  x.type = "button"; x.title = box.dataset.none; x.setAttribute("aria-label", box.dataset.none); x.onclick = () => onPick(null);
  box.append(state, x);
  box.set = (v, mixed = false) => {
    box._v = v; box._mixed = mixed;
    btns.forEach((b, k) => b.classList.toggle("on", !mixed && v != null && k < v));
    state.textContent = mixed ? T("여러 값") : v == null ? box.dataset.none : v === 0 ? T("등급 없음") : "";
    x.hidden = v == null && !mixed;
  };
  box.set(null);
}

// ================================================================ 창: 확인 · 입력 · 알림
// 창을 열면 창 자체에 초점을 둔다 — 첫 버튼에 초점 테두리가 생기지 않게 (Tab 을 누르면 첫 버튼으로)
function modal(dlg) { if (!dlg.open) { dlg.showModal(); dlg.tabIndex = -1; dlg.focus({ preventScroll: true }); } return dlg; }
document.addEventListener("click", (e) => { const c = e.target.closest("[data-close]"); if (c) c.closest("dialog").close(); });

function ask(text, o = {}) {
  const d = $("askDlg");
  $("askTitle").textContent = o.title || T("확인");
  $("askText").textContent = text;
  const inp = $("askInput"); inp.hidden = o.input == null; inp.value = o.input ?? "";
  $("askYes").textContent = o.ok || T("확인");
  $("askNo").textContent = o.cancel || T("취소"); $("askNo").hidden = !!o.alert;
  return new Promise((res) => {
    d.onclose = () => res(d.returnValue === "ok" ? (o.input != null ? inp.value : true) : (o.input != null ? null : false));
    d.returnValue = ""; modal(d); (o.input != null ? inp : $("askYes")).focus();
  });
}
const alertBox = (text, title) => ask(text, { title, alert: true });

// 저장 확인 창 (v6) — 무엇이 몇 장 바뀌는지, 결과 예시, 저장 위치를 보여 주고 묻는다.
// o: {title, sub, icon, stats:[[라벨, 값, tone]], leftTitle, rows:[[전, 후]], more, rightTitle, tree, warn, ok, skipKey}
function confirmSave(o) {
  const key = o.skipKey ? "ss.skip." + o.skipKey : null;
  try { if (key && localStorage.getItem(key) === "1") return Promise.resolve(true); } catch (e) { /* 저장소 없음 → 늘 묻기 */ }
  const d = $("saveDlg");
  $("svTitle").textContent = o.title; $("svSub").textContent = o.sub || "";
  $("svIcon").setAttribute("href", "#i-" + (o.icon || "folder"));
  const st = $("svStats"); st.textContent = "";
  for (const [k, v, tone] of o.stats || []) { const c = el("span", "svst " + (tone || "")); c.append(el("b", "", v), el("span", "", k)); st.append(c); }
  const rows = o.rows || [], L = $("svLeft");
  $("svLTitle").textContent = o.leftTitle || ""; L.textContent = ""; L.parentElement.hidden = !rows.length;
  for (const [a, b] of rows) { const r = el("div", "svrow"); r.append(el("span", "faint", a), el("span", "", b)); L.append(r); }
  if (o.more) L.append(el("p", "faint small", o.more));
  $("svRTitle").textContent = o.rightTitle || ""; $("svRight").textContent = o.tree || "";
  $("svWarnText").textContent = o.warn || ""; $("svWarn").hidden = !o.warn;
  $("svYes").textContent = o.ok || T("저장");
  $("svSkip").checked = false; $("svSkip").closest("label").hidden = !key;
  return new Promise((res) => {
    let ok = false;
    $("svYes").onclick = () => { ok = true; d.close(); };
    $("svNo").onclick = () => d.close();
    d.onclose = () => { if (ok && key && $("svSkip").checked) { try { localStorage.setItem(key, "1"); } catch (e) { /* 무시 */ } } res(ok); };
    modal(d); $("svYes").focus();
  });
}

// 폴더 · 파일 고르기 — 앱 창이면 운영체제 대화상자, 브라우저로 열었으면 경로를 직접 묻는다
async function pickFolder(start) {
  const j = await api("choose_folder", { start: start || "" });
  if (j.path === null && !window.pywebview) return ask(T("폴더 경로를 넣어 주세요 (브라우저로 열었을 때만 이렇게 물어요)"), { input: start || "" });
  return j.path;
}

// ================================================================ 화면 테마 · 글자 크기
const Look = {
  theme: "dark", fz: "m",
  apply(theme = this.theme, fz = this.fz) {
    this.theme = theme; this.fz = fz;
    const light = theme === "light" || (theme === "system" && matchMedia("(prefers-color-scheme: light)").matches);
    document.documentElement.dataset.theme = light ? "light" : "dark";
    document.documentElement.dataset.fz = fz;
  },
};
matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => Look.theme === "system" && Look.apply());

// ================================================================ 앱
const App = {
  P: {},              // 처음 받은 값 (프리셋, ExifTool, 라이선스…)
  state: null,        // 불러온 폴더 상태 (사진 목록)
  step: 0,
  pro: false,         // Pro 기능을 켠 판인지 (서버 catalog 의 pro 값으로 채움)
  pages: [],          // 단계별 화면 모듈 {enter(), leave?(), stateChanged?()}
  lic: { features: {} },
  inits: [],          // 창(대화상자) 모듈의 준비 함수

  status(text, tone) {
    const s = $("statusBar"); s.textContent = text || ""; s.className = "statusbar " + (tone || "");
    clearTimeout(this._st); if (text && tone !== "keep") this._st = setTimeout(() => { if (s.textContent === text) { s.textContent = this.P.exiftool_text || ""; s.className = "statusbar"; } }, 9000);
  },
  async go(i) {
    Viewer.close();
    if (typeof Home !== "undefined") Home.hide();   // 홈(최근 폴더)을 보고 있었으면 작업 화면으로
    const prev = this.pages[this.step];
    if (prev && prev.leave && i !== this.step) await prev.leave();
    this.step = i;
    $$(".page").forEach((p, k) => (p.hidden = k !== i));
    $$("#steps .step").forEach((b, k) => { b.classList.toggle("on", k === i); if (k === i) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
    const page = this.pages[i];
    if (page && page.enter) page.enter();
  },
  // 폴더를 새로 열었거나 파일 이름 · 위치가 바뀌었을 때 — 모든 단계가 알게
  setState(st) {
    Viewer.close();
    this.state = st;
    document.body.classList.toggle("nofolderyet", !st.folder);   // 폴더가 없으면 2~4단계는 [폴더 열기]만 보임
    $("docTitle").textContent = st.folder || "Still+"; $("docTitle").title = st.path || "";
    for (const p of this.pages) if (p && p.stateChanged) p.stateChanged(st);
  },
  async refreshState() { const st = await api("state"); if (st.photos) this.setState(st); return st; },
  async needPro(feature) {
    if (this.lic.features[feature]) return true;
    await Dialogs.pro(feature);
    return !!this.lic.features[feature];
  },

  async start() {
    const j0 = await api("catalog", {}, { quiet: true });
    CAT = j0.cat || {};
    Look.apply(j0.theme || "dark", j0.fz || "m");
    this.pro = !!j0.pro;
    document.documentElement.classList.toggle("free", !this.pro);   // 무료판이면 Pro 화면을 숨김
    document.documentElement.lang = j0.lang || "ko";
    translateDOM();
    if (IS_MAC) {   // Mac 은 Ctrl 대신 ⌘ (단축키 처리는 ctrlKey || metaKey 로 이미 둘 다 받음)
      document.documentElement.classList.add("mac");
      $$("kbd, [data-mac-ctrl]").forEach((e) => (e.textContent = e.textContent.replace(/Ctrl\s?\+\s?/g, "⌘").replace(/Ctrl/g, "⌘")));
    }
    for (const f of this.inits) f();
    $$("#steps .step").forEach((b) => (b.onclick = () => this.go(Number(b.dataset.step))));
    $$("[data-go]").forEach((b) => (b.onclick = () => this.go(Number(b.dataset.go))));
    $("historyBtn").onclick = () => History.show();
    $("undoBtn").onclick = () => History.undo();
    $("homeBtn").onclick = () => Home.show();
    // 오른쪽 패널 접기 · 펴기 (사진을 크게 볼 때) — 이 PC 에 기억
    const panel = (on) => { document.body.classList.toggle("nopanel", !on); $("panelBtn").setAttribute("aria-pressed", String(!on)); try { localStorage.setItem("ss.panel", on ? "1" : "0"); } catch (e) { /* 저장 못 해도 됨 */ } };
    let pv = "1"; try { pv = localStorage.getItem("ss.panel") || "1"; } catch (e) { /* 기본값 */ }
    panel(pv !== "0");
    $("panelBtn").onclick = () => panel(document.body.classList.contains("nopanel"));
    document.addEventListener("keydown", (e) => {
      if (e.key === "F1") { e.preventDefault(); Help.open(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "o" && App.openFolder) { e.preventDefault(); App.openFolder(); }
      else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "z") {
        // 글자를 넣는 칸에서는 보통의 글자 되돌리기, 창이 떠 있으면 아무것도 안 함
        if (e.target.closest("textarea, select, input:not([type=range]):not([type=checkbox])") || document.querySelector("dialog[open]:not(.inline)")) return;
        e.preventDefault();
        const page = this.pages[this.step];
        if (page && page.undo) page.undo(); else History.quick();
      }
    });
    const j = await api("init");
    this.P = j; this.lic = j.license || this.lic;
    this.status(j.exiftool_text, j.exiftool ? "" : "bad");
    for (const p of this.pages) if (p && p.init) p.init(j);
    if (j.state) this.setState(j.state);
    this.go(0);
    Home.load();
  },
};

// ================================================================ 폴더 끌어다 놓기
// 브라우저 안에서는 놓은 폴더의 실제 위치를 알 수 없다 → 앱 창(파이썬 쪽 drop 처리)이 위치를 알아내 Drop.got() 을 부른다.
const Drop = {
  _t: 0, _depth: 0,
  isFiles: (e) => !!e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files"),
  veil(on) { $("dropVeil").hidden = !on; if (!on) this._depth = 0; },
  init() {
    document.addEventListener("dragenter", (e) => { if (!this.isFiles(e)) return; e.preventDefault(); this._depth++; if (!document.querySelector("dialog[open]:not(.inline)")) this.veil(true); });
    document.addEventListener("dragover", (e) => { if (this.isFiles(e)) e.preventDefault(); });
    document.addEventListener("dragleave", (e) => { if (this.isFiles(e) && --this._depth <= 0) this.veil(false); });
    document.addEventListener("drop", (e) => {
      if (!this.isFiles(e)) return;
      e.preventDefault(); this.veil(false);
      if (document.querySelector("dialog[open]:not(.inline)")) return;
      clearTimeout(this._t);
      this._t = setTimeout(() => App.status(T("놓은 폴더의 위치를 알 수 없어요. [폴더 열기]로 열어 주세요."), "bad"), 1500);
    });
  },
  async got(path) {
    if (document.querySelector("dialog[open]:not(.inline)")) return;
    clearTimeout(this._t);
    if (path) await App.openFolder(path);
  },
};
App.inits.push(() => Drop.init());

// ================================================================ 작업 기록
const History = {
  STEPS: { 1: ["EXIF", "type"], 2: [K("파일명 · 폴더"), "folder"], 3: [K("보정"), "sliders"], 4: [K("내보내기"), "download"], 5: [K("업로드"), "upload"] },
  /** 되돌리면 어떻게 되는지 한 줄 — "내보내기 · 15장 — 만든 파일 15장을 지워요" */
  effect(it) {
    const n = it.count || "";
    const what = { export: T("만든 파일 {0}장을 지워요", n), copy: T("복사해 만든 파일 {0}장을 지워요", n),
      rename: T("파일 이름을 원래대로 돌려요"), move: T("사진을 원래 폴더로 돌려 놓아요"),
      exif: T("EXIF 를 쓰기 전 값으로 되돌려요") }[it.kind];
    return what ? `${it.text} — ${what}` : it.text;
  },
  async show() {
    const j = await api("history");
    $("histSub").textContent = j.folder ? T("{0} 폴더에서 한 작업이에요. 최신이 위, 되돌리기는 맨 위 작업부터 하나씩 할 수 있어요.", j.folder) : T("폴더를 먼저 불러오세요.");
    const ol = $("histList"); ol.innerHTML = "";
    if (!j.items?.length) ol.append(el("li", "empty", T("아직 기록이 없어요.")));
    let next = null;
    for (const it of j.items || []) {
      if (it.next) next = it;
      const li = el("li", it.next ? "next" : it.undone ? "undone" : "");
      const [name, ic] = this.STEPS[it.step] || ["", "history"];
      const txt = el("span", "ht"); txt.append(el("b", "", it.title));
      const sub = it.undone ? T("되돌림") : !it.undoable ? T("되돌릴 수 없음") : "";
      if (it.detail || sub) txt.append(el("span", "", [it.detail, sub].filter(Boolean).join(" · ")));
      li.append(el("span", "tm", it.time), el("span", "hstep", T(name)), icon(ic), txt,
        el("span", "hcnt", it.count ? T("{0}장", it.count) : ""));
      ol.append(li);
    }
    $("histNext").textContent = next ? this.effect(next) : T("되돌릴 작업이 없어요");
    $("undoBtn").disabled = !j.next;
    modal($("histDlg"));
  },
  /** Ctrl+Z — 작업 기록 창을 열지 않고 마지막 작업만 묻고 되돌린다 */
  async quick() {
    const j = await api("history");
    const it = (j.items || []).find((x) => x.next);
    if (!it) { App.status(T("되돌릴 작업이 없어요")); return; }
    if (!(await ask(this.effect(it), { title: T("마지막 작업을 되돌릴까요?"), ok: T("되돌리기") }))) return;
    const r = await api("undo");
    if (r.state) { App.setState(r.state); App.go(App.step); App.status(T("되돌림: {0}", r.undone), "ok"); }
  },
  async undo() {
    const j = await api("history");
    if (!j.next) return;
    $("histDlg").close();
    const ok = await ask(T("'{0}' 작업을 되돌릴까요?", j.next));
    if (!ok) return this.show();
    const r = await api("undo");
    if (r.state) { App.setState(r.state); App.status(T("되돌림: {0}", r.undone), "ok"); }
    this.show();
  },
};
