// 4단계 내보내기 — 왼쪽은 결과 미리보기(보정 적용), 오른쪽 패널은 프리셋 · 크기 · 형식 · 저장 위치.
// 마지막에 쓴 설정과 내 프리셋은 앱 설정에 기억한다 (저장 위치는 폴더마다 달라 기억하지 않음).
"use strict";

const Export = (() => {
  let presets = [], mine = [], outFor = null, pos = 0, seq = 0, entered = 0, running = false;
  const prog = progress($("prog3"));

  function settings() {
    return { edge: Number($("xEdge").value) || 0, no_up: $("xNoUp").checked, fmt: $("xFmt").value, quality: Number($("xQ").value),
             meta: $("xMeta").checked, adjust: $("xAdj").checked, suffix: $("xSuffix").value, out: $("xOut").value };
  }
  function fill(s) {
    $("xEdge").value = s.edge; $("xQ").value = s.quality; $("xQv").textContent = s.quality; $("xFmt").value = s.fmt;
    if (s.no_up != null) $("xNoUp").checked = s.no_up;
    if (s.meta != null) $("xMeta").checked = s.meta;
    if (s.adjust != null) $("xAdj").checked = s.adjust;
    if (s.suffix != null) $("xSuffix").value = s.suffix;
  }
  const hasQ = (fmt) => ["JPEG", "WEBP"].includes(fmt);

  // ------------------------------------------------------------ 프리셋 (기본 3개 + 내 프리셋)
  function buildPresets() {
    const box = $("xPresets"); box.innerHTML = "";
    const add = (p, own) => {
      const w = el("span", "xchip");
      const b = el("button", "", p.name); b.type = "button"; b.setAttribute("role", "radio"); b._p = p; b._own = own;
      b.title = own ? [p.edge ? T("긴 변 {0}", p.edge) : T("원본 크기"), p.fmt + (hasQ(p.fmt) ? " " + p.quality : ""), p.suffix].filter(Boolean).join(" · ") : p.desc;
      b.onclick = () => { fill(p); changed(); };
      w.append(b);
      if (own) {
        const x = el("button", "chipx"); x.type = "button"; x.title = T("내 프리셋 지우기"); x.setAttribute("aria-label", T("{0} 지우기", p.name)); x.append(icon("close", "sm"));
        x.onclick = async () => {
          if (!(await ask(T("'{0}' 프리셋을 지울까요?", p.name), { ok: T("지우기") }))) return;
          const j = await api("export_preset_remove", { name: p.name }); if (j.mine) { mine = j.mine; buildPresets(); }
        };
        w.append(x);
      }
      box.append(w);
    };
    presets.forEach((p) => add({ name: p.name, desc: p.desc, edge: p.edge, quality: p.q, fmt: "JPEG" }, false));
    mine.forEach((p) => add(p, true));
    markPreset();
  }
  function markPreset() {
    const s = settings();
    for (const b of $$("#xPresets [role=radio]")) {
      const p = b._p;
      const on = p.edge === s.edge && p.fmt === s.fmt && (!hasQ(s.fmt) || p.quality === s.quality)
        && (!b._own || (p.suffix === s.suffix && p.no_up === s.no_up && p.meta === s.meta && p.adjust === s.adjust));
      b.setAttribute("aria-checked", String(on)); b.parentElement.classList.toggle("on", on);
    }
    $("xQ").disabled = !hasQ(s.fmt);
  }
  async function savePreset() {
    const s = settings();
    const name = await ask(T("프리셋 이름을 넣어 주세요. 크기 · 형식 · 품질 · 이름 뒤 글자 · 켜고 끈 옵션이 저장돼요."),
      { title: T("내 프리셋으로 저장"), input: s.edge ? T("긴 변 {0}", s.edge) : T("원본 크기"), ok: T("저장") });
    if (!name || !name.trim()) return;
    const j = await api("export_preset_save", { ...s, name: name.trim() });
    if (j.mine) { mine = j.mine; buildPresets(); App.status(T("'{0}' 프리셋을 저장했어요", name.trim()), "ok"); }
  }

  // ------------------------------------------------------------ 미리보기 · 요약
  let sumTimer = null, saveTimer = null;
  function summary() { clearTimeout(sumTimer); sumTimer = setTimeout(loadSummary, 120); markPreset(); }
  function changed() {
    summary();
    clearTimeout(saveTimer); saveTimer = setTimeout(remember, 500);
  }
  function remember() { clearTimeout(saveTimer); saveTimer = null; return api("export_remember", settings(), { quiet: true }); }
  async function loadSummary() {
    const my = ++seq, s = settings();
    const j = await api("export_summary", { ...s, pos });
    if (my !== seq) return;
    const n = j.n || 0;
    pos = j.pos || 0;
    $("xPrev").disabled = $("xNext").disabled = n < 2;
    $("xName").textContent = n ? `${pos + 1} / ${n} · ${j.name}` : T("내보낼 사진이 없어요");
    $("xOv").hidden = $("xNote").hidden = $("xPvImg").hidden = j.row == null;
    if (j.row != null) {
      const p = (App.state && App.state.photos && App.state.photos[j.row]) || { v: 0, name: "" };
      const adj = s.adjust && j.cur_edited;
      const src = adj ? imgUrl(`/adjusted/${j.row}`, 0, `${entered}-${p.v}`) : thumbUrl(j.row, 1600, p.v + p.name);
      if ($("xPvImg").dataset.src !== src) { $("xPvImg").src = src; $("xPvImg").dataset.src = src; }
      $("xOvFrom").textContent = j.w ? T("원본 {0}×{1}", j.w, j.h) : "";
      $("xOvTo").textContent = j.tw ? `→ ${j.tw}×${j.th} · ${s.fmt}${hasQ(s.fmt) ? " " + s.quality : ""}` : "";
      $("xNote").textContent = adj ? T("보정을 적용한 모습") : j.cur_edited ? T("보정을 적용하지 않은 모습") : T("보정하지 않은 사진");
    }
    $("xSummary").textContent = n ? [T("{0}장", n), j.edited ? (s.adjust ? T("보정 적용 {0}장", j.edited) : T("보정 {0}장은 적용하지 않음", j.edited)) : "",
      T("원본은 그대로 두고 새로 저장해요")].filter(Boolean).join(" · ") : "";
    $("xGo").textContent = T("{0}장 내보내기", n);
    $("xGo").disabled = !n || running;
  }
  const step = (d) => { pos = Math.max(-1, pos + d); loadSummary(); };

  async function run() {
    const s = settings();
    if (!s.out.trim()) { App.status(T("저장 위치를 정하세요"), "bad"); return; }
    remember();
    const j = await api("export_run", s);
    if (j.error) return;
    running = true; $("xGo").disabled = true; $("xResult").hidden = true;
    prog.show(); $("stop3").hidden = false; $("stop3").disabled = false;
    const r = await pollJob("export", (st) => prog.set(st.n, st.total, st.msg));
    running = false; $("stop3").hidden = true; prog.show(false);
    const res = r.result || {}, bad = !!(r.error || (res.errors && res.errors.length));
    const box = $("xResult"); box.innerHTML = ""; box.hidden = false;
    box.className = "result " + (bad ? "bad" : "ok");
    box.append(el("b", "", res.msg || r.error));
    if (res.errors && res.errors.length) { const ul = el("ul"); res.errors.forEach((e) => ul.append(el("li", "", e))); box.append(el("p", "", T("일부 실패")), ul); }
    box.scrollIntoView({ block: "nearest" });
    if (res.done) $("xOpen").disabled = false;
    App.status(res.msg || r.error, r.error ? "bad" : "ok");
    loadSummary();
  }

  return {
    async init() {
      const j = await api("export_init");
      presets = j.presets || []; mine = j.mine || [];
      opt($("xFmt"), (j.formats || []).map((f) => [f, f]), "JPEG");
      if (j.last) fill(j.last); else if (presets[0]) fill({ edge: presets[0].edge, quality: presets[0].q, fmt: "JPEG" });
      buildPresets();
      for (const id of ["xEdge", "xFmt", "xNoUp", "xAdj", "xMeta", "xSuffix"]) $(id).addEventListener(id === "xEdge" || id === "xSuffix" ? "input" : "change", changed);
      $("xQ").oninput = () => { $("xQv").textContent = $("xQ").value; changed(); };
      $("xPick").onclick = async () => { const p = await pickFolder($("xOut").value); if (p) { $("xOut").value = p; $("xOpen").disabled = false; } };
      $("xSavePreset").onclick = savePreset;
      $("xPrev").onclick = () => step(-1); $("xNext").onclick = () => step(1);
      $("xGo").onclick = run;
      $("xOpen").onclick = () => api("open_path", { path: $("xOut").value });
      $("stop3").onclick = () => { api("job_stop", { name: "export" }); $("stop3").disabled = true; };
      document.addEventListener("keydown", (e) => {
        if (App.step !== 3 || e.target.closest("input, textarea, select, dialog") || document.querySelector("dialog[open]")) return;
        if (e.key === "ArrowRight") step(1);
        if (e.key === "ArrowLeft") step(-1);
      });
    },
    async enter() {
      const st = App.state;
      entered++;
      if (st && outFor !== st.path) { const j = await api("export_init"); $("xOut").value = j.out; outFor = st.path; pos = 0; $("xResult").hidden = true; }
      loadSummary(); markPreset();
      const j = await api("path_exists", { path: $("xOut").value }, { quiet: true });
      $("xOpen").disabled = !j.exists;
    },
    leave() { if (saveTimer) remember(); },
  };
})();
App.pages[3] = Export;
