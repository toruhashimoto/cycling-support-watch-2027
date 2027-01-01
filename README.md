# 自転車ロードレース 支援ガイド 2027

Jプロツアー2027の21チームと、若手の海外挑戦や競技連盟への支援を、個人が応援し、支える方法として整理する非公式のサイト。
お金の募集、仲介、決済は行わない。各チーム、各団体の公式の窓口へ案内するだけ。

## 仕組み

| 場所 | 中身 |
|---|---|
| `data/teams.json` | 21チームと、チームごとの支援制度(正本) |
| `data/related-support.json` | Jプロツアー以外の支援(若手の遠征、連盟への寄付など)。21チームの集計に入れない |
| `data/evidence.json` | 根拠にしたページ。取得できたか、いつ確かめたか |
| `data/candidates.json` | まだ確かめていない手掛かり。リンクを載せない |
| `data/changes.json` | 新着と変更の記録 |
| `data/runs/` | 毎日の調査の記録(1日1ファイル) |
| `data/review-queue.json` | 公式ページが変わったので人が確かめるべきもの |
| `scripts/validate.py` | データの検証 |
| `scripts/daily.py` | 毎日の調査 |
| `scripts/build.py` | サイトの生成(`dist/index.html`) |
| `site/template.html` | 画面(1ファイル。表示の切り替えは `#top` `#team-<id>` など) |

Pythonの標準ライブラリだけで動く。テストにだけ pytest を使う。指示書の推奨(Astro、pydantic)より部品を減らしたのは、1年間放っておいても依存の更新で止まらないようにするため。

## 使い方

```sh
python3 -m pytest -q tests            # テスト
cd scripts
python3 validate.py                   # データの検証
python3 build.py                      # dist/index.html を作る
python3 daily.py --dry-run            # 調査を試す(保存しない)
python3 daily.py --team vc-fukuoka    # 1チームだけ
```

## 毎日の調査が行うこと、行わないこと

- 行う: 登録済みの公式ページを取得し、本文が前回と変わったかを調べる。変わったページを `review-queue.json` と「新着」に「要確認」として載せる。
- 行わない: 金額や受付状態の自動書き換え。SNSの取得。ウェブ全体の検索。有料APIの利用(初期設定は無効、予算0円)。
- 取得に失敗したページ、空のページは何も書き換えない。失敗を募集終了の根拠にしない。
- 人が公式ページを読んで `data/teams.json` を直し、`data/changes.json` に1行足す。`review-queue.json` の該当行の `state` を `done` にする。

## 公開(GitHub Pages)

1. リポジトリの Settings > Pages で、Source を「GitHub Actions」にする。
2. Actions の「daily」を手動で1回実行する。成功すると、実行結果に公開URLが出る。
3. 以後は毎日 07:17(日本時間)ごろに動く。GitHubの都合で遅れたり抜けたりする。抜けた日はサイトの「調査状況」に出る。

公開リポジトリで60日間コミットがないと、定期実行はGitHubに止められる。毎日データをコミットするので通常は止まらない。

## 期間

`config/settings.json` の `daily_start` と `daily_end` で決める。初期値は2027年1月1日から12月31日。
期間の外では取得も更新もしない。期間外に動かすときは、手動実行で `force_after_cutoff` と `reason` を入れる。
完全に止めるときは、Actions の「daily」を Disable workflow にする。

## 守ること

- 未確認の申込先、銀行口座、短縮URL、公式と確かめられないSNSを載せない。
- 前年度の募集を今年の受付として載せない。`open_2027` は公式ページに2027年度と書いてあるものだけ。
- 連盟や第三者への支援を、チームへの直接の支援と混ぜない。
- 「返礼なし」(`none_explicit`)は、公式ページにそう書いてあるときだけ。
- チームのロゴや写真を使わない。公式ページの文章を丸ごと写さない。
- 承認なしにチームへ問い合わせを送らない。
