// 1단계 불러오기 · EXIF — 그리드/표, 정보 입력(안 골랐을 때) · 사진 정보(골랐을 때), EXIF 쓰기, 촬영 메모 안내.
"use strict";

const Exif = (() => {
  let P = { cameras: [], lenses: [], films: [], recent: {} };
  const S = { photos: [], sel: [], anchor: null, now: {}, view: "grid", size: "", running: false, memo: null };
  const cards = [], rows = [];
  const msg = (t, ok) => { const m = $("msg0"); m.textContent = t || ""; m.style.color = ok ? "var(--ok)" : ""; };
  const prog = progress($("prog0"));

  // ------------------------------------------------------------ 롤 정보
  // 고르기 목록: 빈칸 · 최근에 쓴 것(저절로 쌓임) · 전체 · 맨 아래 [추가 · 편집…]
  const EDIT = "__edit";
  // now = 파일에 이미 있는 값 → 빈칸을 '그대로 · 값' 으로 보인다. rest = 그 밖의 것 (마운트가 다른 렌즈)
  function gearList(sel, blank, now, recent, names, editLabel, keep, main, rest = []) {
    sel.innerHTML = "";
    const add = (box, v, t) => { const o = el("option", "", t); o.value = v; box.append(o); };
    const group = (label, list) => { if (!list.length) return; const g = el("optgroup"); g.label = label; list.forEach((n) => add(g, n, n)); sel.append(g); };
    add(sel, "", now ? T("그대로 · {0}", now) : blank);
    const rec = (recent || []).filter((n) => names.includes(n)).slice(0, 5), others = names.filter((n) => !rec.includes(n));
    if (rest.length || (rec.length && names.length > 4)) {
      group(T("최근에 쓴 것"), rec); group(main || T("전체"), others); group(T("다른 렌즈"), rest);
    } else [...rec, ...others].forEach((n) => add(sel, n, n));
    add(sel, EDIT, editLabel);
    sel.value = names.includes(keep) || rest.includes(keep) ? keep : ""; sel._prev = sel.value;
  }
  // [추가 · 편집…]을 골랐으면 고르던 값으로 돌려 놓고 목록 창을 연다
  function editPicked(sel, kind) {
    if (sel.value !== EDIT) { sel._prev = sel.value; return false; }
    sel.value = sel._prev || ""; Presets.open(kind); return true;
  }
  function fillLenses(keep) {
    const cam = P.cameras.find((c) => c.name === $("cam").value);
    const lens = $("lens");
    keep = keep ?? (lens.value === EDIT ? "" : lens.value);
    // 카메라와 마운트가 맞는 렌즈가 먼저, 나머지는 목록 아래쪽에
    const fit = (l) => !cam || !cam.mount || !l.mount || l.mount === cam.mount;
    gearList(lens, T("(렌즈 고르기)"), S.now.lens, P.recent.lens, P.lenses.filter(fit).map((l) => l.name), T("+ 렌즈 추가 · 편집…"), keep,
      cam && cam.mount ? T("{0} 마운트", cam.mount) : "", P.lenses.filter((l) => !fit(l)).map((l) => l.name));
  }
  function filmChanged() { const f = P.films.find((x) => x.name === $("film").value); $("iso").value = (f && f.iso) || ""; updatePush(); }
  function updatePush() {
    const f = P.films.find((x) => x.name === $("film").value);
    const iso = Number($("iso").value);
    let t = "";
    if (f && f.iso && iso && iso !== f.iso) { const s = Math.log2(iso / f.iso); t = (s > 0 ? "push +" : "pull -") + Math.round(Math.abs(s) * 10) / 10; }
    $("push").textContent = t;
  }
  function fillPresets() {
    const keep = { cam: $("cam").value, lens: $("lens").value, film: $("film").value };
    gearList($("cam"), T("(카메라 고르기)"), S.now.camera, P.recent.camera, P.cameras.map((c) => c.name), T("+ 카메라 추가 · 편집…"), keep.cam);
    gearList($("film"), T("(필름 고르기)"), S.now.film, P.recent.film, P.films.map((f) => f.name), T("+ 필름 추가 · 편집…"), keep.film);
    fillLenses(keep.lens || "");
    if (!keep.film) filmChanged(); else updatePush();
  }
  // 파일에 있는 값이 바뀌었을 때(쓰기 · 되돌리기) — 고른 값은 그대로 두고 '그대로 · …' 만 새로
  function refill() {
    const iso = $("iso").value;
    fillPresets(); $("iso").value = iso; updatePush(); showNow();
  }
  function showNow() {
    const n = S.now;
    $("iso").placeholder = n.iso ? T("그대로 · {0}", n.iso) : "";
    $("title").placeholder = n.title ? T("그대로 · {0}", n.title) : T("비워도 돼요");
    $("dateNow").hidden = !n.date || !!$("date").value; $("dateNow").textContent = n.date ? T("그대로 · {0}", n.date) : "";
  }
  function roll() {
    return { camera: $("cam").value, lens: $("lens").value, film: $("film").value, iso: $("iso").value,
             date: $("date").value, title: $("title").value, subject: $("subject").value, rating: $("rollStars")._v ?? null };
  }
  // 폴더를 열면 서버가 준 롤 값(저장한 값, 없으면 사진 EXIF 에서 읽은 값)으로 채운다. 모르는 값은 빈칸
  function fillRoll(r) {
    if (!r) return;
    $("cam").value = r.camera || ""; if ($("cam").selectedIndex < 0) $("cam").value = ""; $("cam")._prev = $("cam").value;
    fillLenses(r.lens || "");
    $("film").value = r.film || ""; if ($("film").selectedIndex < 0) $("film").value = ""; $("film")._prev = $("film").value;
    $("iso").value = r.iso || "";
    for (const k of ["date", "title", "subject"]) $(k).value = r[k] || "";
    $("rollStars").set(r.rating ?? null);
    updatePush();
  }
  let rollTimer = null, rollSeq = 0;
  function sendRoll() {
    clearTimeout(rollTimer); rollTimer = null;
    const my = ++rollSeq;
    return api("roll", { roll: roll(), save: true }, { quiet: true }).then((j) => {
      refreshInfo(); if ($("editDlg").open) PhotoInfo.render($("editSide"), S.sel);
      if (my !== rollSeq || S.running || !j.st || j.st.length !== S.photos.length) return;
      j.st.forEach((st, i) => { if (S.photos[i].st !== st) { S.photos[i].st = st; updateCard(i); updateRow(i); } });
      updateScope();
    });
  }
  // 다른 단계로 가거나 폴더를 바꾸기 전에, 미뤄 둔 롤 값을 먼저 보낸다
  const flushRoll = () => (rollTimer ? sendRoll() : null);
  function rollChanged() {
    S.photos.forEach((_, i) => updateCard(i));
    showNow(); refreshInspector();
    clearTimeout(rollTimer); rollTimer = setTimeout(sendRoll, 200);
  }

  // ------------------------------------------------------------ 그리드 · 표
  function setState(st) {
    const same = S.folderPath === st.path && S.load === st.load;
    const keepSel = same ? S.sel.filter((i) => i < st.photos.length) : [];
    S.now = st.now || {}; refill();
    if (!same) { fillRoll(st.roll); showNow(); }
    S.photos = st.photos; S.size = st.size; S.folderPath = st.path; S.load = st.load;
    S.sel = keepSel; S.anchor = null;
    buildGrid(); buildTable();
    $("work").hidden = !st.folder; $("empty").hidden = !!st.folder;
    $("folderName").textContent = st.folder; $("folderName").title = st.path;
    if (!same) ValueDlg.close();
    afterSel(); updateScope();
    S.memo = st.memo;
    if (!same) showMemoBar();
  }
  function mergeRows(list) {
    for (const r of list) { S.photos[r.i] = r; updateCard(r.i); updateRow(r.i); }
    if (App.state) App.state.photos = S.photos;
    updateScope(); refreshInspector();
  }
  function buildGrid() {
    const g = $("grid"); g.innerHTML = ""; cards.length = 0;
    S.photos.forEach((p, i) => {
      const c = el("button", "card"); c.type = "button"; c.setAttribute("role", "option");
      const ph = el("div", "ph"); const img = el("img"); img.loading = "lazy"; img.alt = "";
      img.src = thumbUrl(i, 400, p.v + p.name);
      const badge = el("span", "badge", pad2(i + 1));
      const box = el("span", "pick"); box.append(icon("check")); box.title = T("여러 장 고르기");
      box.onclick = (e) => { e.stopPropagation(); if (e.shiftKey) pick(i, e); else flip(i); }; box.ondblclick = (e) => e.stopPropagation();
      const ex = el("span", "exbadge", T("제외"));
      ph.append(img, badge, box, ex);
      const t1 = el("div", "t1"); const nm = el("span", "nm"); const st = el("span", "st"); t1.append(nm, st);
      const t2 = el("div", "t2");
      const t3 = el("div", "t3 dotst"); const t3d = el("i"); const t3t = el("span"); t3.append(t3d, t3t);
      c.append(ph, t1, t2, t3);
      const zb = el("span", "zoomb"); zb.title = T("크게 보기"); zb.append(icon("zoom")); zb.onclick = (e) => { e.stopPropagation(); Viewer.open(i); };
      ph.append(zb);
      c.ondblclick = () => Viewer.open(i, S.before);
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
    const ST = { "✓": ["ok", K("EXIF 기록")], "✗": ["bad", K("실패")], "…": ["run", K("쓰는 중")], "~": ["run", K("값 바뀜 · 다시 쓰기")] };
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
      const tr = el("tr"); const file = el("td", "file"); file.onclick = (e) => pick(i, e); file.ondblclick = () => Viewer.open(i, S.before); tr.append(file);
      tr._in = {};
      for (const [k, label] of COLS) {
        const td = el("td"); let inp;
        if (k === "rating") inp = el("select"), opt(inp, [["", T("(공통 등급)")], ["0", "☆ " + T("등급 없음")], ...[1, 2, 3, 4, 5].map((n) => [String(n), "★".repeat(n)])]);
        else inp = el("input");
        inp.setAttribute("aria-label", `${pad2(i + 1)} ${T(label)}`);
        inp.onchange = async () => {
          const val = k === "rating" ? (inp.value === "" ? null : Number(inp.value)) : k === "f" ? inp.value.replace(/^f\//i, "") : inp.value;
          const j = await api("set", { rows: [i], key: k, val });
          if (j.rows) { mergeRows(j.rows); if (!j.error) msg(""); }
        };
        inp.dataset.r = i; inp.dataset.k = k;
        td.append(inp); tr.append(td); tr._in[k] = inp;
      }
      tr._file = file; tb.append(tr); rows.push(tr); updateRow(i);
    });
  }
  function updateRow(i) {
    const tr = rows[i]; if (!tr) return;
    const p = S.photos[i], f = p.frame;
    tr._file.textContent = (p.st && p.st !== "~" ? p.st + " " : "") + p.name + (p.ex ? "  " + T("(제외)") : "");
    tr._file.title = p.err || "";
    for (const [k] of COLS) {
      const inp = tr._in[k]; if (document.activeElement === inp) continue;
      inp.value = k === "rating" ? (f.rating == null ? "" : String(f.rating)) : k === "f" ? (f.f ? "f/" + f.f : "") : f[k];
      if (k === "when") inp.placeholder = $("date").value || p.xdate || "";
    }
    tr.classList.toggle("sel", S.sel.includes(i)); tr.classList.toggle("ex", p.ex);
  }

  // 표: Enter · ↓ 아래 칸, Shift+Enter · ↑ 위 칸. 엑셀 등에서 복사한 여러 칸은 고른 칸부터 붙여넣는다
  function cellKey(e) {
    const c = e.target.closest("[data-k]"); if (!c || e.isComposing) return;
    const sel = c.tagName === "SELECT";
    const d = e.key === "Enter" ? (e.shiftKey ? -1 : 1) : !sel && e.key === "ArrowDown" ? 1 : !sel && e.key === "ArrowUp" ? -1 : 0;
    if (!d) return;
    e.preventDefault();
    const next = rows[Number(c.dataset.r) + d];
    if (!next) { c.blur(); c.focus(); return; }        // 끝 줄: 넣은 값만 저장
    const inp = next._in[c.dataset.k]; inp.focus(); if (inp.select) inp.select();
    inp.scrollIntoView({ block: "nearest" });
  }
  async function cellPaste(e) {
    const c = e.target.closest("[data-k]"); if (!c) return;
    const text = (e.clipboardData || window.clipboardData).getData("text").replace(/\r/g, "").replace(/\n$/, "");
    if (!/[\t\n]/.test(text)) return;                  // 한 칸짜리는 보통 붙여넣기
    e.preventDefault();
    const r0 = Number(c.dataset.r), k0 = COLS.findIndex(([k]) => k === c.dataset.k), cells = [];
    text.split("\n").forEach((line, a) => line.split("\t").forEach((v, b) => {
      const col = COLS[k0 + b]; if (!col || r0 + a >= S.photos.length) return;
      cells.push([r0 + a, col[0], v]);
    }));
    c.blur();
    const j = await api("set_cells", { cells });
    if (!j.rows) return;
    mergeRows(j.rows);
    msg(T("{0}장에 붙여넣었어요", j.rows.length) + (j.bad ? " · " + T("형식이 맞지 않는 {0}칸은 건너뛰었어요", j.bad) : ""), !j.bad);
  }

  // ------------------------------------------------------------ 선택
  // 그냥 클릭 = 그 사진만 (고른 한 장을 다시 누르면 해제), 동그라미 · Ctrl = 더하기/빼기, Shift = 범위, 빈 곳 = 전체 해제
  function flip(i) { S.anchor = i; setSel(S.sel.includes(i) ? S.sel.filter((x) => x !== i) : [...S.sel, i]); }
  function pick(i, e) {
    const plain = !e.shiftKey && !e.ctrlKey && !e.metaKey;
    if (plain && e.detail > 1) return;                 // 두 번 클릭(크게 보기)의 두 번째 클릭
    S.before = S.sel.slice();
    if (plain && S.sel.length === 1 && S.sel[0] === i) {
      S.anchor = i; clearTimeout(S.off);
      S.off = setTimeout(() => setSel([]), e.detail ? 220 : 0);   // 두 번 클릭일 수 있으니 잠깐 기다렸다 푼다 (패널 깜빡임 방지)
      return;
    }
    let sel = S.sel.slice();
    if (e.shiftKey && S.anchor != null) {
      const [a, b] = [Math.min(S.anchor, i), Math.max(S.anchor, i)];
      const range = Array.from({ length: b - a + 1 }, (_, k) => a + k);
      sel = e.ctrlKey || e.metaKey ? [...new Set([...sel, ...range])] : range;
    } else if (e.ctrlKey || e.metaKey) {
      return flip(i);
    } else { sel = [i]; S.anchor = i; }
    setSel(sel);
  }
  // 전체 선택 = 작업 대상 전부 ([제외]한 사진은 빼고). 모두 제외했으면 전부 고른다 (다시 포함할 수 있게)
  function selectAll() {
    const targets = S.photos.map((p, i) => (p.ex ? -1 : i)).filter((i) => i >= 0);
    setSel(targets.length ? targets : S.photos.map((_, i) => i));
  }
  function setSel(sel) {
    clearTimeout(S.off);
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
    $("photoSub").textContent = n ? T("{0}장 선택", n) : T("{0}장", tot) + (exn ? " · " + T("제외 {0}장", exn) : "");
    // 안 골랐을 때는 '전체 선택'만, 고르면 그 사진으로 할 수 있는 일만
    $("selAll").hidden = !!n;
    for (const id of ["selNone", "viewBtn", "editBtn", "exclBtn"]) $(id).hidden = !n;
    $("exclBtn").disabled = !n;
    $("exclBtn").querySelector(".lb").textContent = n && S.sel.every((i) => S.photos[i].ex) ? T("다시 포함") : T("제외");
    $("exclBtn").querySelector("use").setAttribute("href", n && S.sel.every((i) => S.photos[i].ex) ? "#i-eye" : "#i-eye-off");
    $("editBtn").disabled = !n; ValueDlg.refresh();
    refreshInspector();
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
    $("writeBtn").textContent = S.running ? T("EXIF 쓰는 중…") : T("{0}장에 EXIF 쓰기", t);
    $("writeBtn").disabled = !t || S.running || !App.P.exiftool;
    $("writeBtn").title = App.P.exiftool ? "" : T("ExifTool을 찾지 못했어요");
  }

  // ------------------------------------------------------------ 오른쪽 패널
  // 사진을 안 고르면 모두에 넣을 '정보 입력', 고르면 그 사진의 '사진 정보'. 사진별 값은 '값 고치기' 창 (edit.js)
  function panel() {
    const n = S.sel.length, t = S.photos.filter((p) => !p.ex).length;
    $("rollBody").hidden = !!n; $("infoBody").hidden = $("inBack").hidden = !n;
    $("inTitle").textContent = n ? T("사진 정보") : T("정보 입력");
    $("inSub").textContent = n === 1 ? S.photos[S.sel[0]].name : n ? T("고른 사진 {0}장", n) : T("사진 {0}장에 함께 들어가요", t);
    // 사진 정보에서는 아직 안 쓴 값이 있을 때만 쓰기 버튼을 보인다
    $("writeBtn").hidden = !!n && !S.running && !S.pending && !S.photos.some((p) => p.st === "~" && !p.ex);
    $("infoEdit").hidden = !n;
    $("infoEdit").textContent = n === 1 ? T("이 사진 값 고치기") : T("{0}장 값 고치기", n);
  }
  let infoTimer = null;
  function refreshInfo() {
    clearTimeout(infoTimer);
    if (!S.sel.length) return;
    infoTimer = setTimeout(async () => {
      const pend = await PhotoInfo.render($("infoPane"), S.sel);
      if (pend != null) { S.pending = pend; panel(); }
    }, 60);
  }
  const FIELDS = [["pTitle", "title"], ["pF", "f"], ["pS", "s"], ["pWhen", "when"], ["pMemo", "memo"]];
  function refreshInspector() {
    panel(); refreshInfo();
    const sel = S.sel, fs = sel.map((i) => S.photos[i].frame), n = sel.length;
    $("insHead").textContent = !n ? T("사진을 선택하면 여기서 고쳐요") : n === 1 ? `${pad2(sel[0] + 1)} · ${S.photos[sel[0]].name}${S.photos[sel[0]].ex ? "  " + T("(제외)") : ""}` : T("사진 {0}장을 함께 고쳐요", n);
    $("insSub").textContent = n > 1 ? T("입력한 값이 {0}장 모두에 들어가요. 비워 둔 칸은 바뀌지 않아요.", n) : ""; $("insSub").hidden = n < 2;
    const rt = $("title").value.trim();
    const ph = { title: rt ? T("공통 제목: {0}", rt) : T("비우면 제목 없음"), f: T("예: 8"), s: T("예: 1/125"), when: $("date").value ? T("공통 촬영일: {0}", $("date").value) : n === 1 && S.photos[sel[0]].xdate ? T("파일의 촬영일: {0}", S.photos[sel[0]].xdate) : T("예: 2026-04-05 14:30"), memo: T("컷 메모") };
    for (const [id, k] of FIELDS) {
      const inp = $(id); inp.disabled = !n || S.running;
      const vals = [...new Set(fs.map((f) => f[k]))];
      if (document.activeElement !== inp) inp.value = vals.length === 1 ? vals[0] : "";
      inp.placeholder = vals.length > 1 ? T("여러 값") : ph[k];
    }
    const rs = [...new Set(fs.map((f) => f.rating))];
    $("pStars").set(rs.length === 1 ? rs[0] : null, rs.length > 1);
    $("revert").disabled = !n || S.running;
    // 한 장이면 크게, 여러 장이면 고른 사진을 모두 늘어놓는다 (많으면 +N)
    const img = $("pv"), many = $("pvMulti"), MAX = 12;
    img.hidden = n !== 1; many.hidden = n < 2; many.textContent = "";
    if (n === 1) {
      const src = thumbUrl(sel[0], 720, S.photos[sel[0]].v + S.photos[sel[0]].name);
      if (img.getAttribute("src") !== src) img.src = src;
    } else if (n > 1) {
      const show = n > MAX ? sel.slice(0, MAX - 1) : sel;
      many.classList.toggle("few", n <= 4);
      for (const i of show) {
        const b = el("span", "pvm"), im = el("img"); im.src = thumbUrl(i, 400, S.photos[i].v + S.photos[i].name); im.alt = S.photos[i].name;
        b.append(im, el("i", "", pad2(i + 1))); many.append(b);
      }
      if (n > show.length) many.append(el("span", "pvm more", "+" + (n - show.length)));
    }
    if ($("editDlg").open) PhotoInfo.render($("editSide"), sel);
  }
  async function setField(key, val) {
    if (!S.sel.length) return;
    const j = await api("set", { rows: S.sel, key, val });
    if (j.rows) { if (!j.error) msg(""); mergeRows(j.rows); }
  }

  // ------------------------------------------------------------ EXIF 쓰기
  // 쓰기 전 확인 — 무엇을 쓰는지, 파일에 이미 있는 값이 무엇으로 바뀌는지. 덮어쓰는 값이 있거나 빠진 값이 있으면 늘 묻는다
  async function confirmWrite() {
    const j = await api("write_plan", { roll: roll() });
    if (j.error || !j.n) return false;
    const now = S.now, none = T("(비움 — 쓰지 않아요)");
    const keep = (v, old) => v || (old ? T("그대로 · {0}", old) : none);   // 비웠어도 파일에 있는 값은 남는다
    if (j.iso) j.film = [j.film, "ISO " + j.iso].filter(Boolean).join(" · ");
    const miss = [!j.camera && !now.camera && T("카메라"), !$("film").value && !now.film && T("필름"), j.nodate && T("촬영일")].filter(Boolean);
    const over = Math.max(0, ...j.changes.map((c) => c.n));
    return confirmSave({
      title: T("사진 {0}장에 EXIF를 쓸까요?", j.n), icon: "type",
      sub: T("사진 파일 안의 정보만 바뀌고, 화질은 그대로예요"),
      stats: [[T("쓸 사진"), T("{0}장", j.n), "accent"], [T("이미 있던 값이 바뀌는 사진"), T("{0}장", over), over ? "warn" : "ok"]],
      leftTitle: T("쓸 값"),
      rows: [[T("카메라"), keep(j.camera, now.camera)], [T("렌즈"), keep(j.lens, now.lens)], [T("필름"), keep(j.film, now.film)], [T("촬영일"), j.date || (j.nodate ? none : T("사진별 날짜 그대로"))]],
      rightTitle: T("바뀌는 값 (지금 → 새 값)"),
      tree: j.changes.length ? j.changes.map((c) => `${c.label} · ${T("{0}장", c.n)}\n  ${c.old} → ${c.new}`).join("\n") : T("이미 있던 값은 바뀌지 않아요"),
      warn: (miss.length ? T("비어 있는 값: {0}. 비운 값은 쓰지 않아요.", miss.join(" · ")) + " " : "") + T("작업 기록에서 되돌릴 수 있어요."),
      ok: T("{0}장에 EXIF 쓰기", j.n), skipKey: over || miss.length ? null : "exif",
    });
  }
  async function write() {
    if (S.running || !(await confirmWrite())) return;
    const j = await api("write", { roll: roll() });
    if (j.error) return;
    if (j.recent) { P.recent = j.recent; refill(); }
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
    msg(""); App.status(j.msg, j.fail ? "bad" : "ok");
    const st = await api("state");
    if (st.photos) { S.photos = st.photos; App.state = st; S.now = st.now || {}; refill(); S.photos.forEach((_, i) => { updateCard(i); updateRow(i); }); }
    updateScope(); refreshInspector();
  }

  // ------------------------------------------------------------ 폴더 열기 · 촬영 메모
  // stay = 지금 단계에 머무름 (2~4단계의 [폴더 열기])
  async function openFolder(path, stay) {
    path = path || (await pickFolder(S.folderPath));
    if (!path) return;
    msg(T("불러오는 중…"), true); App.status(T("불러오는 중…"), "keep");
    await flushRoll();
    const st = await api("open", { path });
    if (st.photos) { App.setState(st); msg(""); App.status(T("{0} — {1}장 불러옴", st.path, st.photos.length), "ok"); App.go(stay ? App.step : 0); }
    else msg("");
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
    makeStars($("rollStars"), (v) => { $("rollStars").set(v); rollChanged(); });
    makeStars($("pStars"), (v) => { if (S.sel.length) setField("rating", v); });
    fillPresets(); updateScope();
    $("tbody").addEventListener("keydown", cellKey); $("tbody").addEventListener("paste", cellPaste);
    App.openFolder = openFolder;   // 홈(최근 폴더) · Ctrl+O 에서도 씀
    $$("[data-act=open]").forEach((b) => (b.onclick = () => openFolder(null, !!b.closest("#page1, #page2, #page3"))));
    $$("[data-act=neg]").forEach((b) => (b.onclick = () => Negative.open()));
    $("viewGrid").onclick = () => setView("grid"); $("viewTable").onclick = () => setView("table");
    $("selAll").onclick = selectAll;
    $("selNone").onclick = () => setSel([]);
    $("work").closest(".main").addEventListener("click", (e) => {
      if (S.sel.length && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.target.matches("#work, #grid, #tableBox, #work .panel, #work .pbody, .main")) setSel([]);
    });
    $("exclBtn").onclick = async () => { const r = await api("exclude", { rows: S.sel }); if (r.rows) { mergeRows(r.rows); afterSel(); msg(r.on ? T("{0}장을 이번 작업에서 뺐어요", r.rows.length) : T("{0}장을 다시 넣었어요", r.rows.length), true); } };
    $("copyDown").onclick = async () => { const r = await api("copy_down"); if (r.rows) { mergeRows(r.rows); msg(T("첫 행 값을 아래로 복사했어요"), true); } };
    $("inBack").onclick = () => setSel([]);
    $("infoEdit").onclick = () => ValueDlg.open();
    $("viewBtn").onclick = () => Viewer.open();
    // 카메라를 고르면 그 카메라에 마지막으로 쓴 렌즈를 같이 넣는다 (다르면 렌즈만 바꾸면 됨)
    $("cam").onchange = () => { if (editPicked($("cam"), "cameras")) return; 
      const cam = P.cameras.find((c) => c.name === $("cam").value), cur = P.lenses.find((l) => l.name === $("lens").value);
      fillLenses((P.recent.pairs || {})[$("cam").value] || (cam && cur && cur.mount && cur.mount === cam.mount ? cur.name : "")); rollChanged();
    };
    $("lens").onchange = () => { if (!editPicked($("lens"), "lenses")) rollChanged(); };
    $("film").onchange = () => { if (editPicked($("film"), "films")) return; filmChanged(); rollChanged(); };
    $("iso").oninput = () => { updatePush(); rollChanged(); };
    for (const id of ["date", "title", "subject"]) $(id).oninput = rollChanged;
    for (const [id, k] of FIELDS) $(id).onchange = () => setField(k, k === "f" ? $(id).value.replace(/^f\//i, "") : $(id).value);
    $("revert").onclick = async () => { const r = await api("revert", { rows: S.sel }); if (r.rows) { mergeRows(r.rows); msg(T("{0}장에 따로 넣은 값을 지웠어요", r.rows.length), true); } };
    $("writeBtn").onclick = write;
    $("stop0").onclick = () => { api("stop"); $("stop0").disabled = true; $("stop0").textContent = T("멈추는 중…"); };
    $("memoGo").onclick = () => openMemo(S.memo && S.memo.path);
    $("memoOther").onclick = () => openMemo(null);
    $("memoBtn").onclick = () => openMemo(null);
    $("memoX").onclick = () => ($("memoBar").hidden = true);
    document.addEventListener("keydown", (e) => {
      if (App.step !== 0 || e.target.closest("input, textarea, select, dialog") || document.querySelector("dialog[open]")) return;
      if (e.key === " " && S.photos.length && !$("work").hidden && (S.sel.length || e.target.closest(".card")) && !e.target.closest("button:not(.card)")) {
        e.preventDefault(); const k = cards.indexOf(e.target.closest(".card")); Viewer.open(k >= 0 && !S.sel.length ? k : S.sel[0]);
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && S.photos.length) { e.preventDefault(); selectAll(); }
      if (e.key === "Escape" && S.sel.length) setSel([]);
    });
  }
  function presetsChanged(p) { P = { ...P, ...p }; refill(); rollChanged(); }

  return {
    init, setState, presetsChanged, roll, openFolder, mergeRows,
    stateChanged: setState,
    enter() { updateScope(); },
    leave: flushRoll,
    get photos() { return S.photos; },
    get sel() { return S.sel; },
    select(list) { setSel(list); },
    pick(i, add) { setSel(add ? (S.sel.includes(i) ? S.sel.filter((x) => x !== i) : [...S.sel, i]) : [i]); },
  };
})();
App.pages[0] = Exif;
