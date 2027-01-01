"""サイトの生成。data/ を読み、集計して site/template.html に埋め込み、dist/ に出力する。"""
import json
import shutil
import sys
from collections import Counter
from datetime import date

import common as c
import validate


def latest_run(root=None):
    d = (root or c.DATA) / "runs"
    files = sorted(d.glob("*.json")) if d.exists() else []
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def missing_days(settings, today, root=None):
    """調査を実行しなかった日。実行したふりをしないために、欠けた日をそのまま出す。"""
    d = (root or c.DATA) / "runs"
    have = {f.stem for f in d.glob("*.json")} if d.exists() else set()
    start = date.fromisoformat(settings["daily_start"])
    end = min(today, date.fromisoformat(settings["daily_end"]))
    out = []
    cur = start
    while cur <= end:
        if cur.isoformat() not in have:
            out.append(cur.isoformat())
        cur = date.fromordinal(cur.toordinal() + 1)
    return out


def stats(teams, related):
    ts = Counter(c.team_status(t) for t in teams)  # 21チームを1つずつ数える(重複なし)
    progs = [p for t in teams for p in t["programs"]]
    return {
        "team_count": len(teams),
        "by_team_status": {s: ts.get(s, 0) for s in c.STATUS_ORDER},
        # ここから下は重複ありの数。合計しても21にはならない。
        "teams_open_2027": sum(any(p["status"] == "open_2027" for p in t["programs"]) for t in teams),
        "teams_with_donation": sum(any(p["type"] == "donation" and p["status"].startswith("open") for p in t["programs"]) for t in teams),
        "teams_inquiry": sum(any(p["status"] == "inquiry_only" for p in t["programs"]) for t in teams),
        "programs_total": len(progs),
        "related_open": sum(r["status"].startswith("open") for r in related),
        "related_total": len(related),
    }


def bundle(today=None, root=None, settings=None):
    settings = settings or c.load("settings.json", c.ROOT / "config")
    today = today or c.now_jst().date()
    teams = c.load("teams.json", root)["teams"]
    related = c.load("related-support.json", root)["items"]
    for t in teams:
        t["status"] = c.team_status(t)
    run = latest_run(root)
    photos_file = c.ROOT / "site" / "photos.json"
    photos = json.loads(photos_file.read_text(encoding="utf-8")) if photos_file.exists() else {}
    return {
        "photos": photos,
        "settings": {k: settings.get(k) for k in ("site_title", "season", "season_opener", "daily_start", "daily_end", "issues_url", "operator")},
        "generated_at": c.now_jst().isoformat(timespec="seconds"),
        "teams": teams, "related": related,
        "evidence": c.load("evidence.json", root)["items"],
        "candidates": c.load("candidates.json", root)["items"],
        "changes": c.load("changes.json", root)["items"],
        "stats": stats(teams, related),
        "run": run, "missing_days": missing_days(settings, today, root),
    }


def render(data):
    tpl = (c.ROOT / "site" / "template.html").read_text(encoding="utf-8")
    # </script> や HTML のコメント開始がデータに混ざっても、ページを壊さないようにする
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return tpl.replace("/*__DATA__*/null", blob).replace("__TITLE__", data["settings"]["site_title"])


if __name__ == "__main__":
    errs = validate.validate()
    if errs:
        print("検証に失敗したので、サイトを作り直さない(前回の公開版が残る)")
        for e in errs:
            print("NG", e)
        sys.exit(1)
    out = c.ROOT / "dist"
    out.mkdir(exist_ok=True)
    data = bundle()
    (out / "index.html").write_text(render(data), encoding="utf-8")
    (out / ".nojekyll").write_text("")
    assets = c.ROOT / "site" / "assets"
    if assets.exists():
        shutil.copytree(assets, out / "assets", dirs_exist_ok=True)
    (out / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"dist/index.html を作成。{data['stats']['team_count']}チーム、制度{data['stats']['programs_total']}件")
