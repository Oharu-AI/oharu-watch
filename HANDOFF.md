# OHARU WATCH 作業引き継ぎ

最終更新: 2027-01-02（Claude）

## 2027-01-02 特集ページ「AIがAIを作る」を追加（Claude）

- 目的: 動画 https://youtu.be/7GJdL44AOfE で紹介されたAnthropicのレポート3本を、別ページで日本語で読めるようにする。
- ページ: `anthropic-rsi.html`（生成物）。トップの「今日の注目」の上に特集への入口を追加。
- 本文: `features/anthropic-rsi/*.json`。表示: `feature_page.py`。見た目: `feature.css`（Geminiのデザイン案をもとに、見出しの折り返しとリンクの見た目だけ追記）。直すときはこの3つを変えて `python3 generate_html.py`。
- 守ること: **全文翻訳にはしない。** 原文はAnthropicの著作物で、全文訳の公開には許可が要るため、自分の言葉の解説・数字・原文リンクにしている。原文の図の画像も使わない。
- 守ること: `update.yml` の `_site` へのコピーに `anthropic-rsi.html` と `feature.css` が必要。外すと特集だけ404になる。
- 確認済み: 原稿を書いていない別のAIがレポート2本の数字約180件を照合（誤り0件、表現の指摘15件は反映済み）。残り1本も原文と照合。自動テスト、スマホ375px・PC1280pxの表示。
- 未確認: 原文の図の画像そのもの（数字は図の説明文から取得）、リンク先の論文本体。
- 公開状況: pushするまで公開サイトには出ない。`git log origin/main..main` で未公開の保存を確認できる。

## 2026-10-22 PHP脆弱性の影響確認

- 目的: PHP脆弱性への懸念を受け、このサイトの利用技術と既存の安全対策を確認。
- PHPファイルはなく、公開はGitHub Pagesの静的配信。PHP実行環境を使う構成ではない。個別の脆弱性番号・報道URLは提示されていないため、特定CVEとの照合は行っていない。
- 既存コミット `d48139c` にURL検証、記事JSONのHTML脱出防止、CSP、更新処理へのGeminiキー引き渡し停止が入っていることを確認。今回の確認範囲で追加のコード修正が必要な問題は見つからず、コード・生成物は変更していない。
- 検証: `python3 -m unittest discover -v` は20件すべて成功。Python 3ファイルの構文検査も成功。
- 公開トップページをHTTPSで取得し、CSPの存在と実行スクリプト1本のSHA-256許可ハッシュ一致を確認。GitHub Actionsは直近3回とも成功（最新 run `39695449113`）。記事詳細のブラウザ操作検証・全体の侵入テストは実施していない。
- 作業開始時から存在する未追跡 `research/reddit-dedicated-page/` は変更していない。
- 次の作業: 本件に必須の追加作業なし。具体的なPHP脆弱性の報道が提示された場合は追加照合する。
- 再確認コマンド: `python3 -m unittest discover -v`、`PYTHONPYCACHEPREFIX=/private/tmp/oharu-watch-pycache python3 -m py_compile fetch_news.py summarizer.py generate_html.py`、`gh run list --limit 3`。

## 2026-08-26 国外記事のタイトル・要約翻訳を強化

- `AI最新情報（国外）` は短い英文も含め、タイトルと要約を優先して日本語化するよう判定を修正した。
- 保存済み記事の翻訳上限を40件から120件へ拡大し、Gemini由来の記事でも英語要約が残っていれば翻訳対象にした。
- 本文のない記事は、翻訳後の日本語タイトルを使った案内文を表示する。日本語文中に英語タイトルだけが残る問題を解消した。
- Googleの無料翻訳がHTTP 429になった場合、MyMemoryの無料翻訳へ自動で切り替える。翻訳リクエストには間隔を設け、両サービスのタイムアウト・接続切断でもニュース更新全体を停止しない。
- 新規記事にはRSSの元説明文を保存する。翻訳失敗で定型文になった国外記事は、次回RSS取得時に説明文を再取得できれば日本語要約へ自動修復する。
- GitHubの最新記事を取り込んだ保存データで国外127件を確認し、126件は日本語タイトル、残り1件は翻訳不要な製品型番のみ。要約は127件すべて日本語表示になった。
- `test_fetch_news.py` は翻訳・再修復・通信障害を含む12件が成功。Python構文検査も成功した。

