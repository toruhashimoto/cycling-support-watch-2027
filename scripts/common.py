"""共通の定数と読み書き。標準ライブラリだけで動く。"""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
JST = timezone(timedelta(hours=9))

TYPES = {"fanclub", "sponsorship", "donation", "crowdfunding", "purchase_support",
         "digital_membership", "related_support", "follow", "other"}
BENEFICIARIES = {"team", "athlete", "university_club", "governing_body", "third_party_project", "unknown"}
STATUSES = {"open_2027", "open_undated", "listed_undated", "upcoming", "inquiry_only",
            "past", "ended", "unknown", "conflicting"}
VERIFICATIONS = {"verified_primary", "reported_secondary", "candidate", "handoff_unverified", "needs_review"}
ELIGIBLE = {"yes", "no", "unknown"}
PHYSICAL = {"none_explicit", "digital_only", "optional", "included", "unknown"}
UNITS = {"年額", "月額", "一口", "単発", "任意", "不明"}
ACCESS = {"ok", "partial", "failed", "pending"}
CATEGORIES = {"domestic_team", "young_abroad", "federation", "crowdfunding", "other"}

# 表示の優先順位。チームの代表状態は、いちばん上にある制度の状態で決める。
STATUS_ORDER = ["open_2027", "open_undated", "upcoming", "listed_undated", "inquiry_only",
                "conflicting", "past", "ended", "unknown"]


def load(name, root=None):
    return json.loads(((root or DATA) / name).read_text(encoding="utf-8"))


def save(name, obj, root=None):
    p = (root or DATA) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def now_jst():
    return datetime.now(JST)


def team_status(team):
    """チームの代表状態。金銭的な支援の制度(type が other と follow 以外)だけで決める。

    メールマガジンのような登録だけの案内しかないチームは「未確認」にする。
    """
    progs = [p for p in team["programs"] if p["type"] not in ("other", "follow")]
    if not progs:
        return "unknown"
    return min((p["status"] for p in progs), key=STATUS_ORDER.index)
