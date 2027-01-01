"""毎日の調査。登録済みの公式ページを取得し、内容が変わったページを「要確認」に積む。

確定した情報(金額、受付状態)は自動では書き換えない。人が公式ページを読んで直す。
取得に失敗しても、前回までの情報はそのまま残す。失敗を「募集終了」の根拠にしない。
"""
import argparse
import sys
from datetime import date

import common as c
import fetcher
import validate


def in_period(today, settings):
    return date.fromisoformat(settings["daily_start"]) <= today <= date.fromisoformat(settings["daily_end"])


def targets(teams, related, evidence, only_team=None):
    """(持ち主のid, 証拠) の一覧。取得するのは公式の情報源だけ。"""
    ev = {e["id"]: e for e in evidence}
    out = []
    for owner in list(teams) + list(related):
        if only_team and owner["id"] != only_team:
            continue
        progs = owner.get("programs") or [owner]
        seen = set()
        for p in progs:
            for eid in p.get("evidence_ids", []):
                if eid in ev and ev[eid]["official"] and eid not in seen:
                    seen.add(eid)
                    out.append((owner["id"], ev[eid]))
    return out


def run(today, settings, root=None, fetch=fetcher.fetch, only_team=None, dry_run=False,
        force=False, reason=None, now=None):
    fixed_now = now is not None
    now = now or c.now_jst()
    stamp = now.isoformat(timespec="seconds")
    if not in_period(today, settings):
        if not force:
            return {"skipped": True, "reason": "調査期間の外。取得も更新もしない。"}
        if not reason:
            raise SystemExit("期間外に実行するには --reason が必要")
    teams = c.load("teams.json", root)["teams"]
    related = c.load("related-support.json", root)["items"]
    evdoc = c.load("evidence.json", root)
    try:
        state = c.load("state/hashes.json", root)
    except FileNotFoundError:
        state = {}
    try:
        queue = c.load("review-queue.json", root)
    except FileNotFoundError:
        queue = {"schema_version": 1, "items": []}
    changes = c.load("changes.json", root)

    per_owner = {}
    changed = []
    for owner_id, e in targets(teams, related, evdoc["items"], only_team):
        r = fetch(e["url"], settings)
        e["last_attempt_at"] = stamp
        per_owner.setdefault(owner_id, []).append(
            {"evidence_id": e["id"], "state": r["state"], "http": r["http"], "error": r["error"]})
        if r["state"] != "ok":
            continue  # 失敗や空のページでは何も書き換えない
        e["last_success_at"] = stamp
        old = state.get(e["id"])
        state[e["id"]] = r["hash"]
        if old and old != r["hash"]:
            changed.append((owner_id, e))

    open_keys = {(q["evidence_id"], q["date"]) for q in queue["items"]}
    for owner_id, e in changed:
        if (e["id"], today.isoformat()) in open_keys:
            continue  # 同じ日に同じ変更を二重に記録しない
        queue["items"].append({"date": today.isoformat(), "owner": owner_id, "evidence_id": e["id"],
                               "url": e["url"], "state": "open",
                               "note": "ページの内容が前回と違う。公式ページを読んで、データを直すか判断する。"})
        changes["items"].append({"date": today.isoformat(), "kind": "要確認", "team": owner_id,
                                 "text": f"「{e['title']}」の内容が変わった。中身は確認中で、掲載している情報はまだ変えていない。"})

    team_ids = [t["id"] for t in teams]
    def summarize(sources):
        states = [s["state"] for s in sources]
        if not states:
            return "not_configured"
        if all(s == "ok" for s in states):
            return "ok"
        return "partial" if any(s == "ok" for s in states) else "failed"
    owners = {}
    for oid in team_ids + [r["id"] for r in related]:
        if only_team and oid != only_team:
            owners[oid] = {"result": "not_attempted", "sources": []}
        else:
            src = per_owner.get(oid, [])
            owners[oid] = {"result": summarize(src), "sources": src}
    tres = [owners[i]["result"] for i in team_ids]
    record = {
        "run_id": f"{today.isoformat()}-{now.strftime('%H%M%S')}", "date_jst": today.isoformat(),
        "started_at": stamp, "finished_at": stamp if fixed_now else c.now_jst().isoformat(timespec="seconds"),
        "mode": "basic", "scope": only_team or "all", "dry_run": dry_run,
        "forced_reason": reason if force else None,
        "attempted_team_count": sum(r != "not_attempted" for r in tres),
        "success_count": tres.count("ok"), "partial_count": tres.count("partial"),
        "failed_count": tres.count("failed"), "not_configured_count": tres.count("not_configured"),
        "changed_pages": [e["id"] for _, e in changed], "review_open": sum(q["state"] == "open" for q in queue["items"]),
        "sns_coverage": "未取得。無料の基本モードはSNSとウェブ全体の検索を調べない。",
        "owners": owners,
    }
    if dry_run:
        return record
    c.save("evidence.json", evdoc, root)
    c.save("state/hashes.json", state, root)
    c.save("review-queue.json", queue, root)
    c.save("changes.json", changes, root)
    c.save(f"runs/{today.isoformat()}.json", record, root)
    errs = validate.validate(root)
    if errs:
        raise SystemExit("検証に失敗: " + "; ".join(errs[:5]))
    return record


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default=None, help="1件だけ調べるときのid")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force-after-cutoff", action="store_true")
    ap.add_argument("--reason", default=None)
    a = ap.parse_args()
    settings = c.load("settings.json", c.ROOT / "config")
    rec = run(c.now_jst().date(), settings, only_team=a.team, dry_run=a.dry_run,
              force=a.force_after_cutoff, reason=a.reason)
    if rec.get("skipped"):
        print(rec["reason"])
        sys.exit(0)
    print(f"{rec['date_jst']} 21チーム中 成功{rec['success_count']} 一部{rec['partial_count']} "
          f"失敗{rec['failed_count']} 情報源なし{rec['not_configured_count']} / 変化のあったページ {len(rec['changed_pages'])}")
