"""データの検証。誤りがあれば一覧を出して終了コード1で終わる。"""
import sys
from urllib.parse import urlparse
import common as c

EXPECTED_TEAMS = [
    "ヴィクトワール広島", "Astemo宇都宮ブリッツェン", "キナンレーシングチーム", "シマノレーシング",
    "群馬マンモスレーシング", "弱虫ペダル サイクリングチーム", "VC FUKUOKA", "Team Cyclers",
    "備後しまなみ eNShare", "シエルブルー鹿屋かごしま", "稲城FIETSクラスアクト", "レバンテフジ静岡",
    "アヴニールサイクリング山梨", "ヴェロリアン愛媛", "イナーメ信濃山形", "NEXT TEST SET",
    "京都産業大学", "HPCJC-BRIDGESTONE-NIPPO", "Sparkle Oita Racing Team",
    "iRCタイヤサイクリングチーム", "エンバー東京",
]
SHORTENERS = {"x.gd", "bit.ly", "t.co", "tinyurl.com", "goo.gl", "is.gd", "ow.ly", "lnkd.in"}


def url_ok(u):
    p = urlparse(u or "")
    return p.scheme in ("http", "https") and bool(p.hostname) and p.hostname not in SHORTENERS


def check_program(p, where, ev_ids, errs):
    def bad(msg):
        errs.append(f"{where}/{p.get('id')}: {msg}")
    for key, allowed in (("type", c.TYPES), ("status", c.STATUSES), ("verification", c.VERIFICATIONS),
                         ("beneficiary", c.BENEFICIARIES), ("individual_eligible", c.ELIGIBLE),
                         ("physical_rewards", c.PHYSICAL)):
        if p.get(key) not in allowed:
            bad(f"{key} の値が不正: {p.get(key)!r}")
    for pl in p.get("plans", []):
        if pl.get("unit") not in c.UNITS:
            bad(f"料金の単位が不正: {pl.get('unit')!r}")
        j = pl.get("jpy")
        if j is not None and (not isinstance(j, int) or isinstance(j, bool) or j < 0):
            bad(f"金額は0以上の整数かnull: {j!r}")
    for e in p.get("evidence_ids", []):
        if e not in ev_ids:
            bad(f"証拠 {e} が evidence.json にない")
    if p.get("official_url") and not url_ok(p["official_url"]):
        bad("公式リンクがhttp(s)でない、または短縮URL")
    ok_ev = [ev_ids[e] for e in p.get("evidence_ids", []) if e in ev_ids]
    if p.get("status") in ("open_2027", "open_undated"):
        # 受付中と表示するには、公式の一次資料を実際に読めていることが必要
        if p.get("verification") != "verified_primary":
            bad("受付中の制度は verified_primary が必要")
        if not any(e["official"] and e["access"] == "ok" for e in ok_ev):
            bad("受付中の制度には、取得に成功した公式の証拠が必要")
        if not p.get("last_verified_at"):
            bad("受付中の制度には確認日が必要")
    if p.get("status") == "open_2027" and p.get("season") != 2027:
        bad("open_2027 なのに season が2027でない(旧年度の混同)")
    if p.get("verification") != "verified_primary" and p.get("last_verified_at"):
        bad("未確認の制度に確認日が入っている")
    if p.get("type") == "purchase_support" and p.get("physical_rewards") in ("none_explicit", "digital_only"):
        bad("商品の購入型を、物品なしとして表示できない")
    if p.get("physical_rewards") == "none_explicit" and p.get("verification") != "verified_primary":
        bad("none_explicit は一次資料に明示がある場合だけ")
    pr = p.get("progress")
    if pr and not all(isinstance(pr.get(k), int) for k in ("raised", "goal", "backers")):
        bad("クラウドファンディングの進み具合は整数で持つ")


def validate(root=None):
    errs = []
    teams = c.load("teams.json", root)["teams"]
    related = c.load("related-support.json", root)["items"]
    evidence = c.load("evidence.json", root)["items"]
    ev_ids = {}
    for e in evidence:
        if e["id"] in ev_ids:
            errs.append(f"evidence: id重複 {e['id']}")
        ev_ids[e["id"]] = e
        if not url_ok(e.get("url")):
            errs.append(f"evidence/{e['id']}: URLが不正")
        if e.get("access") not in c.ACCESS:
            errs.append(f"evidence/{e['id']}: access が不正")
    names = [t["name"] for t in teams]
    if names != EXPECTED_TEAMS:
        errs.append("teams: JBCF公式一覧の21チームと名称または順番が一致しない")
    ids = [t["id"] for t in teams]
    if len(set(ids)) != len(ids):
        errs.append("teams: idが重複")
    if [t["no"] for t in teams] != list(range(1, len(teams) + 1)):
        errs.append("teams: 番号が1からの連番でない")
    seen = set()
    for t in teams:
        if not t["programs"]:
            errs.append(f"{t['id']}: 制度が0件。未確認でも1件は記録する")
        if t.get("official_website") and not url_ok(t["official_website"]):
            errs.append(f"{t['id']}: 公式サイトのURLが不正")
        for u in t.get("sns", []):
            if not url_ok(u):
                errs.append(f"{t['id']}: SNSのURLが不正 {u}")
        for p in t["programs"]:
            if p["id"] in seen:
                errs.append(f"制度のid重複 {p['id']}")
            seen.add(p["id"])
            check_program(p, t["id"], ev_ids, errs)
            # 連盟や第三者への支援を、チームの制度として数えない
            if p["beneficiary"] in ("governing_body", "third_party_project"):
                errs.append(f"{t['id']}/{p['id']}: 間接的な支援はチームの制度に入れない")
    for r in related:
        if r["id"] in seen:
            errs.append(f"制度のid重複 {r['id']}")
        seen.add(r["id"])
        if r.get("category") not in c.CATEGORIES:
            errs.append(f"related/{r['id']}: category が不正")
        # Jプロツアーの21チームへの支援は teams.json に入れる。それ以外の国内チームだけ、ここに置ける。
        if (r.get("beneficiary") == "team") != (r.get("category") == "domestic_team"):
            errs.append(f"related/{r['id']}: 受け手がチームなのは category が domestic_team のときだけ(21チームは teams.json)")
        check_program(r, "related", ev_ids, errs)
    return errs


if __name__ == "__main__":
    errs = validate()
    for e in errs:
        print("NG", e)
    print(f"検証: {'合格' if not errs else str(len(errs)) + '件の誤り'}")
    sys.exit(1 if errs else 0)
