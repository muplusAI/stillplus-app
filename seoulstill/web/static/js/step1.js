// 1단계 불러오기 · EXIF — 그리드/표, 롤 전체 · 선택 사진 탭, 쓰기 미리보기, EXIF 쓰기, 촬영 메모 안내.
"use strict";

const Exif = (() => {
  let P = { cameras: [], lenses: [], fixed: [], films: [], kits: [], artist: "" };
  const S = { photos: [], sel: [], anchor: null, tab: "roll", view: "grid", size: "", running: false, memo: null };
  const cards = [], rows = [];
  const msg = (t, ok) => { const m = $("msg0"); m.textContent = t || ""; m.style.color = ok ? "var(--ok)" : ""; };
  const prog = progress($("prog0"));

  // ------------------------------------------------------------ 롤 정보
  function fillLenses(keep) {
    const cam = P.cameras.find((c) => c.name === $("cam").value);
    const lens = $("lens");
    keep = keep ?? lens.value;
    if (cam && cam.fixed) {
      opt(lens, [[cam.fixed, cam.fixed + "  " + T("(일체형)")]]); lens.disabled = true; $("allLenses").disabled = true;
      return;
    }
    lens.disabled = false; $("allLenses").disabled = !(cam && cam.mount);
    const all = $("allLenses").checked || !cam || !cam.mount;
    const list = P.lenses.filter((l) => !P.fixed.includes(l.name) && (all || !l.mount || l.mount === cam.mount));
    opt(lens, [["", T("(렌즈 정보 없음)")], ...list.map((l) => [l.name, l.name])], keep);
    if (!keep && list.length) lens.value = list[0].name;
  }
  function filmChanged() { const f = P.films.find((x) => x.name === $("film").value); if (f) $("iso").value = f.iso; updatePush(); }
  function updatePush() {
    const f = P.films.find((x) => x.name === $("film").value);
    const iso = Number($("iso").value);
    let t = "";
    if (f && iso && iso !== f.iso) { const s = Math.log2(iso / f.iso); t = (s > 0 ? "push +" : "pull -") + Math.round(Math.abs(s) * 10) / 10; }
    $("push").textContent = t;
  }
  function fillPresets(keepKit) {
    const keep = { cam: $("cam").value, lens: $("lens").value, film: $("film").value };
    opt($("kit"), [["", P.kits.length ? T("(조합 고르기)") : T("(저장한 조합 없음)")], ...P.kits.map((k) => [k.name, k.name + "  —  " + [k.camera, k.film].filter(Boolean).join(" · ")])], keepKit || "");
    opt($("cam"), P.cameras.map((c) => [c.name, c.name]), keep.cam || null);
    opt($("film"), P.films.map((f) => [f.name, f.name]), keep.film || null);
    fillLenses(keep.lens || null);
    if (!keep.film) filmChanged(); else updatePush();
  }
  function showArtist(a) {
    P.artist = a ?? P.artist;
    $("artist").textContent = P.artist ? T("작가 / 저작권: {0}  · 설정에서 변경", P.artist) : T("작가 / 저작권: 없음  · 설정에서 넣기");
    schedulePreview();
  }
  function applyKit(name) {
    const k = P.kits.find((x) => x.name === name);
    if (!k) return;
    $("cam").value = k.camera; fillLenses(k.lens); $("film").value = k.film; filmChanged();
    if (k.iso) { $("iso").value = k.iso; updatePush(); }
    rollChanged();
    msg(T("조합 적용: {0}", k.name), true);
  }
  function roll() {
    return { camera: $("cam").value, lens: $("lens").value, film: $("film").value, iso: $("iso").value,
             date: $("date").value, title: $("title").value, subject: $("subject").value, rating: $("rollStars")._v ?? null };
  }
  let rollTimer = null;
  function rollChanged() {
    S.photos.forEach((_, i) => updateCard(i));
    updateRollSum(); refreshInspector(); schedulePreview();
    clearTimeout(rollTimer); rollTimer = setTimeout(() => api("roll", { roll: roll() }, { quiet: true }), 200);
  }
  function updateRollSum() {
    const r = roll();
    const cam = P.cameras.find((c) => c.name === r.camera);
    const parts = [cam ? cam.model : "", r.lens, r.film, r.date].filter(Boolean);
    $("rollSum").textContent = T("롤: {0}", parts.join(" · ")) + (r.title ? ` · “${r.title}”` : "");
  }

  // ------------------------------------------------------------ 그리드 · 표
  function setState(st) {
    const same = S.folderPath === st.path && S.load === st.load;
    const keepSel = same ? S.sel.filter((i) => i < st.photos.length) : [];
    S.photos = st.photos; S.size = st.size; S.folderPath = st.path; S.load = st.load;
    S.sel = keepSel; S.anchor = null;
    buildGrid(); buildTable();
    $("work").hidden = !st.folder; $("empty").hidden = !!st.folder;
    $("folderName").textContent = st.folder; $("folderName").title = st.path;
    if (!same) setTab("roll");
    afterSel(); updateScope(); schedulePreview();
    S.memo = st.memo;
    if (!same) showMemoBar();
  }
  function mergeRows(list) {
    for (const r of list) { S.photos[r.i] = r; updateCard(r.i); updateRow(r.i); }
    if (App.state) App.state.photos = S.photos;
    updateScope(); refreshInspector(); schedulePreview();
  }
  function buildGrid() {
    const g = $("grid"); g.innerHTML = ""; cards.length = 0;
    S.photos.forEach((p, i) => {
      const c = el("button", "card"); c.type = "button"; c.setAttribute("role", "option");
      const ph = el("div", "ph"); const img = el("img"); img.loading = "lazy"; img.alt = "";
      img.src = thumbUrl(i, 400, p.v + p.name);
      const badge = el("span", "badge", pad2(i + 1));
      const box = el("span", "pick"); box.append(icon("check"));
      const ex = el("span", "exbadge", T("제외"));
      ph.append(img, badge, box, ex);
      const t1 = el("div", "t1"); const nm = el("span", "nm"); const st = el("span", "st"); t1.append(nm, st);
      const t2 = el("div", "t2");
      const t3 = el("div", "t3 dotst"); const t3d = el("i"); const t3t = el("span"); t3.append(t3d, t3t);
      c.append(ph, t1, t2, t3);
      c.ondblclick = () => ValueDlg.open();
      c.onclick = (e) => pick(i, e);
      c._r = { nm, st, t2, t3, t3t, ex };
      g.append(c); cards.push(c);
      updateCard(i);
    });
  }
  function cardTitle(f) {
    const rt = $("title").value.trim();
    return f.title ? [f.title, ""] : rt ? [rt, "roll"] : [T("제목 없음"), "none"];
  }
  function updateCard(i) {
    const c = cards[i]; if (!c) return;
    const p = S.photos[i], f = p.frame, R = c._r;
    const [t, cls] = cardTitle(f);
    R.nm.textContent = t; R.nm.className = "nm " + cls;
    const n = f.rating != null ? f.rating : $("rollStars")._v;
    R.st.replaceChildren(...Array.from({ length: n || 0 }, () => icon("star", "f sm")));
    const expo = [f.f ? "f/" + f.f : "", f.s].filter(Boolean).join(" · ");
    R.t2.textContent = expo || T("노출 정보 없음"); R.t2.className = "t2" + (expo ? "" : " none");
    R.ex.hidden = !p.ex; c.classList.toggle("ex", p.ex);
    const ST = { "✓": ["ok", K("EXIF 기록")], "✗": ["bad", K("실패")], "…": ["run", K("쓰는 중")] };
    const [stCls, stLab] = p.ex ? ["off", K("제외")] : (ST[p.st] || ["off", K("기록 전")]);
    R.t3.className = "t3 dotst " + stCls;
    R.t3t.textContent = T(stLab);
    c.title = p.err ? `${p.name}\n${p.err}` : p.name;
    c.setAttribute("aria-label", `${pad2(i + 1)} ${p.name}${p.ex ? ", " + T("제외됨") : ""}`);
    c.classList.toggle("sel", S.sel.includes(i)); c.setAttribute("aria-selected", S.sel.includes(i));
  }
  const COLS = [["when", K("촬영 일시")], ["f", K("조리개")], ["s", K("셔터")], ["fl", K("초점거리")], ["place", K("위치")], ["title", K("제목")], ["rating", K("등급")], ["memo", K("메모")]];
  function buildTable() {
    const tb = $("tbody"); tb.innerHTML = ""; rows.length = 0;
    S.photos.forEach((p, i) => {
      const tr = el("tr"); const file = el("td", "file"); file.onclick = (e) => pick(i, e); tr.append(file);
      tr._in = {};
      for (const [k, label] of COLS) {
        const td = el("td"); let inp;
        if (k === "rating") inp = el("select"), opt(inp, [["", T("(롤 등급)")], ["0", "☆ " + T("등급 없음")], ...[1, 2, 3, 4, 5].map((n) => [String(n), "★".repeat(n)])]);
        else inp = el("input");
        inp.setAttribute("aria-label", `${pad2(i + 1)} ${T(label)}`);
        inp.onchange = async () => {
          const val = k === "rating" ? (inp.value === "" ? null : Number(inp.value)) : k === "f" ? inp.value.replace(/^f\//i, "") : inp.value;
          const j = await api("set", { rows: [i], key: k, val });
          if (j.rows) { mergeRows(j.rows); if (!j.error) msg(""); }
        };
        td.append(inp); tr.append(td); tr._in[k] = inp;
      }
      tr._file = file; tb.append(tr); rows.push(tr); updateRow(i);
    });
  }
  function updateRow(i) {
    const tr = rows[i]; if (!tr) return;
    const p = S.photos[i], f = p.frame;
    tr._file.textContent = (p.st ? p.st + " " : "") + p.name + (p.ex ? "  " + T("(제외)") : "");
    tr._file.title = p.err || "";
    for (const [k] of COLS) {
      const inp = tr._in[k]; if (document.activeElement === inp) continue;
      inp.value = k === "rating" ? (f.rating == null ? "" : String(f.rating)) : k === "f" ? (f.f ? "f/" + f.f : "") : f[k];
    }
    tr.classList.toggle("sel", S.sel.includes(i)); tr.classList.toggle("ex", p.ex);
  }

  // ------------------------------------------------------------ 선택
  function pick(i, e) {
    let sel = S.sel.slice();
    if (e.shiftKey && S.anchor != null) {
      const [a, b] = [Math.min(S.anchor, i), Math.max(S.anchor, i)];
      const range = Array.from({ length: b - a + 1 }, (_, k) => a + k);
      sel = e.ctrlKey || e.metaKey ? [...new Set([...sel, ...range])] : range;
    } else if (e.ctrlKey || e.metaKey) {
      sel = sel.includes(i) ? sel.filter((x) => x !== i) : [...sel, i]; S.anchor = i;
    } else { sel = [i]; S.anchor = i; }
    setSel(sel);
  }
  // 전체 선택 = 작업 대상 전부 ([제외]한 사진은 빼고). 모두 제외했으면 전부 고른다 (다시 포함할 수 있게)
  function selectAll() {
    const targets = S.photos.map((p, i) => (p.ex ? -1 : i)).filter((i) => i >= 0);
    setSel(targets.length ? targets : S.photos.map((_, i) => i));
  }
  function setSel(sel) {
    S.sel = [...new Set(sel)].sort((a, b) => a - b);
    if (!S.sel.length) ValueDlg.close();
    afterSel();
  }
  function afterSel() {
    cards.forEach((c, i) => { c.classList.toggle("sel", S.sel.includes(i)); c.setAttribute("aria-selected", S.sel.includes(i)); });
    rows.forEach((r, i) => r.classList.toggle("sel", S.sel.includes(i)));
    const n = S.sel.length;
    $("stSel").textContent = T("{0}장", n);
    const tot = S.photos.length, exn = S.photos.filter((p) => p.ex).length;
    $("photoSub").textContent = T("{0}장", tot) + (n ? " · " + T("{0}장 선택", n) : "") + (exn ? " · " + T("제외 {0}장", exn) : "");
    $("exclBtn").disabled = !n;
    $("exclBtn").querySelector(".lb").textContent = n && S.sel.every((i) => S.photos[i].ex) ? T("다시 포함") : T("제외");
    $("tabPhoto").textContent = n ? T("선택 사진 · {0}장", n) : T("선택 사진");
    $("editBtn").disabled = !n; ValueDlg.refresh();
    refreshInspector(); schedulePreview();
  }
  function updateScope() {
    const n = S.photos.length, ex = S.photos.filter((p) => p.ex).length, t = n - ex;
    const wrote = S.photos.filter((p) => p.st === "✓").length;
    $("stTarget").textContent = T("{0}장", t);
    $("stTargetSub").textContent = ex ? T("제외 {0}장을 뺐어요", ex) : T("제외한 사진 없어요");
    $("stLoaded").textContent = T("{0}장", n);
    $("stLoadedSub").textContent = S.size || "";
    $("stWrote").textContent = T("{0}장", wrote);
    $("stWroteSub").textContent = t && wrote >= t ? T("모두 기록했어요") : T("{0}장 남았어요", Math.max(t - wrote, 0));
    $("tabRoll").textContent = n ? T("롤 전체 · {0}장", t) : T("롤 전체");
    $("writeBtn").textContent = S.running ? T("EXIF 쓰는 중…") : T("{0}장에 EXIF 쓰기", t);
    $("writeBtn").disabled = !t || S.running || !App.P.exiftool;
    $("writeBtn").title = App.P.exiftool ? "" : T("ExifTool을 찾지 못했어요");
  }

  // ------------------------------------------------------------ 오른쪽: 탭 · 선택 사진
  function setTab(t) {
    S.tab = t;
    $("tabRoll").setAttribute("aria-selected", t === "roll"); $("tabPhoto").setAttribute("aria-selected", t === "photo");
    // v6: 롤 값은 늘 오른쪽 패널, 사진별 값은 '값 고치기' 창 (edit.js)
    $("rollBox").hidden = false;
    if (t === "photo") { S.tab = "roll"; ValueDlg.open(); } else ValueDlg.close();
  }
  const FIELDS = [["pTitle", "title"], ["pF", "f"], ["pS", "s"], ["pWhen", "when"], ["pMemo", "memo"]];
  function refreshInspector() {
    const sel = S.sel, fs = sel.map((i) => S.photos[i].frame), n = sel.length;
    $("insHead").textContent = !n ? T("사진을 선택하면 여기서 고쳐요") : n === 1 ? `${pad2(sel[0] + 1)} · ${S.photos[sel[0]].name}${S.photos[sel[0]].ex ? "  " + T("(제외)") : ""}` : T("선택 사진 {0}장", n);
    const rt = $("title").value.trim();
    const ph = { title: rt ? T("롤 제목: {0}", rt) : T("비우면 제목 없음"), f: T("예: 8"), s: T("예: 1/125"), when: T("롤 촬영일: {0}", $("date").value), memo: T("컷 메모") };
    for (const [id, k] of FIELDS) {
      const inp = $(id); inp.disabled = !n || S.running;
      const vals = [...new Set(fs.map((f) => f[k]))];
      if (document.activeElement !== inp) inp.value = vals.length === 1 ? vals[0] : "";
      inp.placeholder = vals.length > 1 ? T("여러 값") : ph[k];
    }
    const rs = [...new Set(fs.map((f) => f.rating))];
    $("pStars").set(rs.length === 1 ? rs[0] : null, rs.length > 1);
    $("revert").disabled = !n || S.running;
    if (n) {
      const i = sel[0]; const img = $("pv"); const src = thumbUrl(i, 720, S.photos[i].v + S.photos[i].name);
      if (img.getAttribute("src") !== src) img.src = src;
      img.hidden = false;
    } else $("pv").hidden = true;
    if ($("infoBox").open) loadInfo();
  }
  async function loadInfo() {
    const dl = $("info"); dl.innerHTML = "";
    if (!S.sel.length) return;
    const j = await api("info", { row: S.sel[0] });
    for (const [k, l] of [["res", K("해상도")], ["size", K("용량")], ["mtime", K("파일 날짜")], ["cam", K("기존 카메라")], ["date", K("기존 촬영일")]]) dl.append(el("dt", "", T(l)), el("dd", "", j[k]));
  }
  async function setField(key, val) {
    if (!S.sel.length) return;
    const j = await api("set", { rows: S.sel, key, val });
    if (j.rows) { if (!j.error) msg(""); mergeRows(j.rows); }
  }

  // ------------------------------------------------------------ 쓰기 미리보기 · 쓰기
  let prevTimer = null;
  function schedulePreview() { clearTimeout(prevTimer); prevTimer = setTimeout(loadPreview, 150); }
  async function loadPreview() {
    if (!S.photos.length) { $("tags").innerHTML = ""; $("prevSum").textContent = T("쓰기 미리보기"); return; }
    const row = S.sel[0] ?? 0;
    $("prevSum").textContent = T("쓰기 미리보기 · {0}번 사진", pad2(row + 1));
    if (!$("prevBox").open) return;
    const j = await api("preview", { roll: roll(), row, memo_desc: $("memoDesc").checked });
    const dl = $("tags"); dl.innerHTML = "";
    for (const [k, v] of j.tags || []) dl.append(el("dt", "", k), el("dd", "", v));
  }
  async function write() {
    const j = await api("write", { roll: roll(), backup: $("backup").checked, memo_desc: $("memoDesc").checked });
    if (j.error) return;
    S.running = true; updateScope(); refreshInspector();
    prog.show(); $("stop0").hidden = false; $("stop0").disabled = false; $("stop0").textContent = T("중지");
    S.photos.forEach((p) => { p.st = ""; p.err = ""; });
    poll(j.total);
  }
  async function poll(total) {
    const j = await api("status", {}, { quiet: true });
    for (const [i, [st, err]] of Object.entries(j.st || {})) { const p = S.photos[i]; if (p && (p.st !== st || p.err !== err)) { p.st = st; p.err = err; updateCard(+i); updateRow(+i); } }
    const n = (j.ok || 0) + (j.fail || 0);
    prog.set(n, total, T("{0} / {1}장 · {2}초", n, total, j.elapsed ?? 0) + (j.fail ? T(" · 실패 {0}장", j.fail) : ""));
    if (j.running) { setTimeout(() => poll(total), 200); return; }
    S.running = false;
    prog.set(1, 1, j.msg + (j.fail ? T(" — ✗ 표시에 마우스를 올리면 이유가 보여요.") : ""));
    $("stop0").hidden = true;
    msg(j.msg, !j.fail); App.status(j.msg, j.fail ? "bad" : "ok");
    const st = await api("state");
    if (st.photos) { S.photos = st.photos; App.state = st; S.photos.forEach((_, i) => { updateCard(i); updateRow(i); }); }
    updateScope(); refreshInspector();
  }

  // ------------------------------------------------------------ 폴더 열기 · 촬영 메모 · 내 조합
  async function openFolder(path) {
    path = path || (await pickFolder(S.folderPath));
    if (!path) return;
    msg(T("불러오는 중…"), true);
    const st = await api("open", { path });
    if (st.photos) { App.setState(st); msg(""); App.status(T("{0} — {1}장 불러옴", st.path, st.photos.length), "ok"); App.go(0); }
  }
  function showMemoBar() {
    const m = S.memo;
    $("memoBar").hidden = !m;
    if (m) $("memoText").textContent = T("{0} · 메모 {1}컷 · 사진 {2}장", m.name, m.n, S.photos.length);
  }
  async function openMemo(path) {
    if (!S.photos.length || !(await App.needPro("memo"))) return;
    const res = await Memo.open(path);
    if (!res) return;
    const j = await api("memo_apply", { mapping: res });
    if (j.rows) { mergeRows(j.rows); $("memoBar").hidden = true; msg(j.msg, true); App.status(j.msg, "ok"); }
  }

  function setView(v) {
    S.view = v;
    pressSeg($("viewGrid").parentElement, "id", v === "grid" ? "viewGrid" : "viewTable");
    $("grid").hidden = v !== "grid"; $("tableBox").hidden = v !== "table"; $("copyDown").hidden = v !== "table";
  }

  function init(j) {
    P = { ...P, ...j };
    const d = new Date(); $("date").value = `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
    makeStars($("rollStars"), (v) => { $("rollStars").set(v); rollChanged(); });
    makeStars($("pStars"), (v) => { if (S.sel.length) setField("rating", v); });
    fillPresets(); showArtist(j.artist); updateRollSum(); updateScope();
    api("roll", { roll: roll() }, { quiet: true });

    App.openFolder = openFolder;   // 홈(최근 폴더) · Ctrl+O 에서도 씀
    $$("[data-act=open]").forEach((b) => (b.onclick = () => openFolder()));
    $$("[data-act=neg]").forEach((b) => (b.onclick = () => Negative.open()));
    $("viewGrid").onclick = () => setView("grid"); $("viewTable").onclick = () => setView("table");
    $("selAll").onclick = selectAll;
    $("selNone").onclick = () => setSel([]);
    $("exclBtn").onclick = async () => { const r = await api("exclude", { rows: S.sel }); if (r.rows) { mergeRows(r.rows); afterSel(); msg(r.on ? T("{0}장을 이번 작업에서 뺐어요", r.rows.length) : T("{0}장을 다시 넣었어요", r.rows.length), true); } };
    $("copyDown").onclick = async () => { const r = await api("copy_down"); if (r.rows) { mergeRows(r.rows); msg(T("첫 행 값을 아래로 복사했어요"), true); } };
    $("tabRoll").onclick = () => setTab("roll"); $("tabPhoto").onclick = () => setTab("photo"); $("toRoll").onclick = () => setTab("roll");
    $("kit").onchange = () => applyKit($("kit").value);
    $("cam").onchange = () => { fillLenses(); rollChanged(); };
    $("allLenses").onchange = () => fillLenses();
    $("lens").onchange = rollChanged;
    $("film").onchange = () => { filmChanged(); rollChanged(); };
    $("iso").oninput = () => { updatePush(); rollChanged(); };
    for (const id of ["date", "title", "subject"]) $(id).oninput = rollChanged;
    for (const [id, k] of FIELDS) $(id).onchange = () => setField(k, k === "f" ? $(id).value.replace(/^f\//i, "") : $(id).value);
    $("revert").onclick = async () => { const r = await api("revert", { rows: S.sel }); if (r.rows) { mergeRows(r.rows); msg(T("{0}장을 롤 값으로 되돌렸어요", r.rows.length), true); } };
    $("infoBox").ontoggle = () => $("infoBox").open && loadInfo();
    $("prevBox").ontoggle = loadPreview;
    $("memoDesc").onchange = schedulePreview;
    $("writeBtn").onclick = write;
    $("stop0").onclick = () => { api("stop"); $("stop0").disabled = true; $("stop0").textContent = T("멈추는 중…"); };
    $("artistBtn").onclick = () => Dialogs.settings("general");
    $("presetBtn").onclick = () => Presets.open();
    $("memoGo").onclick = () => openMemo(S.memo && S.memo.path);
    $("memoOther").onclick = () => openMemo(null);
    $("memoBtn").onclick = () => openMemo(null);
    $("memoX").onclick = () => ($("memoBar").hidden = true);
    $("saveKit").onclick = () => { const r = roll(); $("kitName").value = [r.camera, r.film].filter(Boolean).join(" + "); $("kitDlg").returnValue = ""; modal($("kitDlg")); };
    $("kitDlg").onclose = async () => {
      if ($("kitDlg").returnValue !== "ok") return;
      const name = $("kitName").value.trim();
      const r = await api("save_kit", { name, roll: roll() });
      if (r.ok) { presetsChanged(r.presets, name); msg(T("'{0}' 조합을 저장했어요", name), true); }
    };
    document.addEventListener("keydown", (e) => {
      if (App.step !== 0 || e.target.closest("input, textarea, select, dialog")) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && S.photos.length) { e.preventDefault(); selectAll(); }
      if (e.key === "Escape" && S.sel.length) setSel([]);
    });
  }
  function presetsChanged(p, kit) { P = { ...P, ...p }; fillPresets(kit); rollChanged(); }

  return {
    init, setState, presetsChanged, showArtist, roll, openFolder, mergeRows,
    stateChanged: setState,
    enter() { updateScope(); },
    get photos() { return S.photos; },
    get sel() { return S.sel; },
    pick(i, add) { setSel(add ? (S.sel.includes(i) ? S.sel.filter((x) => x !== i) : [...S.sel, i]) : [i]); },
  };
})();
App.pages[0] = Exif;
