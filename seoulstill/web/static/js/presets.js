// 카메라 · 렌즈 · 필름 목록 창 — 장비를 추가/복제/삭제/순서 변경/편집.
// [저장]을 누르기 전까지는 화면 안에서만 바뀐다 (취소하면 그대로).
"use strict";

const Presets = (() => {
  const KINDS = ["cameras", "lenses", "films"];   // 예전 내 조합(kits)은 화면에서 뺐다 — 파일의 값은 그대로 둔다
  let D = null, store = null, kind = "cameras", sel = 0, oldName = null;
  const items = () => store[kind];
  const cur = () => items()[sel];
  const req = (k) => D.required[k];
  const empty = (v) => v == null || v === "" || v === 0;
  const missing = (k, x) => D.specs[k].filter((s) => req(k).includes(s.attr) && empty(x[s.attr])).map((s) => s.label);

  function label(x) {
    let extra = "";
    if (kind === "cameras") { const f = D.formats.find(([k]) => k === x.format); extra = [f ? f[1] : "", x.mount].filter(Boolean).join(" · "); }
    else if (kind === "lenses") { const fl = x.focal_length ? `${+x.focal_length}${x.focal_max && x.focal_max > x.focal_length ? "–" + +x.focal_max : ""}mm` : ""; extra = [fl, x.max_aperture ? `f/${+x.max_aperture}` : "", x.mount].filter(Boolean).join(" · "); }
    else if (kind === "films") { const k = D.film_kinds.find(([a]) => a === x.kind); extra = `ISO ${x.iso} · ${k ? k[1] : ""}`; }
    else extra = [x.camera, x.lens, x.film].filter(Boolean).join(" · ");
    if (missing(kind, x).length) extra = "! " + T("필수 항목 빠짐") + (extra ? "  ·  " + extra : "");
    return extra;
  }
  function renderList() {
    const box = $("prList"); box.innerHTML = "";
    items().forEach((x, i) => {
      const b = el("button", "pritem"); b.type = "button"; b.setAttribute("role", "option"); b.setAttribute("aria-selected", i === sel);
      b.classList.toggle("sel", i === sel);
      const l = label(x);
      b.append(el("b", "", x.name), el("span", "small " + (l.startsWith("!") ? "bad" : "muted"), l));
      b.onclick = () => { commitName(); sel = i; renderList(); renderForm(); };
      box.append(b);
    });
    if (!items().length) box.append(el("p", "muted small pad", T("왼쪽 [추가]로 프리셋을 만드세요.")));
    for (const id of ["prDup", "prDel", "prUp", "prDown"]) $(id).disabled = !items().length;
  }
  function mounts() { return [...new Set([...store.cameras, ...store.lenses].map((x) => x.mount).filter(Boolean))].sort(); }
  // 마운트: 쓰고 있는 것 · 그 밖의 것 · 직접 입력
  const NEW_MOUNT = "__new";
  function mountSelect(cur) {
    const w = el("select", "in"), used = mounts();
    const add = (box, v, t) => { const o = el("option", "", t); o.value = v; box.append(o); };
    const group = (name, list) => { if (!list.length) return; const g = el("optgroup"); g.label = name; list.forEach((m) => add(g, m, m)); w.append(g); };
    add(w, "", T("(선택 안 함)"));
    group(T("쓰고 있는 마운트"), used);
    group(T("다른 마운트"), D.mounts.filter((m) => !used.includes(m)));
    add(w, NEW_MOUNT, T("직접 입력…"));
    w.value = cur; w._prev = cur;
    return w;
  }
  async function newMount(s, w) {
    const x = cur(); w.value = w._prev;
    const v = await ask(T("카메라와 렌즈에 같은 이름을 쓰면 서로 맞는 렌즈만 골라 보여요."), { title: T("마운트 이름"), input: "", ok: T("확인") });
    if (v && v.trim() && x === cur()) { x[s.attr] = v.trim(); renderList(); renderForm(); }
  }
  function renderForm() {
    const f = $("prForm"); f.innerHTML = "";
    const x = cur();
    if (!x) { $("prTags").innerHTML = ""; $("prWarn").textContent = ""; return; }
    oldName = x.name;
    const specs = D.specs[kind], reqd = specs.filter((s) => req(kind).includes(s.attr)), optl = specs.filter((s) => !req(kind).includes(s.attr));
    const add = (s, required) => {
      const id = "pr_" + s.attr, lab = el("label", required ? "" : "muted", s.label); lab.htmlFor = id;
      if (required) lab.append(el("span", "req", " *"));
      let w;
      if (s.type === "choice") { w = el("select", "in"); opt(w, [...(required ? [] : [["", T("(선택 안 함)")]]), ...(s.opts === "formats" ? D.formats : D.film_kinds)], x[s.attr] || ""); }
      else if (s.type.startsWith("ref:")) { w = el("select", "in"); opt(w, [["", T("(없음)")], ...store[s.type.slice(4)].map((y) => [y.name, y.name])], x[s.attr] || ""); }
      else if (s.type === "mount") w = mountSelect(x[s.attr] || "");
      else if (s.type === "int") { w = el("input", "in mono"); w.type = "number"; w.min = kind === "kits" ? 0 : 1; w.max = 25600; w.value = x[s.attr] ?? ""; if (kind === "kits") w.placeholder = T("필름 박스 감도"); }
      else if (s.type === "float") { w = el("input", "in mono"); w.inputMode = "decimal"; w.value = x[s.attr] == null ? "" : +x[s.attr]; w.placeholder = T("비워 둘 수 있음"); }
      else { w = el("input", "in"); w.value = x[s.attr] || ""; }
      w.id = id; w.title = s.tip || "";
      w.oninput = w.onchange = () => (s.type === "mount" && w.value === NEW_MOUNT ? newMount(s, w) : commit(s, w));
      if (s.attr === "name") w.onblur = commitName;
      if (required && empty(x[s.attr])) w.classList.add("missing");
      f.append(lab, w);
    };
    reqd.forEach((s) => add(s, true));
    if (optl.length) f.append(el("p", "lab span2", T("선택 사항")));
    optl.forEach((s) => add(s, false));
    check(); tags();
  }
  function commit(s, w) {
    const x = cur(); if (!x) return;
    let v = w.value;
    if (s.type === "int") v = v === "" ? null : Math.max(0, parseInt(v, 10) || 0) || null;
    else if (s.type === "float") { v = v.trim().replace(",", "."); v = v === "" || Number.isNaN(Number(v)) ? null : Number(v); }
    else v = String(v).trim();
    if (s.attr === "name" && !v) return;
    x[s.attr] = v;
    if (s.attr === "focal_length") x.focal_max = null;       // 예전 '줌 최대' 칸의 값 — 초점거리를 고치면 같이 비운다
    if (s.type === "mount") w._prev = v;
    w.classList.toggle("missing", req(kind).includes(s.attr) && empty(v));
    const b = $("prList").children[sel];
    if (b) { b.firstChild.textContent = x.name; const l = label(x); b.lastChild.textContent = l; b.lastChild.className = "small " + (l.startsWith("!") ? "bad" : "muted"); }
    check(); tags();
  }
  // 이름이 바뀌면 같은 이름을 피하고, 그 이름을 쓰던 곳(렌즈 일체형 · 조합)도 함께 고친다
  function commitName() {
    const x = cur(); if (!x || oldName == null || x.name === oldName) return;
    if (items().filter((y) => y.name === x.name).length > 1) x.name = unique(x.name);
    renamed(kind, oldName, x.name); oldName = x.name; if ("model" in x) x.model = "";   // 다른 장비로 바꾼 것일 수 있어 예전 모델 이름은 버린다
    renderList();
    const n = $("pr_name"); if (n) n.value = x.name;
  }
  function renamed(k, old, nw) {
    if (k === "lenses") for (const c of store.cameras) if (c.fixed_lens === old) c.fixed_lens = nw;
    const attr = { cameras: "camera", lenses: "lens", films: "film" }[k];
    if (attr) for (const kit of store.kits) if (kit[attr] === old) kit[attr] = nw;
  }
  function unique(base) { const names = new Set(items().map((y) => y.name)); if (!names.has(base)) return base; let i = 2; while (names.has(`${base} (${i})`)) i++; return `${base} (${i})`; }
  function check() { const x = cur(); const m = x ? missing(kind, x) : []; $("prWarn").textContent = m.length ? T("! 필수 항목을 채워 주세요: {0}", m.join(", ")) : ""; }
  let tagSeq = 0;
  async function tags() {
    const seq = ++tagSeq, x = cur(); if (!x) return;
    const j = await api("presets_tags", { kind, item: x, store }, { quiet: true });
    if (seq !== tagSeq) return;
    const dl = $("prTags"); dl.innerHTML = "";
    if (!(j.tags || []).length) dl.append(el("dd", "muted", T("(기록할 값 없음)")));
    for (const [k, v] of j.tags || []) dl.append(el("dt", "", k), el("dd", "", v));
  }
  function setKind(k) { commitName(); kind = k; sel = 0; pressSeg($("prTabs"), "data-k", k); renderList(); renderForm(); }

  async function open(start = "cameras") {
    D = await api("presets_get");
    store = JSON.parse(JSON.stringify(D.store));
    const tabs = $("prTabs"); tabs.innerHTML = "";
    for (const k of KINDS) { const b = el("button", "", D.titles[k]); b.type = "button"; b.dataset.k = k; b.setAttribute("aria-pressed", "false"); tabs.append(b); }
    $("prMsg").textContent = "";
    setKind(start);
    modal($("presetDlg"));
  }
  async function save() {
    commitName();
    const bad = KINDS.flatMap((k) => (store[k] || []).filter((x) => missing(k, x).length).map((x) => `${D.titles[k]} · ${x.name}`));
    if (bad.length && !(await ask(T("필수 항목이 빠진 프리셋이 있어요:\n{0}\n\n그래도 저장할까요?", bad.slice(0, 8).join("\n")), { title: T("필수 항목") }))) return;
    const j = await api("presets_save", { store });
    if (j.presets) { $("presetDlg").close(); Exif.presetsChanged(j.presets); App.status(T("프리셋을 저장했어요"), "ok"); }
  }

  function init() {
    onSeg($("prTabs"), "data-k", setKind);
    $("prAdd").onclick = () => { commitName(); const x = { name: unique(D.new[kind]) }; if (kind === "films") { x.iso = 100; x.kind = "color_neg"; } items().push(x); sel = items().length - 1; renderList(); renderForm(); const n = $("pr_name"); if (n) { n.focus(); n.select(); } };
    $("prDup").onclick = () => { const x = cur(); if (!x) return; const y = JSON.parse(JSON.stringify(x)); y.name = unique(x.name + T(" 복사본")); if ("model" in y) y.model = ""; items().splice(sel + 1, 0, y); sel++; renderList(); renderForm(); };
    $("prDel").onclick = async () => {
      const x = cur(); if (!x) return;
      if (!(await ask(T("'{0}' 프리셋을 지울까요?", x.name), { title: T("삭제") }))) return;
      items().splice(sel, 1); renamed(kind, x.name, ""); sel = Math.max(0, Math.min(sel, items().length - 1)); renderList(); renderForm();
    };
    const move = (d) => { const j = sel + d, a = items(); if (j < 0 || j >= a.length) return; [a[sel], a[j]] = [a[j], a[sel]]; sel = j; renderList(); };
    $("prUp").onclick = () => move(-1); $("prDown").onclick = () => move(1);
    $("prCancel").onclick = () => $("presetDlg").close();
    $("prSave").onclick = save;
    $("prImport").onclick = async () => { const j = await api("presets_import", { store }); if (j.store) { store = j.store; renderList(); renderForm(); $("prMsg").textContent = j.msg; } };
    $("prExport").onclick = async () => { commitName(); const j = await api("presets_export", { store }); if (j.msg) $("prMsg").textContent = j.msg; };
  }
  return { init, open };
})();
App.inits.push(Presets.init);
