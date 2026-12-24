// 창: Pro 안내 · 설정 · 정보 · 네이버 앱 키.
"use strict";

const Dialogs = (() => {
  const FEATURE = { negative: K("네거 변환"), upload: K("업로드"), sync: K("동기화"), memo: K("촬영 메모 맞추기") };

  // ------------------------------------------------------------ Pro 안내
  function pro(feature) {
    const d = $("proDlg"), L = App.lic;
    $("proTitle").textContent = T("{0}은(는) Pro 기능이에요", T(FEATURE[feature] || feature));
    $("proMsg").textContent = ""; $("proKey").value = "";
    const tb = $("proTrial");
    tb.disabled = !!L.trial_used; tb.textContent = L.trial_used ? T("체험을 이미 사용했어요") : T("{0}일 무료 체험", L.trial_days || 14);
    tb.onclick = async () => { const j = await api("lic_trial"); App.lic = j.license; d.close(); };
    $("proAct").onclick = async () => { const j = await api("lic_activate", { key: $("proKey").value }); App.lic = j.license; if (j.ok) d.close(); else $("proMsg").textContent = j.msg; };
    return new Promise((res) => { d.onclose = () => res(); modal(d); });
  }

  // ------------------------------------------------------------ 설정
  function setPage(p) {
    pressSeg($("setDlg").querySelector(".setnav"), "data-sp", p);
    for (const div of $$("#setDlg [data-page]")) div.hidden = div.dataset.page !== p;
  }
  function planBox(L) {
    const b = $("planBox"); b.textContent = L.text; b.className = "plan " + (L.tone || "");
    $("sTrial").disabled = L.trial_used; $("sTrial").textContent = L.trial_used ? T("체험을 이미 사용했어요") : T("{0}일 무료 체험", L.trial_days);
    $("sOff").disabled = !L.is_pro;
    $("sProNote").textContent = T("Pro: 네거 변환, 5단계 업로드(카페 · Google Drive · Dropbox), 동기화, 촬영 메모 맞추기. 1~4단계는 계속 무료예요. 키 하나로 PC {0}대까지 쓸 수 있어요.", L.max_devices);
  }
  async function refreshServices() {
    const box = $("svcRows"); if (!$("setDlg").open || !App.pro) return;   // 1.0 무료판에는 연결된 서비스가 없다
    const acc = await Upload.refreshAccounts();
    box.innerHTML = "";
    for (const s of ["naver", "gdrive", "dropbox"]) {
      const a = acc[s]; if (!a) continue;
      const row = el("div", "acc"), t = el("div", "grow");
      t.append(el("b", "", a.name), el("br"), !a.key ? el("span", "bad small", T("앱 키 없음")) : a.on ? (() => { const s = el("span", "ok small"); s.append(icon("check", "sm"), " " + a.who); return s; })() : el("span", "muted small", T("연결 안 됨")));
      const b = el("button", "btn sm", a.on ? T("연결 해제") : T("연결")); b.type = "button"; b.disabled = !a.key || a.busy;
      b.onclick = async () => {
        if (a.on) { await Upload.toggleAccount(s); refreshServices(); }
        else { $("setDlg").close(); await App.go(4); Upload.toggleAccount(s); }
      };
      row.append(t, b); box.append(row);
    }
  }
  async function settings(page = "general") {
    const j = await api("settings");
    opt($("sLang"), j.languages, j.language);
    opt($("sTheme"), j.themes, j.theme); opt($("sFz"), j.sizes, j.fz);
    $("sArtist").value = j.artist; $("sReopen").checked = j.reopen; $("sBackup").checked = j.write_backup; $("sMemoDesc").checked = j.write_memo_desc;
    $("setVer").textContent = `${j.name} ${j.version}`; $("sExif").textContent = j.exiftool; $("sExif").className = App.P?.exiftool ? "ok" : "bad";
    if (App.pro) { const L = await api("license"); App.lic = L; planBox(L); }
    $("sKeyMsg").textContent = "";
    setPage(page); modal($("setDlg")); Update.refresh();
    refreshServices();
  }

  // ------------------------------------------------------------ 정보
  async function about() {
    const j = await api("about");
    $("abName").textContent = j.name; $("abVer").textContent = T("버전 {0}", j.version); $("abTag").textContent = j.tagline;
    const meta = $("abMeta"); meta.innerHTML = ""; meta.append(document.createTextNode(j.copyright));
    if (j.contact) { const a = el("button", "link", j.contact); a.type = "button"; a.onclick = () => api("open_url", { url: "mailto:" + j.contact }); meta.append(" · ", a); }
    if (j.homepage) { const a = el("button", "link", T("홈페이지")); a.type = "button"; a.onclick = () => api("open_url", { url: j.homepage }); meta.append(" · ", a); }
    const intro = $("abIntro"); intro.innerHTML = "";
    intro.append(el("p", "", T("필름을 스캔한 뒤의 반복 작업을 한 흐름으로 묶은 앱이에요. 원본은 건드리지 않고(백업은 _original 폴더), 보정 값은 사진 폴더의 .stillplus.json에 따로 저장해요.")));
    const card = el("div", "abSteps");
    j.steps.forEach((s, i) => {
      const d = el("div", "abstep"); d.append(el("span", "abn", String(i + 1)), icon(s.icon), el("b", "", s.name), el("span", "muted", s.desc));
      if (s.pro) d.append(el("span", "protag", "Pro"));
      card.append(d);
    });
    const keys = el("p", "faint small abkeys"); keys.append(el("kbd", "", "F1"), " ", T("도움말"));
    intro.append(card, keys);
    const st = $("abStatus"); st.innerHTML = ""; const t1 = el("table", "plain kvt abkv");
    for (const [k, v, ok] of j.rows) { const tr = el("tr"); const td = el("td", ok ? "" : "bad"); if (!ok) td.append(icon("warn", "sm"), " "); td.append(v); tr.append(el("td", "muted", k), td); t1.append(tr); }
    st.append(t1);
    const lic = $("abLic"); lic.innerHTML = "";
    lic.append(el("p", "", T("{0}는 다음 오픈소스 소프트웨어를 사용해요. 각 소프트웨어의 저작권은 해당 저작자에게 있어요.", j.name)));
    const t2 = el("table", "plain ablic");
    const hd = el("tr"); for (const h of [T("이름"), T("라이선스"), T("쓰는 곳")]) hd.append(el("th", "", h)); t2.append(hd);
    for (const [n, l, d, u] of j.licenses) {
      const tr = el("tr"), c = el("td");
      if (u) { const a = el("button", "link left", n); a.type = "button"; a.onclick = () => api("open_url", { url: u }); c.append(a); } else c.textContent = n;
      tr.append(c, el("td", "", l), el("td", "muted", d)); t2.append(tr);
    }
    lic.append(t2, el("p", "faint small", T("전체 목록과 원문은 아래 [라이선스 원문]에서 볼 수 있어요.")));
    $("abCopy").onclick = async () => {
      try { await navigator.clipboard.writeText(j.info); }
      catch { const ta = el("textarea"); ta.value = j.info; document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
      $("abMsg").className = "ok small nomargin"; $("abMsg").textContent = T("복사했어요. 문의할 때 붙여넣어 주세요.");
    };
    $("abCfg").onclick = () => api("open_path", { path: j.config });
    $("abLicDir").onclick = async () => { const r = await api("open_path", { path: j.license_dir }, { quiet: true }); $("abMsg").className = "bad small nomargin"; $("abMsg").textContent = r.error || ""; };
    $("abEula").onclick = async () => { const r = await api("open_path", { path: j.eula }, { quiet: true }); $("abMsg").className = "bad small nomargin"; $("abMsg").textContent = r.error || ""; };
    $("abMsg").textContent = "";
    pressSeg($("abSeg"), "data-ab", "intro"); abTab("intro"); Update.refresh();
    modal($("aboutDlg"));
  }
  function abTab(v) { $("abIntro").hidden = v !== "intro"; $("abStatus").hidden = v !== "status"; $("abLic").hidden = v !== "lic"; }

  // ------------------------------------------------------------ 네이버 앱 키
  async function naverKey() {
    const j = await api("up_key");
    $("keyNote").textContent = T("보통은 비워 두세요. 앱에 들어 있는 공용 키가 막혔거나 직접 관리하고 싶을 때만 네이버 개발자센터에서 발급받은 키를 넣습니다. (Callback URL: ") + j.callback + ")";
    $("kId").value = j.client_id; $("kSec").value = j.client_secret;
    $("kSave").onclick = async () => { await api("up_key_save", { client_id: $("kId").value, client_secret: $("kSec").value }); $("keyDlg").close(); Upload.refreshAccounts(); refreshServices(); };
    modal($("keyDlg"));
  }

  function init() {
    $("settingsBtn").onclick = () => settings();
    $("aboutBtn").onclick = about;
    onSeg($("setDlg").querySelector(".setnav"), "data-sp", setPage);
    onSeg($("abSeg"), "data-ab", abTab);
    $("sLang").onchange = async () => {
      const r = await api("set_setting", { key: "language", value: $("sLang").value });
      if (r.restart && (await ask(r.text, { title: r.title, ok: r.yes, cancel: r.later }))) {
        if (window.pywebview) api("restart"); else alertBox(T("브라우저로 열었을 때는 앱을 직접 다시 실행해 주세요."));
      }
    };
    $("sArtist").oninput = () => { api("set_setting", { key: "artist", value: $("sArtist").value }, { quiet: true }); };
    $("sTheme").onchange = () => { Look.apply($("sTheme").value, Look.fz); api("set_setting", { key: "theme", value: $("sTheme").value }); };
    $("sFz").onchange = () => { Look.apply(Look.theme, $("sFz").value); api("set_setting", { key: "fz", value: $("sFz").value }); };
    $("sReopen").onchange = () => api("set_setting", { key: "reopen", value: $("sReopen").checked });
    $("sBackup").onchange = () => api("set_setting", { key: "write_backup", value: $("sBackup").checked });
    $("sMemoDesc").onchange = () => api("set_setting", { key: "write_memo_desc", value: $("sMemoDesc").checked });
    $("sAct").onclick = async () => { const j = await api("lic_activate", { key: $("sKey").value }); App.lic = j.license; $("sKeyMsg").textContent = j.msg; planBox(j.license); };
    $("sTrial").onclick = async () => { const j = await api("lic_trial"); App.lic = j.license; planBox(j.license); };
    $("sOff").onclick = async () => { const j = await api("lic_off"); App.lic = j.license; planBox(j.license); };
    $("sCfg").onclick = async () => { const j = await api("settings"); api("open_path", { path: j.config }); };
    $("sNaverKey").onclick = naverKey;
    $("sPresets").onclick = () => { $("setDlg").close(); Presets.open(); };
  }

  return { init, pro, settings, about, naverKey, refreshServices };
})();
App.inits.push(Dialogs.init);
