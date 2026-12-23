"""2단계 파일명 · 폴더: 파일명 템플릿 미리보기 · 이름 바꾸기, 연/월 폴더 정리 (이동 · 복사)."""
from __future__ import annotations

from pathlib import Path

from ..core import history, organize, rename
from ..core.library import natural_key
from .. import i18n
from ..i18n import tr


DEST_MAX = 6      # 최근 대상 폴더 개수 (설정 org_dests)


class FilesApi:
    def api_files_init(self, _):
        dest = str(self.folder.parent / tr("정리됨")) if self.folder else ""
        recent = [d for d in (i18n.setting("org_dests", []) or []) if isinstance(d, str)][:DEST_MAX]
        return {"tokens": [[k, v] for k, v in rename.TOKENS.items()],
                "structures": [[k, v] for k, v in organize.STRUCTURES.items()],
                "dest": recent[0] if recent else dest, "dests": recent or ([dest] if dest else []),
                "org": i18n.setting("org_on", True) is not False, "load": self.load_count}

    # ------------------------------------------------------------ 한 번에: 이름 바꾸고 (연 · 월 폴더로) 정리
    def _files_plan(self, req) -> dict:
        """이름 바꾸기 + 폴더 정리를 한 번에 계산. 파일은 건드리지 않는다.
        org.on=False 면 지금 폴더 안에서 이름만, copy=True 면 원본은 그대로 두고 새 이름으로 복사."""
        tokens = [t for t in req.get("tokens") or [] if t in rename.TOKENS]
        sep = req.get("sep", "-")
        org = req.get("org") or {}
        on = bool(org.get("on")) and bool((org.get("dest") or "").strip())
        dest = Path((org.get("dest") or "").strip()) if on else None
        copy = on and bool(org.get("copy"))
        roll = self.roll()
        self.sync_photos()
        targets = self.targets()
        n = len(self.photos)      # 프레임 번호 = 롤 안 순서 (제외해도 실제 컷 번호 그대로)
        dirs = {}
        if on:
            mplans, _missing = organize.plan_moves(targets, dest, org.get("struct", "ym"), org.get("basis", "shot"), roll)
            dirs = {pl.src: pl.dst.parent for pl in mplans}
        items, seen = [], {}
        for i, p in enumerate(self.photos):
            it = {"row": i, "photo": p, "src": p.name, "state": "ex", "final": None, "parts": [], "rel": ""}
            items.append(it)
            if p.excluded:
                continue
            parts = rename.name_parts(tokens, sep, p, i, roll, n)
            d = dirs.get(p.path) if on else p.path.parent
            if d is None:
                it["state"] = "nodate"
                continue
            final = d / "".join(x for x, _t in parts)
            it.update(final=final, parts=parts, rel=(d.relative_to(dest).as_posix() + "/") if on else "")
            it["state"] = "same" if final == p.path else "change"
            key = str(final).lower()
            seen.setdefault(key, []).append(it)
        # 충돌: 같은 결과 이름이 둘 이상이거나, 그 자리에 이미 파일이 있음.
        # 이름만 바꿀 때는 임시 이름을 거쳐 맞바꾸므로, 함께 이름이 바뀌는 사진이 지금 쓰는 이름이면 괜찮다.
        moving = {str(it["photo"].path).lower() for it in items if it["state"] == "change"}
        for key, group in seen.items():
            it0 = group[0]
            taken = it0["state"] == "change" and it0["final"].exists() and (on or key not in moving)
            if len(group) > 1 or taken:
                for it in group:
                    it["state"] = "bad"
        todo = [it for it in items if it["state"] == "change"]
        tree = []
        if on:
            by_dir = {}
            for it in todo + [it for it in items if it["state"] == "same"]:
                by_dir.setdefault(it["rel"].rstrip("/"), []).append(it)
            tree.append(str(dest))
            for k in sorted(by_dir, key=natural_key):
                tree.append(tr("└ {0}   {1}장").format(k.replace("/", " / "), len(by_dir[k])))
                first = by_dir[k][0]["final"].name
                tree.append(("   ├ " if len(by_dir[k]) > 1 else "   └ ") + first)
                if len(by_dir[k]) > 1:
                    tree.append("   └ …")
            new_dirs = sorted({k for k in by_dir if not (dest / k).exists()}, key=natural_key)
        else:
            new_dirs = []
        return {"items": items, "todo": todo, "on": on, "copy": copy, "dest": dest, "tree": tree, "new_dirs": new_dirs,
                "nodate": sum(it["state"] == "nodate" for it in items),
                "scandate": sum(1 for p in targets if not (p.own_date or roll.start or p.shot_date)) if "date" in tokens else 0}

    def api_files_plan(self, req):
        with self.lock:
            if not self.photos:
                return {"rows": [], "changed": 0}
            P = self._files_plan(req)
            roll = self.roll()
            # 넣어 두고 아직 파일에 안 쓴 롤 값 — 다른 폴더로 옮기면 따라가지 않으므로 미리 알린다
            unwritten = sum(1 for i, p in enumerate(self.photos) if not p.excluded and self.mark(i)[0] != "✓") \
                if self.et and P["on"] and not P["copy"] and (roll.camera or roll.film or roll.start or roll.title) else 0
        rows = [{"row": it["row"], "src": it["src"], "state": it["state"], "rel": it["rel"],
                 "parts": [[x, t] for x, t in it["parts"]], "dst": it["final"].name if it["final"] else ""}
                for it in P["items"]]
        ex = next((r for r in rows if r["state"] == "change"), None) or next((r for r in rows if r["parts"]), None)
        cnt = {k: sum(r["state"] == k for r in rows) for k in ("change", "same", "ex", "bad", "nodate")}
        return {"rows": rows, "changed": cnt["change"], "same": cnt["same"], "excluded": cnt["ex"],
                "conflicts": cnt["bad"], "nodate": cnt["nodate"], "scandate": P["scandate"], "unwritten": unwritten, "example": ex["parts"] if ex else [],
                "on": P["on"], "copy": P["copy"], "tree": "\n".join(P["tree"]), "new_dirs": P["new_dirs"],
                "src_dir": str(self.folder) if self.folder else "",
                "dest_dir": str(P["dest"]) if P["dest"] else ""}

    def api_files_do(self, req):
        with self.lock:
            P = self._files_plan(req)
            if any(it["state"] == "bad" for it in P["items"]):
                return {"error": tr("이름 충돌 {0}건").format(sum(it["state"] == "bad" for it in P["items"]))}
            todo = P["todo"]
            if not todo:
                return {"error": tr("바꿀 사진이 없어요")}
            journal, err = [], None
            renamed = any(it["final"].name != it["photo"].path.name for it in todo)
            if not P["on"]:
                journal = rename.apply_renames([rename.RenamePlan(it["photo"].path, it["final"]) for it in todo])
            else:
                for it in todo:          # 하나씩 — 중간에 실패해도 한 것까지는 기록해서 되돌릴 수 있게
                    try:
                        journal += organize.apply_moves([organize.MovePlan(it["photo"].path, it["final"])], copy=P["copy"])
                    except Exception as e:  # noqa: BLE001
                        err = f"{it['photo'].name}: {e}"
                        break
            if not P["copy"]:
                by_src = {old: new for new, old in journal}
                for p in self.photos:
                    p.path = by_src.get(p.path, p.path)
                self.save_adjustments()       # 이름 · 위치가 바뀐 사진의 보정 값도 따라가게
            if journal:
                self._record_files(P, journal, renamed)
            if P["on"]:
                ds = [d for d in [str(P["dest"])] + list(i18n.setting("org_dests", []) or []) if isinstance(d, str)]
                i18n.set_setting("org_dests", list(dict.fromkeys(ds))[:DEST_MAX])
            i18n.set_setting("org_on", bool((req.get("org") or {}).get("on")))
            n = len(journal)
        if err:
            return {"error": tr("{0}장 처리하고 멈췄어요 — {1}").format(n, err), "state": self.api_state(None)}
        msg = (tr("새 이름으로 {0}장 복사했어요") if P["copy"] else tr("{0}장 이름을 바꾸고 정리했어요") if P["on"]
               else tr("{0}장 이름을 바꿨어요")).format(n)
        return {"msg": msg, "state": self.api_state(None)}

    def _record_files(self, P, journal, renamed: bool) -> None:
        """작업 기록 한 줄 — 되돌리면 한 번에 원래대로 (이동 · 이름: 되돌려 옮김, 복사: 만든 파일 삭제)."""
        n = len(journal)
        if not P["on"]:
            new, old = journal[0]
            detail = f"{old.name} → {new.name}" + (tr(" 외 {0}장").format(n - 1) if n > 1 else "")
            self.record("rename", tr("이름 변경 · {0}장").format(n), history.pairs(journal),
                        title=tr("이름 바꾸기"), detail=detail, count=n)
            return
        srcs = sorted({str(old.parent) for _new, old in journal})
        src = srcs[0] + (tr(" 외 {0}곳").format(len(srcs) - 1) if len(srcs) > 1 else "")
        if P["copy"]:
            kind, title = "copy", (tr("새 이름으로 복사") if renamed else tr("폴더 복사"))
        else:
            kind, title = "move", (tr("이름 바꾸기 · 폴더 이동") if renamed else tr("폴더 이동"))
        self.record(kind, tr("{0} · {1}장").format(title, n), history.pairs(journal),
                    title=title, detail=f"{src} → {P['dest']}", count=n)

    # ------------------------------------------------------------ 이름 바꾸기
    def _rename_plans(self, req):
        tokens = [t for t in req.get("tokens") or [] if t in rename.TOKENS]
        self.sync_photos()
        return rename.plan_renames(self.targets(), tokens, req.get("sep", "-"), self.roll(), roll_photos=self.photos)

    def api_rename_plan(self, req):
        with self.lock:
            plans, conflicts = self._rename_plans(req)
            bad = {str(c).lower() for c in conflicts}
            return {"rows": [{"src": p.src.name, "dst": p.dst.name, "changed": p.changed,
                              "bad": str(p.dst).lower() in bad} for p in plans],
                    "conflicts": len(conflicts), "changed": sum(p.changed for p in plans),
                    "example": plans[0].dst.name if plans else ""}

    def api_rename_do(self, req):
        with self.lock:
            plans, conflicts = self._rename_plans(req)
            plans = [p for p in plans if p.changed]
            if conflicts:
                return {"error": tr("이름 충돌 {0}건").format(len(conflicts))}
            if not plans:
                return {"error": tr("바꿀 이름이 없어요")}
            journal = rename.apply_renames(plans)
            by_src = {old: new for new, old in journal}
            for p in self.photos:
                p.path = by_src.get(p.path, p.path)
            self.save_adjustments()       # 이름이 바뀐 사진의 보정 값도 따라가게
            text = tr("이름 변경 · {0}장").format(len(journal))
            first = journal[0]
            detail = f"{first[1].name} → {first[0].name}" + (tr(" 외 {0}장").format(len(journal) - 1) if len(journal) > 1 else "")
            self.record("rename", text, history.pairs(journal), title=tr("이름 바꾸기"), detail=detail, count=len(journal))
        return {"msg": tr("{0} 완료").format(text), "state": self.api_state(None)}

    # ------------------------------------------------------------ 폴더 정리
    def api_org_plan(self, req):
        dest = (req.get("dest") or "").strip()
        if not dest or not self.photos:
            return {"tree": tr("폴더를 불러오고 대상 폴더를 정하세요."), "count": 0}
        with self.lock:
            self.sync_photos()
            plans, missing = organize.plan_moves(self.targets(), dest, req.get("struct", "ym"), req.get("basis", "shot"),
                                                 self.roll())
        lines = [Path(dest).name or dest]
        summary = organize.summarize(plans, dest)
        for folder in sorted(summary, key=natural_key):
            lines.append(tr("└ {0}   {1}장").format(folder, summary[folder]))
        if missing:
            lines.append(tr("\n날짜가 없어 제외: {0}장\n(1단계에서 촬영일을 넣거나 '스캔일' 기준을 고르세요)").format(len(missing)))
        return {"tree": "\n".join(lines), "count": len(plans), "missing": len(missing)}

    def api_org_do(self, req):
        dest = (req.get("dest") or "").strip()
        copy = bool(req.get("copy"))
        with self.lock:
            self.sync_photos()
            plans, _missing = organize.plan_moves(self.targets(), dest, req.get("struct", "ym"), req.get("basis", "shot"),
                                                  self.roll())
            if not plans:
                return {"error": tr("옮길 사진이 없어요")}
            try:
                journal = organize.apply_moves(plans, copy=copy)
            except FileExistsError as e:
                return {"error": tr("이미 같은 이름의 파일이 있어요: {0}").format(e)}
            if not copy:
                by_src = {old: new for new, old in journal}
                for p in self.photos:
                    p.path = by_src.get(p.path, p.path)
            self.save_adjustments()
            text = (tr("폴더 복사 · {0}장") if copy else tr("폴더 이동 · {0}장")).format(len(journal))
            srcs = sorted({str(old.parent) for _new, old in journal})
            src = srcs[0] + (tr(" 외 {0}곳").format(len(srcs) - 1) if len(srcs) > 1 else "")
            self.record("copy" if copy else "move", text, history.pairs(journal),
                        title=tr("폴더 복사") if copy else tr("폴더 이동"), detail=f"{src} → {dest}", count=len(journal))
        return {"msg": tr("{0} 완료").format(text), "state": self.api_state(None)}
