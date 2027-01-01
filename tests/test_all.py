"""受入基準(指示書のT01〜T17)のうち、自動で確かめられるもの。外部には接続しない。"""
import copy
import json
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build  # noqa: E402
import common as c  # noqa: E402
import daily  # noqa: E402
import fetcher  # noqa: E402
import validate  # noqa: E402

SETTINGS = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
SETTINGS["fetch"]["delay_sec"] = 0
NOW = datetime(2027, 1, 10, 7, 17, tzinfo=c.JST)


@pytest.fixture
def data(tmp_path):
    for f in ("teams.json", "related-support.json", "evidence.json", "candidates.json", "changes.json"):
        shutil.copy(ROOT / "data" / f, tmp_path / f)
    return tmp_path


def edit(root, name, fn):
    doc = c.load(name, root)
    fn(doc)
    c.save(name, doc, root)


def fake_fetch(pages, fail=()):
    def f(url, settings):
        if url in fail:
            return {"url": url, "state": "failed", "http": fail[url] if isinstance(fail, dict) else 503, "hash": None, "chars": 0, "error": "HTTP"}
        return {"url": url, "state": "ok", "http": 200, "hash": fetcher.text_hash(pages.get(url, "same")), "chars": 500, "error": None}
    return f


# T01 チーム完全性
def test_t01_real_data_is_valid_and_has_21_teams(data):
    assert validate.validate(data) == []
    teams = c.load("teams.json", data)["teams"]
    assert len(teams) == 21 and len({t["id"] for t in teams}) == 21


def test_t01_missing_team_is_error(data):
    edit(data, "teams.json", lambda d: d["teams"].pop())
    assert any("21チーム" in e for e in validate.validate(data))


# T02 料金と年度
def test_t02_old_season_cannot_be_open_2027(data):
    def f(d):
        p = next(t for t in d["teams"] if t["id"] == "sparkle-oita")["programs"][0]
        p["status"] = "open_2027"
    edit(data, "teams.json", f)
    assert any("旧年度" in e for e in validate.validate(data))


def test_t02_price_must_be_int_or_null(data):
    edit(data, "teams.json", lambda d: d["teams"][0]["programs"][0]["plans"][0].update(jpy="100,000"))
    assert any("金額" in e for e in validate.validate(data))


def test_t02_free_and_unknown_are_distinct(data):
    plans = c.load("teams.json", data)["teams"][0]["programs"][0]["plans"]
    assert any(p["jpy"] == 0 for p in plans)  # 無料は0、不明はnull
    assert c.load("teams.json", data)["teams"][0]["programs"][0]["extra_fee"]


# T03 証拠
def test_t03_open_program_needs_successful_official_evidence(data):
    edit(data, "evidence.json", lambda d: [e.update(access="failed") for e in d["items"] if e["id"] == "victoire-supporter-page"])
    assert any("公式の証拠" in e for e in validate.validate(data))


# T04 取得失敗でも旧値を保持し、終了にしない
def test_t04_failures_keep_old_data(data):
    before = c.load("teams.json", data)
    urls = {e["url"]: 403 for e in c.load("evidence.json", data)["items"]}
    rec = daily.run(date(2027, 1, 10), SETTINGS, root=data, fetch=fake_fetch({}, fail=urls), now=NOW)
    assert c.load("teams.json", data) == before
    assert rec["success_count"] == 0 and rec["failed_count"] > 0
    assert all(not e.get("last_success_at") for e in c.load("evidence.json", data)["items"])


def test_t04_empty_page_is_partial_not_change():
    assert len(fetcher.visible_text("<html><body><img src=a.png></body></html>")) < 80


# T05 SNSは未取得と明記
def test_t05_sns_reported_as_not_covered(data):
    rec = daily.run(date(2027, 1, 10), SETTINGS, root=data, fetch=fake_fetch({}), now=NOW)
    assert "未取得" in rec["sns_coverage"]


# T06 変更検知と二重記録の防止、T14 再実行
def test_t06_t14_change_detected_once(data):
    url = "https://victoirehiroshima.com/supporter/"
    daily.run(date(2027, 1, 10), SETTINGS, root=data, fetch=fake_fetch({}), now=NOW)
    assert c.load("review-queue.json", data)["items"] == []  # 初回は比べる相手がない
    for _ in range(2):
        rec = daily.run(date(2027, 1, 11), SETTINGS, root=data, fetch=fake_fetch({url: "new price"}), now=NOW)
    q = c.load("review-queue.json", data)["items"]
    assert len(q) == 1 and q[0]["owner"] == "victoire-hiroshima"
    assert sum(x["kind"] == "要確認" for x in c.load("changes.json", data)["items"]) == 1
    # 変化を見つけても、確定した金額は自動では変えない
    assert c.load("teams.json", data)["teams"][0]["programs"][0]["plans"][0]["jpy"] == 100000


# T07 候補の隔離
def test_t07_candidates_have_no_links(data):
    for x in c.load("candidates.json", data)["items"]:
        assert "http" not in x["text"]