## 2026-08-23 A構成＋B配色をニュース本体へ正式反映

- ユーザー承認済みの `design-proposals/concept-ab-editorial-signal.html` を基準に、ニュース本体へ正式採用した。
- `generate_html.py` の一覧・記事詳細へ、黄色の速報帯、`OHARU/WATCH`ロゴ、ピル型カテゴリナビ、`LIVE / CURATED INTELLIGENCE`表示を追加した。今後の自動更新でもデザインは維持される。
- `style.css` を黒背景・白文字・黄色アクセントのニュースメディア調へ刷新した。
  - PC: 大きな注目記事＋短い注目一覧＋右カテゴリ欄、通常記事は3列。
  - iPhone: 1列表示、44px以上のナビ、16:9画像、横はみ出しなし。
- 見出しを「おすすめ」から「今日の注目」、「通常の記事」から「カテゴリ別ニュース」へ変更した。おすすめ5件と通常記事の重複排除処理は維持している。
- 実データ323件で `index.html` と `article.html` を再生成した。
- Python構文検査と既存テスト6件が成功。表示データはおすすめ5件、通常228件、両者の重複0件。
- ブラウザで1280×720と390×844を確認し、両方で横はみ出し0、画像崩れ0、コンソールエラー0。追加表示は国内AIで30件から50件へ増えることを確認した。

## 2026-08-23 次期デザイン調査と3案のHTML試作

- 世界のニュースサイト19媒体と、W3C／web.devのアクセシビリティ・速度指針を調査した。
- `research/news-design-2026/` に調査計画、3担当の調査結果、現行サイト実測、統合報告を保存した。
- `design-proposals/` に比較ページと3つのレスポンシブHTML案を追加した。
  - A: エディトリアル・レジャー（新聞・経済紙調）
  - B: シグナル・グリッド（AI専門メディア調）
  - C: カーム・ブリーフ（読みやすさ・スマホ優先）
- 推奨は「Cを土台に、Aの見出しと罫線を組み合わせる」。Bは将来のReddit専用ページ向き。
- 3案を1280×720と390×844で確認し、横はみ出し0、空見出し0、各案のブラウザエラー0、HTML構文検査成功。ナビリンクは最小44pxにした。
- GitHub Pagesの公開成果物へ `design-proposals/` を追加し、iPhoneなど別端末から比較ページを開ける構成にした。公開URLは `https://oharu-ai.github.io/oharu-watch/design-proposals/`。
- 公開中のニュース本体 `index.html`、生成元 `generate_html.py`、`style.css` は変更していない。次は採用案を本番生成処理へ反映する。

### 2026-08-23 統合サンプル追加

- ユーザーの選択に基づき、A案の新聞型レイアウトとC案の白・紺・青を組み合わせた `design-proposals/concept-ac-editorial-blue.html` を追加した。
- 比較ページの最上部へ統合サンプルを追加。ニュース本体は未変更。
- 公開URLは `https://oharu-ai.github.io/oharu-watch/design-proposals/concept-ac-editorial-blue.html`。

### 2026-08-23 B配色の参考ページ追加

- A案の新聞型レイアウトへ、B案の黒背景・白文字・黄色アクセント・`OHARU/WATCH`ロゴを適用した独立HTML `design-proposals/concept-ab-editorial-signal.html` を追加した。
- 比較用の参考ページであり、ニュース本体は未変更。
- 公開URLは `https://oharu-ai.github.io/oharu-watch/design-proposals/concept-ab-editorial-signal.html`。

## 2026-08-22 タイトルの読みやすさ改善

- 英語の短いタイトルも翻訳対象と判定できるよう、本文とは別の英語タイトル判定を追加した。
- 無料Google翻訳後の見出しを、非エンジニア向けの平易な表現へ整える処理を `fetch_news.py` に追加した。企業名・製品名・数値は維持し、意味を一意に説明できる専門語だけを言い換える。
- 例: 「コーディングエージェント」は「プログラミング支援AI」、「ベンチマーク」は「性能テスト」、「ハーネス」は「AIを実際に動かす仕組み」。
- Google Newsがタイトル末尾へ重ねて付ける媒体名と「執筆」を除去する。媒体名は従来どおりカードの媒体欄に表示する。
- 国内媒体の日本語見出しは、媒体名の重複除去を除き、原文を尊重して専門語の自動置換を行わない。
- 保存済み306記事へ適用し、`index.html` と `article.html` を再生成した。
- `test_fetch_news.py` を追加。タイトル整形6項目、Python構文検査、HTML生成が成功した。
- 1280pxのブラウザ確認で横はみ出し0、空見出し0、コンソールエラー0。おすすめ先頭記事の重複媒体名が除去されていることも確認した。

