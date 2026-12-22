// 4단계 내보내기 — 프리셋 · 크기 · 형식 · 품질 · EXIF 유지 · 보정 적용 · 저장 위치.
"use strict";

const Export = (() => {
  let presets = [], outFor = null;
  const prog = progress($("prog3"));

  function settings() {
    return { edge: Number($("xEdge").value) || 0, no_up: $("xNoUp").checked, fmt: $("xFmt").value, quality: Number($("xQ").value),
             meta: $("xMeta").checked, adjust: $("xAdj").checked, suffix: $("xSuffix").value, out: $("xOut").value };
  }
  function markPreset() {
    const s = settings();
    for (const b of $("xPresets").children) {
      const p = presets.find((x) => x.key === b.dataset.key);
      b.setAttribute("aria-checked", String(!!p && p.edge === s.edge && p.q === s.quality && s.fmt === "JPEG"));
    }
    $("xQ").disabled = !["JPEG", "WEBP"].includes(s.fmt);
  }
  let sumTimer = null;
  function summary() { clearTimeout(sumTimer); sumTimer = setTimeout(loadSummary, 120); markPreset(); }
  async function loadSummary() {
    const j = await api("export_summary", settings());
    let t = j.text || "";
    if (j.n && j.edited) t += "\n" + ($("xAdj").checked ? T("보정 적용 {0}장", j.edited) : T("보정 {0}장은 적용하지 않음", j.edited));
    $("xSummary").textContent = t;
    const fmt = $("xFmt").value, hasQ = ["JPEG", "WEBP"].includes(fmt), adj = $("xAdj").checked;
    $("xStN").textContent = T("{0}장", j.n || 0);
    $("xStNSub").textContent = j.n ? T("제외한 사진은 빠져요") : "";
    $("xStSize").textContent = j.tw ? `${j.tw}×${j.th}` : "—";
    // v6: 첫 사진 미리보기 + 원본 → 결과 크기
    $("xPv").hidden = j.row == null;
    if (j.row != null) {
      const p = (App.state && App.state.photos && App.state.photos[j.row]) || { v: 0, name: "" };
      const src = thumbUrl(j.row, 1200, p.v + p.name); if ($("xPvImg").dataset.src !== src) { $("xPvImg").src = src; $("xPvImg").dataset.src = src; }
      $("xOvFrom").textContent = j.w ? T("원본 {0}×{1}", j.w, j.h) : "";
      $("xOvTo").textContent = j.tw ? `→ ${j.tw}×${j.th} · ${fmt}${hasQ ? " " + $("xQ").value : ""}` : "";
    }
    $("xStSizeSub").textContent = j.w ? T("원본 {0}×{1}", j.w, j.h) : "";
    $("xStFmt").textContent = fmt || "—";
    $("xStFmtSub").textContent = hasQ ? T("품질 {0}", $("xQ").value) : T("품질 설정 없음");
    $("xStAdj").textContent = T("{0}장", adj ? (j.edited || 0) : 0);
    $("xStAdjSub").textContent = adj ? T("3단계에서 저장한 값") : T("적용하지 않음");
    $("xPresetSub").textContent = T("긴 변 {0} · {1}", Number($("xEdge").value) || T("원본"), fmt);
    $("xGo").textContent = T("{0}장 내보내기", j.n || 0);
    $("xGo").disabled = !j.n || running;
  }
  let running = false;
  async function run() {
    const s = settings();
    if (!s.out.trim()) { App.status(T("저장 위치를 정하세요"), "bad"); return; }
    const j = await api("export_run", s);
    if (j.error) return;
    running = true; $("xGo").disabled = true; $("xResult").hidden = true;
    prog.show(); $("stop3").hidden = false; $("stop3").disabled = false;
    const r = await pollJob("export", (st) => prog.set(st.n, st.total, st.msg));
    running = false; $("stop3").hidden = true;
    const res = r.result || {};
    prog.set(1, 1, res.msg || r.error || "");
    const box = $("xResult"); box.innerHTML = ""; box.hidden = false;
    box.className = "result " + (r.error || (res.errors && res.errors.length) ? "bad" : "ok");
    box.append(el("b", "", res.msg || r.error));
    if (res.errors && res.errors.length) { const ul = el("ul"); res.errors.forEach((e) => ul.append(el("li", "", e))); box.append(el("p", "", T("일부 실패")), ul); }
    if (res.done) $("xOpen").disabled = false;
    App.status(res.msg || r.error, r.error ? "bad" : "ok");
    loadSummary();
  }

  return {
    async init() {
      const j = await api("export_init");
      presets = j.presets || [];
      opt($("xFmt"), (j.formats || []).map((f) => [f, f]), "JPEG");
      const box = $("xPresets"); box.innerHTML = "";
      for (const p of presets) {
        const b = el("button", "preset"); b.type = "button"; b.dataset.key = p.key; b.setAttribute("role", "radio");
        b.append(el("b", "", p.name), el("span", "muted small", p.desc));
        b.onclick = () => { $("xEdge").value = p.edge; $("xQ").value = p.q; $("xQv").textContent = p.q; $("xFmt").value = "JPEG"; summary(); };
        box.append(b);
      }
      if (presets[0]) { $("xEdge").value = presets[0].edge; $("xQ").value = presets[0].q; $("xQv").textContent = presets[0].q; }
      for (const id of ["xEdge", "xFmt", "xNoUp", "xAdj", "xMeta", "xSuffix"]) $(id).addEventListener(id === "xEdge" || id === "xSuffix" ? "input" : "change", summary);
      $("xQ").oninput = () => { $("xQv").textContent = $("xQ").value; markPreset(); };
      $("xPick").onclick = async () => { const p = await pickFolder($("xOut").value); if (p) { $("xOut").value = p; $("xOpen").disabled = false; } };
      $("xGo").onclick = run;
      $("xOpen").onclick = () => api("open_path", { path: $("xOut").value });
      $("stop3").onclick = () => { api("job_stop", { name: "export" }); $("stop3").disabled = true; };
      markPreset();
    },
    async enter() {
      const st = App.state;
      if (st && outFor !== st.path) { const j = await api("export_init"); $("xOut").value = j.out; outFor = st.path; }
      loadSummary(); markPreset();
      const j = await api("path_exists", { path: $("xOut").value }, { quiet: true });
      $("xOpen").disabled = !j.exists;
    },
  };
})();
App.pages[3] = Export;