def test_t07_unverified_cannot_be_open(data):
    def f(d):
        p = next(t for t in d["teams"] if t["id"] == "gunma-mammoth")["programs"][0]
        p.update(status="open_2027", season=2027)
    edit(data, "teams.json", f)
    assert any("verified_primary" in e for e in validate.validate(data))


def test_t07_short_url_rejected(data):
    edit(data, "teams.json", lambda d: d["teams"][9]["programs"][0].update(official_url="https://x.gd/AEQ7W"))
    assert any("短縮URL" in e for e in validate.validate(data))


# T08 締切
def test_t08_cutoff(data):
    called = []
    def f(url, settings):
        called.append(url)
        return fake_fetch({})(url, settings)
    s = dict(SETTINGS, daily_end="2027-02-20")
    assert not daily.run(date(2027, 2, 20), s, root=data, fetch=f, now=NOW).get("skipped")
    n = len(called)
    assert daily.run(date(2027, 2, 21), s, root=data, fetch=f, now=NOW)["skipped"]
    assert len(called) == n and not (data / "runs" / "2027-02-21.json").exists()
    with pytest.raises(SystemExit):
        daily.run(date(2027, 2, 21), s, root=data, fetch=f, now=NOW, force=True)
    rec = daily.run(date(2027, 2, 21), s, root=data, fetch=f, now=NOW, force=True, reason="開幕後の確認")
    assert rec["forced_reason"] == "開幕後の確認"


# T09, T10 無料モード
def test_t09_t10_paid_api_off_by_default():
    assert SETTINGS["paid_api_enabled"] is False and SETTINGS["budget_jpy"] == 0


# T13 安全性
@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)", "http://127.0.0.1/", "http://localhost/x",
                                 "http://169.254.169.254/latest", "http://10.0.0.5/", "https://user:pw@example.com/", "ftp://example.com/"])
def test_t13_unsafe_urls_rejected(url):
    with pytest.raises(fetcher.UnsafeURL):
        fetcher.check_url(url, resolve=False)


def test_t13_fetch_reports_blocked_without_network():
    assert fetcher.fetch("http://127.0.0.1/admin", SETTINGS)["state"] == "blocked"


def test_t13_scripts_are_dropped_and_data_is_escaped(data):
    assert "alert" not in fetcher.visible_text("<p>本文</p><script>alert(1)</script><style>x{}</style>")
    edit(data, "teams.json", lambda d: d["teams"][0].update(summary="</script><script>alert(1)</script>"))
    html = build.render(build.bundle(date(2027, 1, 1), data, SETTINGS))
    assert "</script><script>alert(1)" not in html


# T15 欠測日
def test_t15_missing_days_are_visible(data):
    daily.run(date(2027, 1, 1), SETTINGS, root=data, fetch=fake_fetch({}), now=NOW)
    daily.run(date(2027, 1, 3), SETTINGS, root=data, fetch=fake_fetch({}), now=NOW)
    assert build.missing_days(SETTINGS, date(2027, 1, 4), data) == ["2027-01-02", "2027-01-04"]


# T16 直接と間接
def test_t16_indirect_support_not_counted_as_team(data):
    def f(d):
        d["teams"][17]["programs"].append(copy.deepcopy(c.load("related-support.json", data)["items"][2]))
    edit(data, "teams.json", f)
    assert any("間接的な支援" in e for e in validate.validate(data))


def test_t16_counts_are_exclusive(data):
    b = build.bundle(date(2027, 1, 1), data, SETTINGS)
    assert sum(b["stats"]["by_team_status"].values()) == 21
    assert b["stats"]["by_team_status"]["open_2027"] == 3


# T17 物品
def test_t17_purchase_is_not_no_goods(data):
    def f(d):
        next(t for t in d["teams"] if t["id"] == "enshare")["programs"][0]["physical_rewards"] = "none_explicit"
    edit(data, "teams.json", f)
    assert any("購入型" in e for e in validate.validate(data))


def test_t17_no_program_claims_none_explicit_without_proof(data):
    progs = [p for t in c.load("teams.json", data)["teams"] for p in t["programs"]]
    assert all(p["physical_rewards"] != "none_explicit" for p in progs)


# 部分調査で全件確認済みにしない
def test_single_team_run_does_not_mark_all(data):
    rec = daily.run(date(2027, 1, 10), SETTINGS, root=data, fetch=fake_fetch({}), now=NOW, only_team="vc-fukuoka")
    assert rec["attempted_team_count"] == 1


def test_dry_run_writes_nothing(data):
    daily.run(date(2027, 1, 10), SETTINGS, root=data, fetch=fake_fetch({}), now=NOW, dry_run=True)
    assert not (data / "runs").exists()


def test_no_bank_account_in_public_data():
    blob = "".join((ROOT / "data" / f).read_text(encoding="utf-8") for f in ("teams.json", "related-support.json", "evidence.json"))
    assert "2322381" not in blob and "普通" not in blob