## 目的

GitHub Pagesで公開する個人用ニュースダッシュボード。無料のRSS取得・本文抜粋・必要時のGoogle翻訳を基本とし、Gemini要約は既定で停止している。

## 現在の状態

- 表示・取得カテゴリは優先順に、`AI最新情報（国内）`、`AI最新情報（国外）`、`Apple（最新公式）`、`Apple（リーク情報）` の4つ。
- 国内AIの情報源をITmedia AI+、AIsmiley、AINOW、Publickey、Impress Watch、国内AI企業の公式発信、Googleニュース横断検索へ拡張した。
- Redditは `r/OpenAI`、`r/ClaudeAI`、`r/LocalLLaMA`、`r/singularity`、`r/Anthropic` を1本の人気順RSSとして取得する。Reddit本文はフィード内の内容を使い、投稿ページへ再アクセスしない。
- おすすめ5件は通常記事から除外するため、トップページで同じ記事は二重に表示されない。
- 直近7日分だけを保持する。通常の記事は各カテゴリ最大100件まで用意し、最初は30件、以後20件ずつ追加表示する。
- 画面は黒背景・白文字・黄色アクセントを基調に、新聞型の情報配置、固定ヘッダー、スマホ用横スクロールナビを統一したニュースメディア調のデザイン。
- 通常更新はRSS本文のみを使うため、元ページ取得による長時間処理を避ける。`FETCH_ARTICLE_PAGES=1` を指定したときだけ元ページの画像・本文を取得する。

## 今回の変更

- `fetch_news.py`: 4カテゴリ化、国内AI情報源追加、カテゴリの最低1件確保、同一タイトルの重複除去、Reddit有効化、元記事ページ取得の既定停止。
- `generate_html.py`: 4カテゴリ表示、ナビゲーション更新、おすすめと通常記事の表示重複を解消、カテゴリごとの表示上限を100件に拡大し、20件ずつの追加表示を実装。
- `style.css`: PC・スマホ共通のデザインシステムへ刷新。失敗した外部画像の既定画像への切り替えと、文字化け本文の表示保護も追加。
- `README.md` とGitHub Actions設定を現行運用へ更新。
- `articles.json` は実取得済み。2026-07-22時点で295件あり、表示上は国内AI 68件・国外AI 169件・Apple公式 1件・Appleリーク 57件。

## 検証結果

- `PYTHONPYCACHEPREFIX=/private/tmp/oharu-watch-pycache python3 -m py_compile fetch_news.py summarizer.py generate_html.py` は成功。
- Redditを含む実行で、Reddit RSSから4件を取得し、最大5件の新規記事を保存できた。
- `python3 generate_html.py` は295件で成功。
- 表示用データで、おすすめと通常記事の重複は0件、記事タイトル重複は0件を確認。
- ブラウザ実測で、国内AIは30件から50件へ追加表示され、残り15件の表示案内へ変わることを確認。
- 1280pxとスマホ相当375pxの両方で横はみ出し0、一覧・記事詳細の表示を目視確認。

## 未解決事項

- `iPhone Mania` はローカルのPython 3.9ではTLSエラーになる。ほかのApple情報源とGoogleニュースで更新は継続できる。
- `Impress Watch` と`Microsoft AI`は取得自体は成功するが、直近フィードではカテゴリ条件に一致する記事が0件だった。

## 次の作業

1. 次回の定期更新後も追加表示ボタンとカテゴリ件数が維持されることを確認する。
2. Apple公式の記事量を数日観察し、少なければApple公式の追加RSSを検討する。
3. 失敗している情報源は、RSS URLの変更を確認できた場合だけ修正する。

## 再開時のコマンド

```bash
git status --short
PYTHONPYCACHEPREFIX=/private/tmp/oharu-watch-pycache python3 -m py_compile fetch_news.py summarizer.py generate_html.py
python3 fetch_news.py
python3 generate_html.py
```
