<a id="cli-reference"></a>

# CLI参照

選択順・origin・用途別ホスト一覧・bindingの永続編集は
[管理コマンドと設定例](../how-to/plugin-configuration.md#管理コマンド)を参照してください。
`config routing list/add/remove/move/clear`、`config plugin origins|enabled set/unset`、
`config hosts set/unset --purpose selection|connection`、共有認証用の`config auth hosts set/unset`を提供します。
共有対象は`config auth target show/set/unset/remove NAME`、資格情報セットは`config plugin credentials show/set/unset/remove ID NAME`、
bindingは`config plugin auth binding show/set/unset/remove ID NAME`、まとめ編集は`config plugin apply ID --file PATH`です。
旧config auth bindingと旧--purpose authは新コマンドを案内して拒否します。
書込みは`--scope common|profile|site`が必須で、`--dry-run`は変更案だけです。編集先は`--profile`・`--site global|HOST`で指定します。
認証target・認証変数・資格情報セット・bindingのsite編集は拒否します。
`config explain --url URL`は静的な選択理由を追加表示し、既存の`--host`とJSONキーを維持します。
`--origin`・`--host`は繰り返せます。順序は`--before ID`か`--after ID`で指定します。
binding setは`--target NAME`か繰り返す`--origin`、三権限の`--credential-access allow|ask|deny`・`--login allow|ask|deny`・`--auth-use allow|ask|deny`が必須です。

askは権限ごとに独立して確認し、標準CLIで対話できなければ承認未取得エラーで停止します。--yesで代用せず、無人実行ではallow・denyを明示します。管理操作や静的doctor・explainは確認を行いません。[確認時点とCookie参照の境界](../how-to/plugin-configuration.md#askの承認)を参照してください。
`--credentials NAME`は資格情報セットを選択し、省略時は資格情報なしです。資格情報セットのsetは`--credential 論理名=保管庫参照名`を繰り返します。
秘密値は既存credentialコマンドで登録します。`--session-persistence persistent|ephemeral`省略時はbinding→auth.defaults→persistentを継承します。
新形式のcookie export/import/browser-importは`--plugin ID --binding NAME`が必須で、永続bindingだけを対象にします。
認証overrideは新binding形式の`--auth-binding-replace`と、三権限・sessionだけの`--auth-policy-patch`です。

<a id="cli-forms"></a>

workflowは各周回の取得前にprofileの`logs/workflow`へ全取得予定を必須保存する。
workflow専用の`--workflow-progress-log enabled|disabled`はJSONL・テキストの逐次ログを制御する。
コマンド前後で受理し、明示値が設定に優先する。他コマンド・bare URL形式では拒否する。
disabledでも予定は必須。dry-runは値を受理するが専用ファイルを作成しない。

```text
image-downloader workflow URL --workflow-progress-log disabled
image-downloader --workflow-progress-log enabled workflow URL --json
```

予定保存失敗は終了コード1で、その周回の取得を開始しない。逐次ログ保存失敗は取得を継続し、
通常JSONの`workflow_log`に保存状況・警告を返す。
原文URLの記録と制限は[専用ログ](logging.md#workflow-execution-files)を参照する。

正規のコマンド形式は次のとおりです。

```text
image-downloader download URL [--image-format FORMAT] [--image-quality QUALITY] [options]
image-downloader workflow URL [--candidate-scope all|updated] [download options]
image-downloader state workflow [list|show|history|run|prune|prune-logs|targets|set|reset] [arguments] [options]
image-downloader verify logs ABSOLUTE_PATH [--json]
image-downloader verify workflow RUN_ID --source-dir ABSOLUTE_PATH [options]
image-downloader verify artifacts ABSOLUTE_PATH --run-id RUN_ID [options]
image-downloader inspect URL [options]
image-downloader download URL --inspect-only [options] # inspect の alias
image-downloader URL [download options]                 # bare-URL compatibility form
image-downloader doctor [--host HOST_OR_URL] [options]
image-downloader config path|explain|init [arguments] [options]
image-downloader config profile init NAME [options]
image-downloader plugin list|install|trust|revoke|uninstall [arguments] [options]
image-downloader cookie export|import|browser-import VALUE [options]
image-downloader help [COMMAND [SUBCOMMAND ...]]
```

## ヘルプの使い方

ヘルプは英語で表示します。`help`／`--help`は目的別のコマンド案内と代表例を表示し、
全オプションの一覧は表示しません。`help plugin`のような中間階層では、各サブコマンドの意味、
共通オプション、サブコマンドによって使える範囲が異なる指定を確認できます。
個別操作のヘルプは、その操作の位置引数、目的別オプション、選択肢、省略時の扱い、
必須・依存・排他条件、利用例を表示します。コマンド階層の前後に置いても適用範囲は変わりません。

```text
image-downloader help
image-downloader help download
image-downloader download --help
image-downloader help download --inspect-only
image-downloader help download --refresh-update-snapshot
image-downloader help state workflow history
image-downloader help state workflow set
image-downloader help verify workflow
```

`help COMMAND`と`COMMAND --help`は同じ内容です。downloadは検査・更新一覧のモード指定に合わせて
表示を切り替え、競合する両モードを指定した場合は通常取得のヘルプと併用不可の注記を表示します。
`Accepted without effect`は、受理するものの対象操作では効果がない指定です。
`Legacy invocation forms`には、サブコマンドと併用できない旧Cookie形式を掲載します。
`Uses configuration`は、利用者の設定を読み込んで表示した値ではなく、省略時に設定へ従うことを表します。

ヘルプは`--json`併用時も標準出力へのプレーンテキストで、正常終了コードは0です。
設定解決・設定生成・プラグイン実行・通信・ダウンロードを開始しません。

Cookie操作は`cookie export/import/browser-import`に統一しました。旧単独起動オプションは受理しません。[通常CLIの移行案内](../how-to/cli-option-migration.md)を参照してください。`URL`を単独で指定する形式は`download`へ読み替えます。

<a id="cli-state-effects"></a>

config 作成・rewrite の command ごとの副作用は [設定リファレンス](configuration.md#config-layers) が正本である。`config path` と `config explain` は観測専用である。

<a id="option-acceptance-and-effect"></a>

## オプションの受理と効果

<a id="workflow"></a>

### ワークフロー

`workflow URL --dry-run`は、実際にフィードを一度確認し、初回周回のURL選択を事前表示します。`--candidate-scope all|updated`と、コマンド前の指定を含む既存のワークフローオプションを受理します。`--dry-run`は`state workflow prune/prune-logs/set/reset`でも使えますが、他のコマンドとURL単独のダウンロード形式では拒否します。既存の値検証と排他条件は維持し、再試行オプションは検証するものの、待機や追加周回は実行しません。

事前表示には、選択・除外された候補と理由（`all`、`added`、`changed`、`unfinished`、完了済みで除外する`completed`）、削除候補、候補数・選択URL数を示します。選択時はフィード順を維持してURLを重複排除し、同じURLを持つ候補は選択結果と理由を共有します。対象manifestの検査、画像の取得・加工・保存、画像件数・出力名・ファイル競合の予測、取得成功の保証は行いません。出力・形式・既存ファイルのオプションは受理しますが、その動作はシミュレーションしません。

このコマンドは、`updates.json`・`workflow.json`の更新、設定の初期化・書き換え、Cookie・ファイルログの保存、通知送信を行いません。既存Cookieを独立したセッションへ読み込み、認証更新や通常のHTTP再試行は起こり得ますが、セッションの変更は破棄します。lockファイルと親ディレクトリは作成する場合があります。フィード・プラグインの認証、確認、後始末のコードは実行し、プラグインが起こす外部への副作用はサンドボックスで隔離しません。次の本実行ではフィードを再確認し、事前表示した一覧を予約するものではありません。

`--json`では、安全な一つの文書に`operation="workflow"`、`dry_run=true`、`source_url`、`download_scope`、`plugin_id`、`first_run`、`checked_at`、`candidates`、`changes`、`selected_urls`、`items`、`summary`、`stop_error`、`cancelled`を含めます。各項目は`candidate`・`selected`・`reasons`を持ち、集計は`candidates`・`selected_urls`・`selected_candidates`・`excluded_candidates`・`removed_candidates`を数えます。`first_run`は履歴比較が完了するまではnullで、その後は当該プラグイン・フィードの履歴がないことを示します。失敗時も確定済みの事前確認情報を保持します。このモードではプラグインの標準出力を標準エラー出力へ送ります。以下の結果項目は共通JSONの`execution.result`内にあります。空の選択を含め、成功時は0、エラーは既存の例外別終了コード、利用者キャンセルは130です。ダウンロードの部分成功を表す5は返しません。

```sh
image-downloader workflow https://example.test/feed --dry-run
image-downloader --dry-run workflow https://example.test/feed --candidate-scope all --json
```

`workflow URL`は、選択した更新確認プラグインを呼び、その後で選択URLを順にダウンロードします。

画像・付属ファイルの保存先は通常downloadと同じ`<profile>/downloads`で、`--output-dir`で変更する。
workflow専用の画像ディレクトリは作らず、`output.directory_format`も通常どおり適用する。
取得予定・逐次ログは`<profile>/logs/workflow`に保存し、`--output-dir`では移動しない。
通常診断は`<profile>/logs/debug.log`、章ログは画像の各章ディレクトリの`log.log`、
実行履歴は`<profile>/state/workflow-history.json`に残る。
対象ページURLと実際の画像要求URLの記録先・伏字の違いは[ログの保存先とURL](logging.md#workflow-output-locations)を参照する。

`core.generic-html`もワークフローに対応します。候補は要求ページ自体だけで、リンク先ページは含めません。revisionは、重複を含む抽出画像のURL・index・image_idの順序付き一覧を比較し、タイトル・本文・保存設定は無視します。URLクエリや順序の変化は更新になりますが、URLが同じまま画像本体が変化しても検知できません。HTMLは確認時と、選択したページのmanifest取得時にそれぞれ取り直します。再試行で画像結果を保持する規則は従来どおりです。画像0件のページも候補となり、通常ダウンロードと同じく空の章一つで成功します。空manifestの設定が制御するのは章0件の場合です。更新非対応のプラグインは`update_check_unsupported`を報告し、終了コードは4です。

```text
image-downloader workflow https://example.test/gallery --fallback-generic enabled
image-downloader workflow https://example.test/gallery --fallback-generic enabled --dry-run --json
```
既定の`--candidate-scope updated`は、追加・変更された候補と、現在も存在する未完了候補を選びます。`--candidate-scope all`は現在のスナップショット全体を選びます。初回実行は全候補を選びます。削除候補は取得せず、再出現した候補は再度追加として扱います。比較には専用のワークフロー履歴を使い、`--refresh-update-snapshot`の履歴から独立しています。

設定・プロファイル・ルート・セキュリティ、プラグイン設定・選択・フォールバック・取得方針、出力先、ディレクトリ形式、既存ファイル、画像形式・画像品質、JSON、コンソールの指定はワークフローにも適用します。既存の優先順位と排他条件、つまりORIGINAL形式と品質指定、pluginとforce-plugin、明示的なプラグイン選択と明示的なフォールバックの排他を維持します。明示的なプラグイン選択はフィードと全対象へ適用します。サイト設定はフィードに対して解決し、Cookie・接続を含めて対象間で共有します。`--yes`は受理しますが、新たな確認は追加しません。`--candidate-scope`は`workflow`の前後で受理し、`state workflow targets/set/reset`でも問い合わせ指定時に受理します。その他の操作では拒否します。更新一覧、検査、Cookie操作、`--host`、`--allow-unsigned`は、コマンド前に指定した場合も拒否します。

出力や設定を変えただけでは、完了済み候補を更新扱いにしません。新しい出力設定で再取得する場合は`all`を使ってください。`skip`でも取得・加工を先に行う点を含め、既存ファイル方針は維持します。再試行可能な失敗がある未完了URLは、初回周回後に再試行します。各再試行でフィードと対象manifestを取り直し、消えたURLを除外して、残った失敗と追加・変更URLを処理します。同じ呼び出し内では、`all`であっても変更のない成功・skip画像結果を保持します。次の呼び出しではURL単位の未完了状態と通常の既存ファイル方針を使います。

URL候補の更新判定と、対象URL内の画像の変更判定は別である。画像は`ImageResource`の全フィールドを
比較し、同じ`image_id`でも画像URLのクエリ、`referer`／`headers`、`original_filename`
などが変われば再取得する。画像本体や実際の要求URLは比較しない。
条件表と既知の制限は[実行時動作](runtime-behavior.md#workflow-retry-rounds)、
具体例は[workflowのFAQ](../how-to/faq.md#workflow-retry-faq)を参照する。

| ワークフロー専用オプション | 既定値 | 動作 |
| --- | --- | --- |
| `--workflow-retries` N | 1 | 追加の周回数。0以上の整数。0で再試行を無効化する。 |
| `--workflow-retry-delay` SECONDS | 600 | 各再試行前の固定待機時間。有限かつ0以上の数値。 |
| `--workflow-retry-timeout` SECONDS | 制限なし | 初回周回後の、待機・確認・取得を含む再試行期間。有限かつ正の数値。 |

これらのオプションは`workflow`の前後で指定でき、他のコマンドでは拒否します。設定ファイルのキーは追加しません。全件成功時は、その後の更新を待機・監視せず終了します。時間切れでは実行中の処理をキャンセルし、後始末と開始済み書き込みを確定するため、終了が指定時間を超える場合があります。同一フィードのプロセス間lockは、既定10分の待機中も保持します。変更画像にも既存ファイル方針を適用するため、`rename`では追加ファイルができ、`error`では既存出力との競合により失敗する場合があります。

`--workflow-retry-timeout`を省略した場合、周回数は有限ですが再試行全体の時間制限はありません。HTTPとlock取得には別の時間制限があります。プラグインフックと後始末には強制停止用の専用期限がなく、プラグインやOSのI/Oが停止すると無期限に待つ場合があります。再試行期限を指定しても、同期のブロッキング処理は強制中断できず、後始末や開始済み書き込みが期限を超えて待ち続ける場合の上限は保証しません。どちらの場合も初回周回には全体期限がありません。低速ストリーミング、lock、キャンセルの制限は[時間制限の境界](runtime-behavior.md#workflow-timeout-boundaries)を参照してください。

```sh
image-downloader workflow https://example.test/feed --workflow-retries 2 --workflow-retry-delay 30 --workflow-retry-timeout 300 --json
image-downloader workflow https://example.test/feed --workflow-retries 0
```

再試行の対象には、通信・認証・プラグイン・画像処理の失敗を含めます。秘密情報の未設定、非対応機能・形式、リダイレクト・サイズ・画素数の制限、終了済み画像処理、恒久的なHTTP 4xx（401・403・408・429を除く）、保存失敗、ファイル競合は対象外です。5xxは再試行できます。設定・状態・lockのエラーと予期しない内部例外はワークフローを停止します。HTTP単位の再試行も引き続き有効です。

JSONは`operation`、`source_url`、`download_scope`、`checked_at`、`candidates`、`changes`、`selected_urls`、`items`、`summary`、`stop_error`、`cancelled`を持つ一文書です。各項目は安全な`url`、`reasons`、`status`、`download`、`error`を持ち、downloadは`saved`・`skipped`・`failures`を再利用します。理由は`all`・`added`・`changed`・`unfinished`、状態は`success`・`partial`・`failed`・`unprocessed`・`removed`で、集計はこれらの状態を数えます。再試行設定、`rounds`、項目ごとの`attempts`、`timed_out`も含めます。全体の`outcome`は`success`・`incomplete`・`stopped`・`timed_out`・`cancelled`を区別し、キャンセル、時間切れ、停止、URL単位の未完了の順に優先します。通常表示では`URL results`の件数と全体結果を分けます。スナップショット確定前の停止は`update check result: not established`と表示し、失敗URLが0件でも成功とは限りません。

通常表示では、URL集計より前に周回0の対象選択も説明します。`Initial selection: candidates=N selected_urls=M`は、プラグインの候補数と重複を除いた選択URL数を分けて数えます。同じURLを複数候補が共有する場合があるためです。`Selection`は全件指定、追加・変更候補、以前の未完了候補のどれが理由かを説明し、候補の削除は別に報告します。後の再試行で初回選択の説明を上書きせず、再試行の詳細は周回別の出力に残します。

`updated`では、完了済み候補の比較対象フィールドが変わっていない場合、次のように表示することがあります。

```text
workflow (updated): success
Initial selection: candidates=1 selected_urls=0
Selection: current candidates are unchanged and previously completed; no downloads selected
First-run status is not recorded; added candidates do not necessarily indicate a first run.
URL results: success=0 partial=0 failed=0 unprocessed=0 removed=0
```

これは取得対象0件で正常終了したワークフロー実行であり、履歴記録が成功すれば実行履歴を一つ保存します。URL集計は対象の結果数であり、ワークフローの実行回数ではありません。空のスナップショットなら`plugin returned no candidates`、選択前の停止なら選択未確定を表示します。周回0の情報がなければ、選択詳細が記録されていないことを示します。初回実行かどうかは記録せず、追加候補から推測もしません。「変更なし」はプラグインのスナップショット比較を指し、画像のバイト列の検証ではありません。

周回別の結果は、スナップショット・差分・選択URL・削除URL・停止情報を公開します。最上位のスナップショットと差分は、準備が成功した最新周回のものです。試行結果は、統合したダウンロード結果、画像位置、安全なlocator・パス、状態、`attempted`、`retained`を持ち、周回0が初回です。途中の失敗はログ・イベント・JSONへ残し、ダウンロード通知は最終結果だけを含めます。停止時も完了済み結果と未処理対象を保持し、JSONモードの診断は標準エラー出力へ送ります。成功・選択対象なしは0、保存・skipを伴う画像・URL失敗は5、保存・skipのない失敗は1です。重大な停止は既存の例外別コード、キャンセルはSIGINT等で130、SIGTERMで143、SIGHUPで129です。

更新一覧取得中の`PluginError`は全体停止（通常4）だが、個別URLの`PluginError`は失敗として記録し、
次のURLへ進む。通常の`plugin_error`は追加周回の対象となる。発生箇所ごとの規則は
[エラー境界](runtime-behavior.md#workflow-error-boundaries)を参照する。
通常表示は各URLの`状態: URL`をstdoutへ、全体結果・選択理由・`URL results`をstderrへ出す。
例外停止時は`error [コード]: 理由`、キャンセル時は`workflow cancelled`もstderrへ出す。
`--json`では途中までの結果・`stop_error`・`cancelled`を一文書に含め、診断出力はstderrへ送る。
実行開始後の例外・協調的キャンセルでは、有効で書込み可能な専用ログに終了記録も残す。
記録項目、`run_corrected`、開始前の失敗や強制終了時の制限は
[中断時の記録](logging.md#workflow-interruption-records)を参照する。

<a id="cli-options"></a>

`--json`は全コマンドで受理します。**受理される指定でも効果があるとは限りません**。適用できないオプションは、設定解決前に`ArgumentError`となります。オプションはコマンド前、サブコマンド間、位置引数の後に置くことができ、受理条件と診断の優先順位は同じです。完全なオプション名と文書化した別名だけを受理し、`--j`や`--list`のような省略形は拒否します。

単一値のオプションは最後の指定を使います。繰り返し可能なJSON・ファイル指定は順序を保ち、すべてのファイル上書きを先に、その後でインライン指定を合成します。既定値と同じ値の明示指定も指定済みとして扱うため、`plugin list --allow-unsigned`は不正です。`--`でオプション認識を終了し、それ以降の文字列を位置引数として扱います。

位置引数だけでdownloadを選ぶのは、ホストを持つ絶対HTTP(S) URLの場合だけです。明示的なdownload・inspect・workflowにも同じURL条件を適用します。その他の単語は未知のコマンドです。

`help`、`help plugin`、`help config profile`は対応するヘルプを表示し、0で終了します。未知の対象や過剰な引数は引数エラーです。`--help`と`-h`は解析を早期終了しますが、それより前にオプション値が欠けていればエラーです。`--json`でもヘルプは常に標準出力のテキストで、設定・プラグイン・Cookie保存先は初期化しません。

| オプション | 受理され効果があるコマンド | 受理しても効果がない場合・拒否する場合 |
| --- | --- | --- |
| `--config PATH` | download、workflow、inspect、doctor、config explain/profile init、plugin、cookie、credential（plugin・smtp）、vault、state workflow、verify workflow、verify artifacts | config path/init、verify logsでは拒否 |
| `--profile NAME` | download、workflow、inspect、doctor、config explain、plugin、cookie、credential（plugin・smtp）、state workflow、verify workflow、verify artifacts | config path/init/profile init、vault、verify logsでは拒否 |
| `--data-root PATH` | download、workflow、inspect、doctor、config explain/init、plugin、cookie、credential（plugin・smtp）、vault、state workflow、verify workflow、verify artifacts | config pathとprofile initでは拒否 |
| `--plugin-root PATH` | download、workflow、inspect、doctor、config explain/init、plugin、cookie、credential（plugin・smtp）、vault、state workflow targets/set/resetの問い合わせ操作 | stateでは`--query-targets-from-workflow-url`指定時だけ受理。verify、config path、profile initでは拒否 |
| `--yes` | plugin install/trust/revoke/uninstallの確認 | config init/profile initは受理するが確認には使わない。他の解析済み指定も状態変更の承認にはならない |
| `--plugin-verification-override MODE` | download、workflow、inspect、doctor、plugin list/install/trust、state workflow targets/set/resetの問い合わせ操作 | stateでは`--query-targets-from-workflow-url`指定時だけ受理。config、cookie、credential（plugin・smtp）、vault、plugin revoke/uninstallでは効果なし。その他のstate操作とverifyでは拒否 |
| `--filter-workflow-url WORKFLOW_INPUT_URL` | state workflow targets/set/reset | 保存済み登録をworkflowの入力URLで絞り込む。プラグインは起動しない |
| `--query-targets-from-workflow-url WORKFLOW_INPUT_URL` | state workflow targets/set/reset | workflowの入力URLを使ってプラグインの更新確認を実行し、今回の対象候補を取得する。filter側とは相互排他 |
| `--plugin-config ID=JSON`、`--plugin-config-file PATH`、`--fallback-generic` | download、workflow、inspect、doctor | state、verify、config、plugin、cookieでは拒否 |
| `--plugin ID` | download（`--refresh-update-snapshot`を含む）、workflow、inspect、state workflow list/show/history/targets/set/reset | stateでは保存済みplugin IDを絞り込み、問い合わせ時は更新確認プラグインを選択する。その他では拒否 |
| `--force-plugin ID` | download（`--refresh-update-snapshot`を含む）、workflow、inspect | stateを含むその他のコマンドでは拒否 |
| `--plugin-download-policy ID=JSON`、`--plugin-download-policy-file PATH` | download（`--refresh-update-snapshot`を含む）、workflow | 検査を含む他のコマンドでは拒否 |
| `--no-console-log`、`--existing-file` | download、workflow、doctor、config explainの許可範囲 | 検査、cookie、その他のconfig・plugin操作では拒否 |
| `--image-format FORMAT`、`--image-quality QUALITY` | download、URL単独形式、workflow | 操作単位の最優先指定。ORIGINALと品質指定の併用は拒否。検査・doctor・configでは拒否 |
| `--output-dir ABSOLUTE_PATH` | 通常のdownload、URL単独形式、workflow | `download --inspect-only`と`--refresh-update-snapshot`では受理するが効果なし。verifyでは拒否 |
| `--source-dir ABSOLUTE_PATH` | verify workflow | 検証元の画像・章ログのルート。必須。その他では拒否 |
| `--directory-format FORMAT` | 通常のdownload、URL単独形式、workflow | `download --inspect-only`と`--refresh-update-snapshot`では受理するが効果なし。その他では拒否 |
| `--refresh-update-snapshot` | download | 更新確認後に最新の比較用スナップショットを保存し、追加・変更URLを表示する。画像は取得しない。他の操作では拒否 |
| `--inspect-only` | `download URL`の検査用の別形式 | `--refresh-update-snapshot`と排他的 |
| `--manifest-only` | inspect、`download URL --inspect-only` | 通常downloadでは拒否。`create_image_request()`を呼ばない |
| `--inspection-data url\|http\|all` | inspect、`download URL --inspect-only` | 標準出力に含める検査情報の段階。既定値`url`。通常downloadでは拒否 |
| `--host` | doctor、config explain | その他では拒否 |
| `--chrome-user-data-dir ABSOLUTE_PATH` | cookie browser-import | 専用Chrome Defaultプロファイルを明示。他のCookie操作・旧形式・その他コマンドでは拒否 |
| `--expected-key-id FINGERPRINT` | plugin install/trust | 初回署名付き承認・鍵変更に必要な指紋。Ed25519はSHA-256、新形式は `sha512:<hex>` |
| `--allow-key-change` | plugin install/trust | 新fingerprintを併記して鍵変更を承認 |
| `--allow-downgrade` | plugin install/trust | 最高承認版を保持してdowngradeを承認 |
| `--restore-trust` | plugin install/trust | 失効解除を明示 |
| `--allow-unsigned` | plugin install | 配置だけを行い、承認・失効を変更しない |
| `--content-digest DIGEST` | plugin trust | 実測内容のSHA-256またはSHA-512で固定し、bypass-signature用に承認 |
| `--forget-trust` | plugin uninstall | 信頼・失効・版履歴を明示的に削除 |

`--plugin-config`は繰り返し指定できる`ID=<JSON-object>`です。`--plugin-config-file`は、絶対パスの既存の通常JSONファイルを繰り返し指定する形式で、リンクは不可です。オブジェクトは正確に`{"plugin_id": "…", "config": {…}}`の形にします。ファイルのマッピングをコマンドラインのファイル順に再帰的に合成し、その後でインラインの`--plugin-config`を出現順に再帰的に合成します。このオプションはYAMLを受け付けません。

`--plugin-download-policy`は繰り返し指定できる`ID=<JSON-object>`です。`--plugin-download-policy-file`は、絶対パスの既存の通常JSONファイルを繰り返し指定する形式で、リンクは不可です。オブジェクトは正確に`{"plugin_id": "…", "download_policy": {…}}`の形にします。選択したサイトプラグインだけを対象にフィールドごとに合成し、コアが所有する`download_policy`スキーマで検証します。永続化はしません。`request_concurrency`、`chapter_concurrency`、`image_concurrency_per_chapter`、`preserve_image_start_order`は[設定](configuration.md#config-plugin-settings)を参照してください。

`--plugin-verification-override`は`strict`・`bypass-all`・`bypass-catalog`・`bypass-signature`を受理します。同じ四モードを共通・profileの`security.plugin_verification`に保存でき、一時指定を優先します。`warn`・`off`は受理しません。`plugin list`は静的診断へモードを適用し、正常なcatalogの登録一覧も表示します。bypass-allで不正catalogを無視した場合は警告と空の一覧を返します。list・doctorは外部コードを実行せず、永続設定やcatalogを書き換えません。

プラグイン配置を使用しない操作では、設定済み`plugins.root`の実在・ディレクトリ種別・アクセス可否を検査しません。保存済み状態・履歴、Cookie、資格情報、保管庫の操作はプラグイン配置から独立しています。設定の型・絶対パスの検証と、明示した`--plugin-root`の安全性検証は維持します。`config explain`は設定値と由来を表示し、実際のプラグイン配置・検証結果は`doctor`で確認します。

ユーザー設定を自動読込みした場合、設定値とCLI上書き値を標準エラーへ分けて表示します。

```text
Plugin verification (configured): strict
Plugin verification override: bypass-all
```

上書き未指定時は`Plugin verification override: none`と表示します。この診断は検証を実施したことを意味しません。credential・vaultなど検証しない操作でも同じ形式です。`--json`の標準出力には混入しません。明示的な`--config`指定時と既定値使用時は、この診断を表示しません。

download・inspect・workflowとstateの問い合わせ操作で`--plugin ID`を使う場合、有効かつ非組み込みのサイトプラグインが、通常のmatcherで入力URLを受理する必要があります。問い合わせ指定のないstate操作では保存済みplugin IDの絞り込みだけを行い、プラグインの存在・有効性は検査しません。`--force-plugin ID`は、有効な非組み込みサイトプラグインであることを確認した後でだけmatcherを省略します。両者は排他的で、明示的な`--fallback-generic=enabled|disabled`とも併用できません。`--fallback-generic`は、パーサーの既定値`auto`、`enabled`、`disabled`を受理し、`auto`は解決済み設定を維持します。`--existing-file`の値は`overwrite`・`skip`・`rename`・`error`です。

`--image-format`は`ORIGINAL`・`JPEG`・`PNG`・`WEBP`を受理し、設定の`output.image_format`より優先します。CLI未指定なら設定を使い、設定も`null`なら最終Artifactの形式を維持します。`--image-quality`は0〜100の整数で、JPEG・WEBPの非可逆品質を明示し、プラグインの下限・ロスレス要求にも優先します。未達は記録して保存を続けます。設定を含め、実効形式が`ORIGINAL`の場合は品質指定を併用できません。設定が`ORIGINAL`の場合は`--image-format JPEG`等で上書きしてから品質を指定してください。品質の永続設定と旧force指定は受け付けません。[保存条件](configuration.md#image-save-format)を参照してください。

`--output-dir`は、通常のダウンロード一回の画像出力ルートだけを置き換えます。安全な絶対ディレクトリパスが必要で、プロファイルのログ・Cookie・更新状態は移動しません。`--directory-format`は、同じトークン検証を使って`output.directory_format`をその操作だけ上書きします。併用もでき、`--output-dir C:\Base --directory-format destination_%CHAPTER_NUMBER%`なら`C:\Base\destination_0001`以下へ保存します。`output.isolate_by_plugin=true`なら、選択した出力ルートと章ディレクトリの間に`<normalized-host>/<selected-site-plugin-id>/`を挿入します。どちらもYAMLは書き換えません。

<a id="cli-exit-status"></a>

| 終了コード | 意味 |
| --- | --- |
| 0 | 成功 |
| 1 | 一般的な失敗、または全画像の失敗 |
| 2 | 引数・設定の検証失敗 |
| 3 | 認証・秘密情報の取得失敗 |
| 4 | プラグインの発見・検証・実行の失敗 |
| 5 | 画像の部分成功、またはinspectでの一部画像要求の解決失敗 |
| 129 | Linux・macOSで通常workflow/downloadに届いたSIGHUPによる中断 |
| 130 | SIGINT（Ctrl+C）、通常のキャンセル、または`KeyboardInterrupt` |
| 143 | Linux・macOSで通常workflow/downloadに届いたSIGTERMによる中断 |

通常workflow/downloadの協調的な中断では、開始済みの終了処理を待ってJSONと履歴に終了コードを反映します。
CLI起動前・強制終了・未捕捉の`KeyboardInterrupt`などではJSONの出力を保証できません。

<a id="cli-io"></a>

<a id="command-io-and-side-effects"></a>

## コマンドの入出力と副作用

この表は、argparseが解析できる形式だけでなく、コマンド処理の挙動を示します。「読み取り」は結果に影響する入力、「書き込み」は永続的なファイルシステムへの影響です。`--json`は成功時の標準出力の表現だけを変え、入力や書き込み対象は変えません。

| コマンド | 位置引数 | 読み取り | 書き込み・操作 | 標準出力と標準エラー出力 | 終了コード |
| --- | --- | --- | --- | --- | --- |
| `download URL` | 絶対HTTP(S) URL一つ | 解決済み設定・レイヤー、選択プラグインのソース・カタログ、Cookie jar、一覧表示時だけ更新状態 | 利用者設定の初回作成・書き換えを行う場合がある。通常は画像・レポート・ログ・Cookie差分を書き込み、一覧表示は更新状態などを保存するが画像は取得しない | 通常は章・結果、JSONは一つの結果オブジェクト。診断とJSONモードのプラグインの`print()`は標準エラー出力 | 0、1、3、4、5 |
| `download URL --refresh-update-snapshot` | 同じURL | 選択サイトの`UpdateProvider`と更新状態 | 同じ初期作成・書き換え。更新スナップショットとlockを保存し、画像出力は割り当てない | 追加・変更候補のURLを標準出力、集計を標準エラー出力。JSONは`updated_urls`と`removed` | 0、または操作の失敗 |
| `inspect URL` / `download URL --inspect-only` | 絶対HTTP(S) URL一つ | 解決済み設定・レイヤー、選択プラグインのソース・カタログ、プロファイルのCookieスナップショット | 設定作成・書き換え、Cookie変更・debugログ・更新状態・出力・レポートの保存、イベント、通知は行わない。サイトの`inspect()`と、`--manifest-only`以外では各`create_image_request()`・`AuthFlow.apply()`を順に実行し、送信しない実効要求を構築する。画像本文の取得・回復・加工・保存・出力割当は行わない。補助HTTPによるサーバー側の副作用は起こり得る | 標準出力は一つの検査JSON（`--json`なしでは整形JSON）。プラグインの`print()`は標準エラー出力へ転送する。既定の`--inspection-data url`は最小限の投影で、`http`・`all`にはクエリ・ヘッダー・Cookie・本文・トークン・`plugin_data`が含まれ得る。どちらの出力もログ・CI成果物・遠隔計測・問い合わせ・第三者へ転送しない | 0、一つ以上の解決失敗は5、操作失敗は2・3・4・1 |
| `doctor [--host HOST_OR_URL]` | 位置引数なし。hostはホスト名または絶対HTTP(S) URL | 解決済み設定・レイヤー、プラグインソース・カタログ、必要なら選択候補 | なし。レジストリだけを構築し、設定・カタログ・Cookie・画像ファイルを作成・書き換えしない | 人向けのレポート、または一つのJSONオブジェクト | 正常0、不健全なプラグイン診断4、処理済みエラー2・4 |
| `verify logs ABSOLUTE_PATH` | フォルダーまたはlog.log/debug.logファイル | 保存済みログだけ | なし | 記録済みエラーと判定不能項目、または一つのJSON文書 | 0・1・2・5 |
| `verify workflow RUN_ID --source-dir ABSOLUTE_PATH` | 正規UUIDの実行IDと出力ルート | 設定、プロファイルの履歴、保存済み画像と章ログ。画像検査の条件指定時は実行別の台帳も読む | 履歴の読取りロックと親ディレクトリ。追加検査では下記の検査状態も保存し得る | URL別の取得確認と章ログ判定、指定時は画像の照合結果も含む | 0・1・2・5 |
| `verify artifacts ABSOLUTE_PATH --run-id RUN_ID` | 絶対出力ルートと正規UUIDの実行ID | 設定、実行別の台帳と選択画像、プロファイルの検査状態 | 検査用ロックと親ディレクトリ、条件に応じて進捗とデコード済みキャッシュ | [保存画像の内容照合](#保存画像の内容照合)の結果と集計 | 0・1・2・5 |
| `config path` | なし | OS標準パスと同梱の基準設定の場所 | なし | パスのオブジェクト、または人向けのパス表示 | 0・2 |
| `config explain [--host HOST_OR_URL]` | なし | 選択した設定レイヤーと実行時オプション | なし | 有効値と由来のレポート | 0・2 |
| `config init [ABSOLUTE_PATH]` | メイン設定の絶対パスを省略または一つ指定 | テンプレートと保存先の安全性情報 | 未作成のメインYAMLを指定位置へ一つ作成。上書きしない | 作成パスのオブジェクト、またはメッセージ | 0・2 |
| `config profile init NAME` | プロファイル名一つ | メイン設定の存在とパスの安全性 | メイン設定がなければ作成し、その後で未作成のプロファイルYAMLを一つ作成 | メイン・プロファイルのパスのオブジェクト、またはメッセージ | 0・2 |
| `plugin list` | なし | 解決済み設定、カタログ、発見したソース単位 | なし。検証の上書きは発見時の診断だけに作用 | カタログの登録内容と診断 | 0・2・4 |
| `plugin install SOURCE`、`trust SOURCE`、`revoke ID`、`uninstall ID` | 操作に応じたソースディレクトリまたはmanifest ID | 解決済み設定、ソース・カタログ、確認入力 | 設定の初期作成・書き換え、トランザクションによるプラグインディレクトリ・カタログ変更 | カタログの登録内容、または削除結果のオブジェクト | 0・2・4 |
| `cookie export PATH` | 未使用の出力パス | 解決済み設定とプロファイルのCookie保存先 | 暗号化した書き出しファイル | 操作・対象のオブジェクト、またはメッセージ | 0・2・3 |
| `cookie import PATH` | 既存の暗号化書き出しファイルのパス | 解決済み設定、取り込みファイル、プロファイルのCookie保存先 | プロファイルの暗号化Cookieを合成・保存 | 操作・対象のオブジェクト、またはメッセージ | 0・1・2・3 |
| `cookie browser-import DOMAIN` | Cookieを利用するホスト | 解決済み設定、ブラウザーのCookieデータベース、プロファイルのCookie保存先 | プロファイルの暗号化Cookieを合成・保存 | 操作・対象のオブジェクト、またはメッセージ | 0・2・3 |

`config init`は`--config`・`--profile`を受理せず、任意のパスは位置引数で指定します。`config profile init`はメイン設定の場所として`--config`を受理し、`--profile`・`--data-root`・`--plugin-root`を拒否します。処理側が拒否する指定では、最後の指定を採用するのではなく、主操作の前に引数エラーで終了します。上のコマンド表と[オプション表](#cli-options)で、受理・効果あり・効果なし・拒否を区別してください。

<a id="cli-cookie-actions"></a>

<a id="cookie-actions-and-browser-support"></a>

### Cookie操作とブラウザー対応

`cookie export PATH`と`cookie import PATH`は、制御端末で`Passphrase:`と表示して入力を求めます。パスフレーズはオプションや環境変数で受け付けません。`export`では`Confirm passphrase:`でもう一度入力します。パスフレーズが一致し、未使用の出力先に暗号化ファイルを保存できたら成功します。

新規書き出しは形式2を使い、`import`は形式1と2を読み取ります。Windowsの通常の保存先とFAT32・exFATのUSBに書き出せます。Linux・macOSではハードリンクに対応する保存先を使ってください。

`cookie browser-import DOMAIN`は、任意のブラウザー読み取り依存を`pip install 'image-downloader[browser-cookies]'`で追加してから使ってください。一致するブラウザーCookieを読み取り、現在のプロファイルへ合成します。3操作とも、成功JSONにはCookie値・パスフレーズ・ブラウザーの記録・暗号鍵を含めません。暗号化・合成・lockの挙動は[実行時の挙動](runtime-behavior.md#runtime-cookies)を参照してください。

`DOMAIN`はCookieを利用するホストです。たとえば`gallery.example.com`には、そのホストのCookieと
適用可能な親Domain Cookie（`.example.com`など）を既定で取り込みます。親host-only Cookieや
兄弟・子ドメインは取り込みません。同梱PSLのICANN・PRIVATE境界を越えるCookieは除外し、
IPやPSL不明のホストは完全一致だけを許可します。明示Chrome取込みと自動検出に同じ規則を使います。
従来の完全一致限定より取込み対象が増えますが、Cookieの属性は変更しません。

`cookie import PATH`の相対パスはCWD基準です。絶対パスも使用できます。`..`、シンボリックリンク、
Windows再解析ポイントを含む経路は設定エラー（終了コード2）です。不在・読取り不能はストレージの失敗
（終了コード1）、暗号形式の不正・誤パスフレーズは認証エラー（終了コード3）として区別します。

`cookie browser-import DOMAIN --chrome-user-data-dir ABSOLUTE_PATH`は、閉じたChromeの専用user-data-dirを指定します。
`Default/Network/Cookies`と`Local State`だけを安定した一時コピーとしてChrome専用ローダーへ渡し、既定プロファイル・別ブラウザ・旧パスを探索しません。
欠落・不正なファイル・リンク／再解析ポイント・ハードリンク・読取り中の変更は拒否します。復号失敗時も自動探索へ戻りません。
指定しない既存形式は従来の自動探索を維持します。アプリprofileやDOMAINだけでは取得元ブラウザを隔離できません。
本体APIは`CookieStore.import_browser(domain, *, chrome_user_data_dir: Path | None = None)`です。
実Chromeによる動作確認は[隔離環境専用の手動試験](../../../manual-tests/browser-cookies/README.md)で扱い、CI・AIでは人工データだけを使用します。

<a id="cli-examples"></a>

<a id="common-invocations"></a>

### よく使う呼び出し方

```powershell
# 名前付きプロファイルで取得し、既存の出力を上書きしない。
image-downloader download https://example.test/gallery --profile comics --existing-file skip

# 自動処理向けに変更・新規URLだけを出力する。画像は取得しない。
image-downloader download https://example.test/gallery --refresh-update-snapshot --json

# 設定を変更せず、サイトの上書き設定と選択したプラグインを検査する。
image-downloader doctor --host https://example.test/gallery --json

# プロファイルのレイヤーを作り、各値を決めたYAMLレイヤーを確認する。
image-downloader config profile init comics
image-downloader config explain --profile comics --host example.test --json

# その操作だけのプラグイン設定を渡す。YAMLには保存しない。
image-downloader download https://example.test/gallery --plugin-config com.example.site='{"page_size": 50}'

# 画像本文を取得せず、各画像の要求を解決する。既定では
# 各実効URLだけを出力する。この署名付きURLの出力もローカルに保管する。
image-downloader inspect https://example.test/gallery --plugin com.example.site --json

# 認証やエンコーディングの診断では、生のHTTP要求情報を含める。
image-downloader inspect https://example.test/gallery --inspection-data http --json

# manifest・画像メタデータ・プラグインデータの生の値をすべて含める。保管・共有しない。
image-downloader inspect https://example.test/gallery --inspection-data all --json

# manifestだけを表示し、create_image_request()は呼ばない。
image-downloader inspect https://example.test/gallery --manifest-only --json

# 一致するプラグインを1つ選び、この操作だけ画像要求の開始を直列化する。
image-downloader download https://example.test/gallery --plugin com.example.site \
  --plugin-download-policy com.example.site='{"preserve_image_start_order": true}'

# このダウンロードだけ、プラグインが要求する変換形式を上書きする。
image-downloader download https://example.test/gallery --image-format ORIGINAL
```

プラグインを対話なしで変更する場合は`--yes`を追加します。`config init`では確認への効果はなく、この指定によって安全性が増すわけではありません。自動化する側では、成功JSONの入力先を標準出力だけとし、標準エラー出力は診断用として保持してください。

<a id="json-and-stream-contract"></a>

## JSONと出力ストリームの契約

<a id="cli-json"></a>
<a id="cli-success-json"></a>

download と workflow の download 結果に `additional_files` を追加する。要素はファイル ID、hook 段階、operation／invocation／試行 ID、章番号・画像 index、phase、status、安全な相対パスと error のみを持ち、raw bytes、HTTP response、request header、plugin 内部状態を含めない。取得・保存・読み込み・callback の結果は別々の項目である。追加ファイルだけの失敗は画像の件数、終了コード、workflow 再試行判断を変更しない。

全CLIのJSON出力は、本処理と終了処理を分けた次の外枠に統一します。成功・失敗にかかわらず、終了処理と必要な履歴訂正の完了後に標準出力へ1文書だけ出力します。`inspect`と`download --inspect-only`は、`--json`を省略した場合も同じ外枠を整形して出力します。引数・設定エラーも、JSON出力経路ではこの形式です。ヘルプはテキストのままです。

```json
{
  "operation": "download",
  "exit_code": 1,
  "execution": {
    "status": "success",
    "exit_code": 0,
    "result": {"saved": [], "skipped": [], "failures": [], "additional_files": []},
    "error": null
  },
  "shutdown": {
    "status": "failed",
    "exit_code": 1,
    "result": null,
    "error": {
      "code": "unexpected_runtime_error",
      "reason": "unexpected runtime failure",
      "exception": "UnknownError",
      "message": "an unexpected runtime failure occurred",
      "operation": "download"
    }
  },
  "notices": [],
  "notices_omitted_count": 0
}
```

`execution.result`は下表のコマンド別データ、`execution.error`は本処理の例外です。workflowの部分結果と例外は両方保持します。結果を返した部分失敗では`result`を保持し、例外がなければ`error=null`です。`execution.status`は終了コード0なら`success`、通常の非0（部分失敗5を含む）なら`failed`、キャンセル（129・130・143）なら`cancelled`です。

`shutdown.status`は`success`・`failed`・`cancelled`・`interrupted`・`not_required`・`not_started`です。`not_required`は終了対象なし、`not_started`は初期化失敗などでCLI所有リソースの終了処理に未到達、`interrupted`は本処理の主原因がある場合の二次的な重大例外を表します。この3値では終了側の`exit_code=null`です。キャンセルは開始済み処理の回収後に130（SIGTERMは143、SIGHUPは129）で表し、キャンセル・重大例外の本文はJSON化しません。構築途中の巻き戻しは初期化を含む本処理の責務です。

本処理が成功しても終了処理が失敗すれば、全体の`exit_code`は終了失敗に対応します。本処理で送出された例外・キャンセルがある場合はそちらを優先し、終了側も別途記録します。終了失敗と終了待機中のキャンセルでは終了失敗が優先です。主原因が`KeyboardInterrupt`／`SystemExit`ならJSONを出力せず、既存の中断・終了動作を維持します。logger終了の通常例外は安全なwarningとnoticeに留め、終了失敗には数えません。

通常workflowの`shutdown.result`には、最終的な`history_saved`・`history_warning`・`workflow_log`を格納します。専用ログの整理案内がある場合は `workflow_log_warning` も返します。本処理側の同名項目は本処理終了時点の値です。終了失敗を`execution.result.stop_error`へ書き込まず、別の結果で履歴・進捗ログを全体の終了コードへ訂正します。整理案内は対象ごとに1回を標準エラーへ出力します。

JSON形式は以前の最上位データから変更されています。利用側は`.saved`を`.execution.result.saved`、`.healthy`を`.execution.result.healthy`へ変更し、`.execution.error`と`.shutdown.error`を両方確認してください。旧形式へ切り替えるオプションはありません。終了処理が長引けば最終結果の表示も待機します。

エラーの`message`には、コアが把握している具体的な原因を表示する。分類用の`code`・`reason`と終了コードは維持し、機械判定にmessageの完全一致を使わない。`details.kind`と公開可能な引数、設定元・field・行列、関連診断を必要に応じて付ける。通常表示にも具体文と補足3項目までを表示し、省略件数を示す。downloadのfailures、workflowのattempt/round/stop、dry-run、inspect、state、verifyも同じ診断規則を使う。

JSONの最上位には`notices`と`notices_omitted_count`も含める。noticeはログ・通知・observer・履歴保存等の補助処理の失敗であり、主処理の成否を変更しない。各項目は安全な`diagnostic`、描画した`message`、同一内容の発生`count`を持つ。実行ごとに異なる内容100件までを保持し、通常warningは同一内容を一度表示する。ログ・通知・progress logへCLI診断全体を転載することはない。

起動入口は必須依存のimport失敗も捕捉し、既知のパッケージ不足を安全な固定文で説明する。プラグインや外部ライブラリの任意の例外本文は公開しない。最終出力に失敗した場合、同じstdoutへJSONを書き直さない。既存の失敗終了コードを維持し、成功後の出力失敗は1とする。起動境界自体が実行不能な破損、強制終了、出力先双方の故障には最終表示を保証しない。

downloadの章ログは標準出力に出さず、人間向けのエラー診断は標準エラー出力へ送ります。JSON形式のdownloadでは、プラグインのPythonの`print()`も標準エラー出力へ転送します。OSの標準出力ファイル記述子へ直接書き込むネイティブコードは、この制御の対象外です。

| コマンド | `execution.result`のオブジェクト |
| --- | --- |
| download | `{"saved": string[], "skipped": string[], "failures": ImageFailureJson[], "additional_files": AdditionalFileOutcomeJson[]}` |
| download `--refresh-update-snapshot` | `{"updated_urls": string[], "removed": integer}` |
| inspect / download `--inspect-only` | `source_url`, `plugin_id`, `inspection_data: "url"|"http"|"all"`, `request_resolution: "resolved"|"manifest_only"`, `manifest`, `image_requests` |
| config path | `user_config`, `user_config_exists`, `package_baseline`, `default_data_root`, `default_plugin_root` |
| config explain | `source`, `main_config_kind`, `main_config`, `config_root`, `selected_profile`, `target_host`, `layers`, `effective`, `origins`, `runtime_overrides` |
| config init | `{"created_config": string}` |
| config profile init | `{"main_config": string, "created_main_config": boolean, "profile_config": string}` |
| cookieの各操作 | `{"operation":"cookie", "action":"export"|"import"|"browser-import", "target":string}` |
| plugin list | `plugin_root`, `plugins`, `diagnostics`, `catalog_warning`, `verification_policy`, `plugin_code_executed` |
| plugin install/trust/revoke | 通常のpinまたはcontent pinの `CatalogEntryJson`。未署名installは`id, version, approved: false` |
| plugin uninstall | `id`, `removed_directory`, `removed_catalog_entry`。履歴削除は`--forget-trust`時だけ |
| doctor | `healthy`, `application`, `library`, `plugin_root`, `verification`, `configuration`, `paths`, `loaded_plugins`, `plugins` |

`ImageFailureJson`は、`kind`（`fetch|process|save`）、`exception`、`message`、`code`、`reason`、`output_path`、`response_url`、`http_status`、`transport`を持ちます。コア診断がある場合は`details`も持ちます。画像単位で該当しないフィールドは`null`です。saved・skippedのパスは絶対パス文字列です。失敗の`output_path`が設定済みのダウンロードルート内に由来する場合は、安全な相対パスとして表示し、ホストの絶対パスは出しません。`null`の場合もあります。

`CatalogEntryJson`は[カタログ仕様](plugin-package.md#plugin-catalog)のsigned/content pinを返します。`selection_priority`はありません。`diagnostics[]`は`{name, source, loaded, detail, warning}`と、必要に応じて安全な`details`を持ちます。`loaded`は静的な受理状態で、コードのimportを意味しません。`verification_policy`は`mode, source, skipped, revocation_checked`を持ち、`plugin_code_executed`はfalseです。

<a id="cli-doctor-json"></a>

`doctor`の`execution.result`構造は固定で、`healthy: bool`、`application: {version: string, root_directory: string}`、`library: {version: string, root_directory: string}`、`plugin_root: string`、`verification: string`、`configuration: object`、`paths: {name: string}`、`loaded_plugins: object[]`、`plugins: PluginDiagnosticJson[]`を持ちます。

`configuration`は、`config_file: string|null`、`source: string`、`main_config_kind: string`、`config_root: string`、`selected_profile: string`、`target_host: string|null`、`target_has_url_path: bool`、`effective: object`、`runtime: object`、`selection: object[]`、`layers: object[]`、`origins: {dotted_key: source_label}`を正確に持ちます。`effective`は専用の固定doctorスキーマではなく、[設定スキーマ](configuration.md#config-schema)の動的なマッピングに従います。`runtime`は`application_overrides: object`、`plugin_overrides: object`、`fallback_generic: "auto"|"enabled"|"disabled"`、`plugin_verification_override: string|null`です。`layers[]`の各要素は`{role: string, path: string|null, status: string}`です。`selection[]`は`id`・`matcher`・`matched`などを含む実行時の選択診断であり、カタログ項目ではありません。

`loaded_plugins[]`は`id, kind, publisher, version, api_version, source, enabled, status, matches, capabilities, entry, config_file, key_id, manifest_digest, file_tree_sha256, verification, catalog, endpoints, author_defaults, effective_config`を持ちます。旧`match_priority`は表示・選択に使用しません。`status`は静的検証の状態、`matches`は`not-executed`です。`verification`は`builtin`・`verified`・`bypassed`で、bypassを署名検証成功として表示しません。catalog要約は`approval_type, revoked, key_id, manifest_digest, file_tree_sha256`です。最小manifestの省略情報とcatalog未使用はnullになり、`capabilities`は空配列になります。設定と診断は従来どおり秘匿化します。

耐量子署名形式のプラグインには `signature_profile` と `file_tree_sha512` が加わり、`key_id` は鍵セット指紋、`file_tree_sha256` はnullになります。catalog要約にも、承認済みの耐量子プロファイルとSHA-512のツリーダイジェストを表示します。

検査JSONの`inspection_data`は`url`・`http`・`all`のいずれかです。既定の`url`はmanifestの件数概要と、各要求の1始まりの`chapter_position`・`image_position`・`status`・AuthFlowとクエリとCookie jarの合成後の`effective_url`だけを含めます。実効要求の構築に失敗した場合はURLを推測しません。`http`は、返された完全な`RequestSpec`（`url`、`method`、`headers`、`cookies`、`referer`、`query`、`form`、`json`、`auth`、`retry_non_idempotent`）と`effective_request`（method、完全URL、順序・重複を保つヘッダー、実送信Cookie、Base64本文とバイト数）を追加します。`all`は、locator、referer、画像ヘッダー、保存設定、`original_filename`、メタデータを含む完全なmanifest・画像情報と、秘匿化前の`plugin_data`を追加します。作品・章・画像の構造化`plugin_data`は非空の階層だけ追加し、既存の空データでは項目を増やしません。`failed`と`partially_resolved`は、安定した`failure.code`・`failure.reason`・`failure.exception`・`failure.phase`に加え、安全な具体文の`failure.message`と任意の`failure.details`を持ちます。後者の元の要求データは`http`・`all`だけで表示します。

`url`にも署名付きURLのクエリが含まれる場合があります。`http`と`all`は通常の出力安全性の例外であり、秘匿化前の認証情報、Cookie、本文、署名付きURLなどの秘密情報を含み得ます。Base64は本文を保護しません。検査の標準出力・標準エラー出力を、ログ、CI成果物、遠隔計測、共有端末、問い合わせ、第三者へ送らないでください。検査の生データは`execution.result`だけに保持し、終了側や履歴へコピーしません。通常のダウンロード・更新出力と処理済みのJSONエラーは無害化します。`execution.error`・`shutdown.error`には`operation`・`exception`・`code`・`reason`・`message`が必須で、`response_url`・`http_status`・`output_path`・`stage`・`transport`は判明している場合だけ含めます。画像失敗には`image_url`も含める場合がありますが、これは安全に表示したmanifestのlocatorで、必ずしもHTTP URLではありません。通常の成功・失敗出力には、URLクエリ・フラグメントの秘密値、Cookie内容、パスフレーズ、ブラウザー記録、認証情報の参照元の生の値を出しません。

`--inspection-data`が変更するのは**標準出力に表示する項目だけ**です。`--manifest-only`を除き、 `url`、`http`、`all` は同じ manifest、`create_image_request()`、`AuthFlow.apply()`、effective request build を実行し、library result には effective request を組み立てられた各画像の raw preview（encoded body を含む）を保持する。したがって `url` は表示の露出を減らすが、request 解決の時間、plugin hook の補助 HTTP、サーバー側副作用、process 内の一時メモリを減らさない。現在は request 解決する画像数、chapter/image 範囲、preview body サイズの CLI 上限を提供しない。大きな manifest または大きな form/JSON body では `--manifest-only` を使うか、site plugin が manifest を有限の operation に分割する。`http`／`all` の Base64 body は元の byte 列より約 33% 大きい stdout を生成し得る。

inspection は registry-only の `doctor` とは異なり、sinkless な runtime を構築して profile cookie snapshot と HTTP gateway を初期化する。通常の output/state/log/notification は実行しないが、設定・plugin verification・filesystem path・cookie store の読取り／lock といったローカル初期化には依存する。matcher 候補だけを副作用最小で確認したいときは `doctor --host URL --json` を使う。

<a id="cli-errors"></a>
<a id="workflow-state-cli"></a>
## Workflow状態表示・履歴・整理

```text
image-downloader state workflow
image-downloader state workflow list
image-downloader state workflow show URL [--plugin ID]
image-downloader state workflow history [URL] [--plugin ID] [--limit N]
image-downloader state workflow run RUN_ID
image-downloader state workflow prune [--dry-run]
image-downloader state workflow prune-logs (--run-id RUN_ID | --before ISO_DATETIME) [--dry-run]
image-downloader state workflow targets [TARGET_URL | --url-regex PATTERN | --all-matching-targets] [options]
image-downloader state workflow set (TARGET_URL | --url-regex PATTERN | --all-matching-targets) --status STATUS [options]
image-downloader state workflow reset (TARGET_URL | --url-regex PATTERN | --all-matching-targets) [options]
```

`--config`、`--profile`、`--data-root`、`--json`はコマンド前後で指定できる。`--limit`はhistory専用の正の整数で、既定20件。`--plugin`はlist/show/history/targets/set/resetで保存済みplugin IDを絞り込む。`--query-targets-from-workflow-url`を指定した場合は更新確認プラグインを選択する。同じURLが複数pluginに属すると、指定なしではそれぞれ表示する。ダウンロード・再試行・inspection・Cookie操作・出力設定などの実行オプションは拒否する。`--dry-run`は通常workflowと`state workflow prune/prune-logs/set/reset`で受理する。

`prune-logs` は選んだプロファイルの `logs/workflow` 直下から、指定した実行の全周回の取得予定 JSON、逐次 JSONL、逐次 `.log` を整理する。ログ本文は読み取らない。`--run-id` は標準表記の UUID、`--before` はタイムゾーン付き ISO 8601 日時を指定する。日時指定は、ファイル名にある UTC 開始日時が指定時刻より前の実行を選ぶ。同じ設定とデータルートを使ってから、以下のように候補を確認できる。

```powershell
image-downloader state workflow prune-logs --profile default --before 2026-12-01T00:00:00+09:00 --dry-run
```

`--dry-run` は候補のファイル名・RUN_ID・件数・取得できた容量を表示する。`--json` では `prune_logs` にプロファイル名、`busy`、ファイル単位の結果と容量を返す。同一プロファイルで workflow の記録または別の整理が進行中なら、削除せず終了コード1を返す。一部の削除に失敗した場合も終了コード1で、同じ条件で再実行すると残ったファイルを確認できる。対象がなければ終了コード0。旧バージョンの workflow は整理用ロックを使わないため、同じプロファイルでは終了後に整理する。

`targets/set/reset`で`--query-targets-from-workflow-url`を指定すると、`--plugin-root PATH`と`--plugin-verification-override MODE`もコマンド前後で指定できる。両方ともその実行のプラグイン探索・検証に適用し、設定には保存しない。問い合わせ指定なしでこれらや`--candidate-scope`を明示すると、設定読み込み・確認入力の前に`argument_error`（終了コード2）になる。list/show/history/run/pruneでも両プラグインオプションは拒否する。

```powershell
py -m image_downloader --plugin-root C:\plugin_devs --plugin-verification-override bypass-all state workflow targets --query-targets-from-workflow-url "https://example.test/feed"
```

問い合わせ指定のない操作ではネットワーク通信・プラグイン読込み・Cookie読込みを行わない。保存済み状態は操作のたびに読み直すため、別プロセスの更新を反映するための追加指定は不要。設定の初期保存/rewrite・ファイルログ・通知は行わない。ロックファイルと親ディレクトリの作成は許容する。状態や履歴の表示は保存された情報を参照し、実行中判定や成果物検証は行わない。

現在状態は候補のURL、content ID、revision、`status`、互換表示用の完了フラグ、チェック日時と集計を持つ。`pending`は失敗・部分成功を含む未完了を表し、詳細は実行履歴で確認する。過去結果は別欄で表示し、過去の成功は現在の完了を保証しない。feedはplugin IDとSHA-256キーで識別する。履歴があれば伏字済み更新元URLを表示するが、既存の完了状態だけからURLを復元・推測しない。

listはfeedの概要、showは現在候補と最新実行の詳細を別欄で表示する。現在状態が未作成なら`current state: not available`と表示し、存在する空一覧の`candidates=0`と区別する。historyは実行ごとの概要、runはURL別結果・試行・周回・停止原因を整形して表示する。通常表示では辞書やJSONをそのまま出力しない。古い履歴の`plugin_error`から原因を推測せず、保存されたコードと安全な理由を表示する。

`workflow-history.json`はschema_version 2で具体的な診断を保存する。旧形式1も読めるが、読取りでは移行せず、次回の保存時に原子的に2へ更新する。旧プログラムから新形式を読む互換性は保証しない。未知の診断や過去の自由文は直接表示せず、既知の分類へ戻す。記録されなかった過去の詳細は復元しない。

`state workflow list`に表示する実行結果は各feedの最新1件のみであり、過去の履歴を削除したことを意味しない。通常表示にもこの制限と履歴確認コマンドを案内する。過去の保存履歴は`py -m image_downloader state workflow history`で全feed分、`py -m image_downloader state workflow history URL`で特定URL分を確認する。既定は新しい順に20件で、`--limit N`で表示件数を変更できる。

通常表示のlist/historyにも初回周回の候補数・選択URL数と取得／対象0件の理由を簡潔に表示し、show/runでは別行で詳しく表示する。説明は通常workflowと共通で、現在状態から過去の理由を推測せず、保存済みの初回周回・scope・差分・確定できる選択理由のみを使う。初回実行かどうかは記録されていない。再試行で選択理由が混ざった場合、復元できない初回理由は断定しない。既存履歴の書換えやJSON項目の追加は行わない。

JSONは`operation="state"`、`resource="workflow"`、`action`を持つ一文書。list/showは`workflows`、historyは`runs`、runは`run`、pruneは`prune`、targetsは`targets`、set/resetは`changes`と`summary`を返す。pruneは削除予定RUN_ID、期限切れ件数、UTF-8ファイルサイズの整理前後、上限超過の有無を返す。URL・エラー・パスは既存の伏字処理を適用する。

list/showの各feedには`state_available`を追加する。falseでも互換性のため`checked_at=null`、空の`items`、0件の`summary`は維持する。この0件は「保存済みの空一覧」を意味しない。

表示・整理の成功は0（過去の失敗を表示しても0）、明示したURL/RUN_IDが存在しない場合は1、設定不正は2、保存情報の破損・ロック・I/O失敗は1、キャンセルは130。空の一覧・履歴一覧は正常終了する。通常workflowの`execution.result`には`run_id`、`history_saved`、`history_warning`を含める。終了後の履歴保存状態は`shutdown.result`を参照する。履歴保存失敗は警告し、元のworkflow終了コードを変更しない。


### 対象URLの状態確認・変更・リセット

`targets/set/reset`はRUN_IDに依存せず、workflowがdownloadへ渡す対象URLを操作する。
URL単位の完全一致、`--url-regex PATTERN`、`--all-matching-targets`は排他的。
`targets`はURL条件を省略すると全件表示し、`set/reset`ではいずれかのURL条件が必須。
正規表現は原文URL全体への大文字小文字を区別するPython `re.search`で評価する。
`--filter-workflow-url WORKFLOW_INPUT_URL`、`--plugin ID`、`--from-status STATUS`をAND条件で追加できる。
同じURLの条件に一致する登録を、複数フィード・プラグインにわたって操作する。

`WORKFLOW_INPUT_URL`は通常の`workflow URL`に指定する入力URLで、原文の完全一致で登録を絞り込む。
位置引数`TARGET_URL`と`--url-regex`は、プラグインが返すダウンロード対象URLに作用する。
入力URLと対象URLが同じ文字列になる場合もあるが、指定の役割は変わらない。
絞り込み・問い合わせの両オプションを省略した場合は、保存済み登録を対象にする。

状態は`completed`（完了）、`pending`（未処理・未完了）、`cancelled`（キャンセル）。
`set --status STATUS`で変更し、`reset`は`set --status pending`と同じ。
通常workflowの成功はcompleted、失敗・部分成功・時間切れはpending、処理中URLの利用者キャンセルはcancelledになる。
completedのURLと未着手URLは、他URLのキャンセルで変更しない。
updated実行ではpendingとcancelledが再び対象になる。完了後もURL・revisionの変更時は対象へ戻り、
`--candidate-scope all`は完了済みも取得する。reset後の保存には既存ファイル方針を適用する。

実変更のあるURLごとに、伏字済みURL、変更前後、プラグイン、フィードキー、登録件数をstderrへ表示する。
確認入力はstdinから`yes`（このURLを承認）、`no`（このURLをスキップ）、
`all-yes`（このURLと残りを承認）、`all-no`（このURLと残りをスキップ）で回答する。
空入力や不正入力は再入力を求める。全回答を集めた後、承認分を一括保存する。
all-noより前に承認した分は保存する。EOF・Ctrl+Cで入力を中断すると全件未保存で130。
同一URLは一度だけ確認し、変更不要の登録は確認しない。`--yes`による確認省略は受理しない。
`--dry-run`は予定だけを表示し、確認入力と保存を行わない。

`--query-targets-from-workflow-url WORKFLOW_INPUT_URL`は、入力URLを使ってプラグインの更新確認を実行する。
認証・通信処理が起こり得るが、画像取得は行わない。問い合わせ先の入力URLに属する候補だけを対象とし、
`--filter-workflow-url`との併用はできない。通常の`workflow URL`の構文・動作は変わらない。
`--candidate-scope updated|all`は問い合わせ時だけ指定でき、既定updated。
`updated`は新規・変更・未完了の対象URLを選び、`all`はプラグインが返す全候補を選ぶ。
`--all-matching-targets`はURL条件の全件指定で、scopeを変更しない。全候補を操作する場合は`--candidate-scope all --all-matching-targets`を使う。
set/resetでは問い合わせ指定だけで全件変更にはならず、TARGET_URL・正規表現・--all-matching-targetsのいずれかが必要。
targetsやdry-runは保存せず、set/resetは承認URLだけを登録・更新する。
問い合わせ後に表示するpendingには、新規URLやrevision変更による今回の判定を含む。この表示だけでは保存状態は変わらない。
拒否したURL、新規候補、削除候補を自動同期せず、候補全体の同期は次回通常workflowに任せる。
画像・更新履歴・Cookie・実行履歴・ログは保存せず、通常plannerの独立セッションと後始末を使う。
更新確認・後始末に失敗した場合は変更確認と保存に進まない。

確認中はロックを保持しない。保存時にフィードロックを固定順で取得し、
対象集合・状態・revisionを再確認する。計画に関係する状態が変わった場合は全件未変更で1となり、
再実行と再確認が必要。承認はそのコマンドで提示した計画だけに適用する。

JSONのchangesは安全なbefore/afterとdecision（approved/skipped/unchanged/preview/cancelled）を持つ。
summaryはmatched_urls、matched_records、planned_records、approved_urls、approved_records、
skipped_urls、skipped_records、unchanged_records、changed_records、dry_runを返す。
成功・変更不要・全件拒否は0、変更対象なし・競合・保存失敗は1、引数不正は2、入力中断は130。
空のtargetsは0。問い合わせの認証・プラグイン失敗は既存の例外別終了コードを使う。

`workflow.json`のschema_versionは1のまま、レコードのcompletedをstatusへ置き換えた。
旧形式の自動変換はなく、旧形式を読み込むと再作成を案内するエラーになる。
既存ファイルを自動削除せず、表示用JSONのcompletedはstatusから算出して維持する。
状態や履歴が破損した場合の原本退避・バックアップ復元・再作成については
[ワークフロー状態・履歴が破損したときの復旧](../how-to/faq.md#workflow-state-recovery)を参照する。

```powershell
image-downloader state workflow targets "https://example.test/work/123"
image-downloader state workflow set "https://example.test/work/123" --status completed
image-downloader state workflow set --url-regex '/work/2026/' --from-status pending --status completed
image-downloader state workflow targets --filter-workflow-url "https://example.test/feed"
image-downloader state workflow targets --query-targets-from-workflow-url "https://example.test/feed"
image-downloader state workflow reset --filter-workflow-url "https://example.test/feed" --all-matching-targets
image-downloader state workflow set --query-targets-from-workflow-url "https://example.test/feed" --all-matching-targets --status completed --dry-run
```

## 保存済みログとworkflow成果物の検証

```powershell
image-downloader verify logs "C:\Downloads"
image-downloader verify logs "C:\Data\logs\debug.log" --json
image-downloader state workflow history --json
image-downloader verify workflow RUN_ID --source-dir "C:\Downloads" --json
```

`inspect --inspection-data all` のmanifestと各chapterには、指定された場合だけ
`published_at`・`publication_date` をサイト表記の文字列として含めます。空でない `log_fields` も
文字列mappingとして含め、未指定の日時と空の `log_fields` は省略します。

`verify logs` は絶対パスを必須とし、フォルダー以下の `log.log` を再帰検査する。
単一ファイル指定は `log.log` または `debug.log`。章ログの `error:` / `error=`、
debugログの失敗イベント・`error=`・Python ERROR/CRITICALを構文として検出し、
タイトル・URL・detail中の単語 error、通常の再試行、WARNINGはエラーとしない。
全追記履歴を対象とし、後の成功で過去のエラーを消さない。件数はログ記録数であり、
同じ失敗の複数記録は統合しない。章ログは各ヘッダー区間の終了行 `done` も確認する。
`done` 自体は取得成功を意味しない。`--json` とヘルプ以外のオプションは拒否する。

ログの物理行は1行あたり65,536バイト（64 KiB、BOMと改行を含む）まで検査する。
上限を超える行は `log_line_too_long` として行番号を報告し、内容を破棄して次の行から検査を続ける。
ヘッダー内の場合はヘッダーの異常も報告することがある。`verify workflow` の章ログ検査にも同じ上限を適用する。

`verify workflow` は標準UUID形式のRUN_IDと `--source-dir` を必須とする。
指定した実行の全周回の選択URLの和集合を検証し、最後に選択された周回以降の
最終試行が成功し、期待画像件数が1以上で、全画像の保存・スキップ記録に対応する
通常ファイルが存在して非空なら合格とする。全件スキップは `existing_files`、
新規保存を含む場合は `acquired` と表示する。未試行・部分成功・失敗・期待画像0件・
欠損・空ファイルは `not_acquired`。途中で候補から削除されたURLも除外しない。
`--config`、`--profile`、`--data-root`、`--json` はコマンド前後で指定できる。
更新確認済みで選択0件なら「取得対象なし」と表示する。更新確認が成立していない場合や
中断・タイムアウトは問題として報告し、残ったファイル記録も検査する。

workflow検証は出力ルート以下の全章ログも検査する。URL別取得確認とログ結果は
別欄であり、別実行の過去エラーも総合判定に影響する。
ログ未検出・空・形式不明・未完了区間・不正UTF-8・行の上限超過・読取り失敗、危険なパス・リンク・
Windows reparse point、検査中の変更は `indeterminate`。旧履歴、履歴未保存・削除済み、
照合記録不足も判定不能となる。旧履歴の状態と保存・スキップ件数は参考情報として表示する。

今後のworkflow履歴は任意の `verification` フィールド（内部version=1）に、
周回別選択URLキー、URL別最終試行・期待画像件数、保存/スキップ種別と安全な相対パス、
記録の取得可否を残す。URLキーは伏字前URLのSHA-256で、表示が同じになるURLも区別する。
ルート外・危険なパスや伏字処理で変わるパスは照合可能な記録として保存しない。
旧履歴の読取りと既存の保持期限・容量制限は維持し、自動移行しない。

JSONの `execution.result` は `operation="verify"`、`resource="logs|workflow|artifacts"`、`status` を持つ。
`verify logs` と `verify workflow` は `logs`、workflow検証はさらに `run_id` と `workflow` を持つ。
`verify artifacts` は `run_id` と `artifacts` を返し、画像検査を追加した workflow にも `artifacts` が含まれる。
`logs` はファイル別 `errors` / `indeterminate` と集計、
`workflow` はURL別結果・保存/スキップ件数・問題一覧と集計を返す。
総合statusは `passed|failed|indeterminate`。終了コードは0=指定範囲で合格（[対象0件の場合](#保存画像の内容照合)を含む）、1=エラー記録・未取得・画像の不一致、
2=引数/設定不正、5=判定不能、130=中断。既知の問題と判定不能が併存する場合は5を優先し、両方を表示する。

いずれの検証も通信・プラグイン実行・再取得・成果物変更・設定生成/書換えを行わない。
`verify logs` は保存済みログだけを読む。追加の画像検査を指定しない `verify workflow` は
履歴の読取り用ロックと親ディレクトリを作成し得る。これらの検査では保存後のバイト変更や
画像のデコード可否を調べない。ログ出力失敗で記録されなかったエラーも検出できない。

`verify artifacts` と画像検査を追加した `verify workflow` は、[保存画像の内容照合](#保存画像の内容照合)を行う。
プロファイルの状態ディレクトリ配下に `verification/` と実行 ID ごとのロックを作成し得る。
再開や予算指定では進捗を保存・更新し、`--decode unverified` ではデコード実績をキャッシュし得る。
ハッシュの一致は保存時の記録との一致を示す。配信元の現在の内容との一致までは保証しない。

## 資格情報と保管庫の管理

`credential plugin set/list/delete`と`credential smtp set/list/delete`は`--config`・`--data-root`・`--profile`を共通で受け付けます。
setは非表示対話入力または`--stdin`、deleteは確認または`--yes`を使います。
`vault init/status/backup/restore/rotate-key`はデータルート全体を扱い、`--profile`は受け付けません。
backup/restoreはパス引数と任意の`--passphrase-stdin`、rotate-keyは任意の`--resume`を受け付けます。
いずれも`--json`に対応し、通常のexecution.resultへ状態・識別情報・操作結果だけを返します。秘密を表示するCLIはありません。
詳しい構文、サイズ制限、状態と再開方法は[資格情報保管庫](credential-vault.md)を参照してください。

## 認証アクセスの実行時上書き

`--auth-binding-replace`と`--auth-policy-patch`（それぞれ`-file`形式あり）はdownload・inspect・workflowで実行時だけ認証設定を上書きします。前者は指定bindingの完全置換・削除、後者は選択結果の許可・保存方針の限定変更です。設定には保存しません。`--yes`はログイン許可に使いません。[設定と承認・非保存の契約](../how-to/auth-access-and-ephemeral-sessions.md)。


## 設定形式v2の追加コマンド

`config validate --config ABSOLUTE_PATH`は全利用者レイヤーを読み取り専用で検証します。
`config migrate --config OLD_APP --destination NEW_DIRECTORY`は無書き込みで検査し、`--apply`で出力します。
`--auth-binding-replace`、`--auth-binding-replace-file`はbindingの全置換・削除、
`--auth-policy-patch`、`--auth-policy-patch-file`は選択した認証方針の限定変更です。
ファイルはJSONのみで、`plugin_id`とそれぞれ`bindings`または`patch`を持つオブジェクトです。
旧`--plugin-auth-access`はCLIでは廃止しました。Python APIの互換入力は維持しています。
[形式・順序・利用例](../how-to/configuration-v2-migration.md#一回限りの上書き)を参照してください。
## 保存画像の内容照合

通常のダウンロードと workflow は、既定で新規に保存した画像の最終バイト数と SHA-256 を出力ルート直下の `image-verification/<実行ID>/` に記録します。単独取得の実行IDは標準エラー、JSONでは `artifact_run_id` に出ます。workflow は履歴の実行IDを使います。出力先を移すときはこのディレクトリも一緒に移します。旧版の画像から保存当時の基準を復元することはできません。

以下の PowerShell 例では `$run` に取得時のUUID、`$root` にその回の絶対出力ルートを設定します。

```powershell
# 画像だけを照合。ファイル名は出力ルートからの相対パス
image-downloader verify artifacts $root --run-id $run --file "chapter01/0001.jpeg"

# PNGとJPEGのうち2 MiB以上だけを照合。最終データが未検査の画像だけ全フレームを展開
image-downloader verify artifacts $root --run-id $run --include "*.png" --include "*.jpeg" --min-bytes 2097152 --decode unverified --json

# 30分または50 GiBを目安に中断。同じコマンドで続きを検査
image-downloader verify artifacts $root --run-id $run --resume --max-seconds 1800 --max-read-bytes 53687091200 --json

# 章ログと取得履歴も確認。追加オプションなしの場合は従来の検査を行う
image-downloader verify workflow $run --source-dir $root --level hash --decode unverified
```

**検査範囲**。verify artifacts は実行別の記録だけから選択し、章ログの探索と共有履歴の解析を省きます。verify workflow に検査条件を加えた場合、条件は追加の画像検査に適用され、取得結果と章ログは従来の範囲を検査します。保存時に除外した画像、既存ファイルのスキップ、旧履歴などで照合基準がない場合、ハッシュの一致は判定不能です。

**検査の深さ**。--level presence は存在と非空、size は保存時サイズとの一致、hash はさらにSHA-256の一致を検査します。verify artifacts の既定は hash です。--decode unverified がハッシュ照合時の既定です。off で展開を省略します。unverified は最終出力の検査実績がない画像、all は一致した全画像を展開します。デコードは hash と組み合わせます。サイズ不一致ならハッシュを、ハッシュ不一致ならデコードを省きます。--changed-size はサイズが変わっていない画像を読み飛ばすため、同じサイズの破損は検出できません。

**選択条件**。--include と --exclude は繰り返し指定できます。出力相対パスまたはファイル名のパターンを指定し、除外を優先します。--min-bytes / --max-bytes、--min-width / --max-width、--min-height / --max-height、--min-frames / --max-frames は保存時に記録した値で判定し、境界を含みます。--reencoded yes|no と --decoded yes|no は本体の最終再エンコードと保存前の検査実績で絞ります。必要なメタデータが記録されていなければ判定不能です。

**終了と再開**。指定範囲の合格は0、不一致は1、中断・判定不能は5です。明示した --file が台帳にない場合は5、記録された画像が欠けていれば1です。時間と画像の読み込み量はファイル間で判定するため、処理中の1枚分まで超過し得ます。実行ID、出力先、検証条件、プロファイルを保ち、--resume を付けて再実行します。予算は変更可能です。途中結果の incomplete と残件数、検出済みの不一致を確認してください。検査中に既に検査済みの画像を編集した場合は --resume を外して先頭から確認します。

**対象が0件のとき**。`verify artifacts` で絞り込み条件に一致する画像がない場合は、終了コード0で `passed` になります。`--json` の `execution.result.artifacts.summary` は `no_matches=1`、`checked=0` です。1件以上の検査を求める場合は合格と件数の両方を確認してください。台帳にないファイルを `--file` で指定した場合もこの2つの値は同じですが、終了コードは5で `unknown=1` になります。台帳を読めないときは集計が空になるため、`artifacts.status` と `artifacts.issues` を確認してください。

検査記録は通常のデータ破損を検出するためのものです。画像と検査記録を一緒にバックアップしてください。
