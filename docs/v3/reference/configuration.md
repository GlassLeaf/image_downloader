<a id="configuration-reference"></a>

# 設定リファレンス

<a id="config-layers"></a>

workflowの逐次ログを制御する設定は次のとおり。

```yaml
workflow_logging:
  progress_enabled: true
```

`workflow_logging.progress_enabled`は厳密なbool、既定true。CLIの`--workflow-progress-log enabled|disabled`と
APIの`workflow_progress_log`が上書きする。falseでも周回ごとの実行予定ファイルは必須。
保存先はprofileの`logs/workflow`で成果物の`--output-dir`に依存しない。
自動削除は行わない。通常 workflow の終了時に、`workflow_history` の設定値を使って専用ログの整理を案内する場合がある。
[記録内容・注意点](logging.md#workflow-execution-files)を参照する。

`AppConfig` / `validate_config` への直接入力では unknown field を拒否する。
この文書は設定値と実行時モデルの正本です。ユーザー設定は形式v2へ分離しました。
メインに整数`config_version: 2`と`config_format: auth-targets`が必須で、通常実行は旧形式を受理しません。
[配置・認証設定・移行手順](../how-to/configuration-v2-migration.md)を参照してください。
一般設定は`app.yaml`、`enabled/config/download_policy`は`plugin-settings/<id>.yaml`、
接続・資格情報セット・三権限・認証bindingも`plugin-settings/<id>.yaml`へ、共有target・認証変数だけを`auth.yaml`へ記述します。作者の認証実装・既定方針・endpoint宣言は従来どおりです。
コメント付き雛形は[config-template.yaml](../../../src/image_downloader/config-template.yaml)、
[auth-template.yaml](../../../src/image_downloader/auth-template.yaml)、
[plugin-settings-template.yaml](../../../src/image_downloader/plugin-settings-template.yaml)です。
未知・廃止キー、誤配置、同一マッピング内の明示キーの重複はエラーです。
任意のプラグイン固有`config`キー、アンカーと通常の`<<`マージは利用できます。

ユーザーファイルには`plugin-settings/<id>.yaml`の`selection.origins/host_groups`もあります。
選択は`${selection.host_groups.<name>}`、endpointは`${connections.host_groups.<name>}`、
認証bindingは`${auth_host_groups.<name>}`を参照します。三用途は独立し、別用途から補完しません。
`auth.yaml`の認証用一覧はトップレベルの`auth_host_groups`です。
[完全な設定例・管理コマンド](../how-to/plugin-configuration.md)と
[手動移行](../how-to/plugin-configuration-migration.md)を参照してください。
以下の`plugin_settings`・`auth_access`等の表は公開Pythonモデルの形式です。
Python APIと作者YAMLでは従来の`${host_groups.*}`を維持し、ファイル用の新名称を直接渡しません。

<a id="config-discovery"></a>

`DEFAULT_CONFIG` は全 field にこの文書の default を持つ immutable `AppConfig` である。`ConfigurationLayer(role: str, path: Path | None, status: LayerStatus)` は一つの採用/未採用 layer、`ResolvedApplicationConfig(config, main_config_path, config_root, source, selected_profile, layers, origins)` は解決結果である。`source` は `defaults|user|explicit`、`origins` は effective dotted key から source label への read-only mapping である。

<a id="layers-origins-and-mutation"></a>

## 新しい構成API

`load_runtime_configuration()`は不変のRuntimeConfigurationを返します。AppConfigの実効値に加えて認証権限・配置・出典を所有し、
`apply_runtime_overrides()`が共通設定と新形式の認証上書きを分離し、`compose_runtime()`が構成全体を受け取ります。
通常CLIはこちらを使います。旧load_application_config/resolve_application_config・RuntimeComposer(AppConfig)は旧Python経路だけに維持し、
新形式を旧読込APIへ渡すと新APIの案内付きエラーです。既存Requestの旧認証上書きも新経路では拒否します。
新形式の詳細な受理キー・レイヤー制約・三権限・状態分離は[現行ファイル形式](../how-to/plugin-configuration.md)を参照してください。
以下のモデル表のauth_access/mode/sites/secretsは旧Python API用で、ファイルへそのまま書きません。

## 設定レイヤー・由来・書き換え

明示 `--config` がなければ CLI は CWD の `app.yaml` を読まない。platform user config がなければ bundled baseline と platform default root を使う。低い方から高い方への merge 順は次のとおりである。

1. `AppConfig`の既定値
2. 同梱の不変な基準設定
3. メインの`app.yaml`
4. `profiles/<profile>/app.yaml`
5. `sites/global/app.yaml`
6. プロファイル内のサイト共通レイヤー
7. 登録可能ドメインから完全なホスト名まで、各ホストの共通・プロファイル内サイトレイヤーを交互に適用
8. CLIの初期設定・アプリケーション実行時の上書き

mapping は再帰 merge、scalar/list/`null` は高い layer が置換する。IDNA、registrable domain、IPv4/IPv6 filename の正規化、検討した layer、値の origin は `config explain --json` で確認する。

登録可能ドメインは同梱のPublic Suffix List（ICANN・PRIVATEを含む）から判定する。IP・localhost・未知サフィックス・公開サフィックス自体、またはPSLが利用できない場合は、サイト共通レイヤーと正規化済みの完全なホスト名のレイヤーを適用する。

同じ判定を`network.registrable_domain_request_concurrency`の集約にも使う。例えば`img.alice.pages.dev`と`api.alice.pages.dev`は`alice.pages.dev`として集約し、`bob.pages.dev`は独立する。`a.example.test`と`b.example.test`のようにPSLで登録可能ドメインを確定できない場合はそれぞれの完全なホスト名で制限する。

従来のPSLで`sites/pages.dev/app.yaml`などの広いレイヤーを利用していた場合は、`config explain --host img.alice.pages.dev --json`で新しい適用順序と値の由来を確認し、必要な設定だけを`sites/alice.pages.dev/app.yaml`やプロファイル内の相当レイヤーに移す。移行元の旧形式を`config migrate`で比較するときは、その旧形式の従来のドメイン判定を使うため、新形式との実効設定が一致しない場合は変換を拒否する。

| レイヤーの役割 | `profile` | `storage` | `plugins` | `security` |
| --- | --- | --- | --- | --- |
| 同梱の基準設定 / メインの`app.yaml` | 許可 | 許可 | 許可 | 許可 |
| `profiles/<name>/app.yaml` | 禁止 | 禁止 | 禁止 | 許可 |
| 全`sites/<host>/app.yaml`（共通・ホスト別、プロファイル内を含む） | 禁止 | 禁止 | 禁止 | 禁止 |

違反は layer を黙って無視せず `ConfigurationError` にする。これは bootstrap root と verification policy を site ごとに切替えて security boundary を曖昧にしないためである。

<a id="initialization-commands"></a>

## 初期化コマンド

`config init [ABSOLUTE_PATH]` は引数なしなら platform user config、引数ありなら absolute path に main config を一回だけ作る。`--config` と `--profile` は拒否され、`--data-root` と `--plugin-root` は作成する main config の bootstrap values にだけ書き込む。既存 file は上書きしない。`--yes` は受理されるが confirmation を使わない。

`config profile init NAME` の `NAME` は `[A-Za-z0-9_-]+` である。`--config` は main config の absolute path として受理し、存在しなければ main config も作成する。profile file は `<config-root>/profiles/NAME/app.yaml` に一回だけ作る。profile init では `--data-root`、`--plugin-root`、`--profile` は拒否され、`--yes` は no-op である。作成された profile layer には上表の profile-layer 制約が適用される。

<!-- claim: TAX-CONFIG-REWRITE -->
`resolve_application_config(..., rewrite_user_layers=True)`と`load_application_config(..., rewrite_user_layers=True)`は
呼び出し互換のため引数を受理しますが、既存ファイルを書き換えません。
download、update listing、Cookie操作、plugin mutationの初回作成も、`config init`と同じ差分方式です。
コメント・形式番号だけを保存し、CLI上書きや全既定値スナップショットを保存しません。
認証・プラグイン設定ファイルは自動作成しません。初期作成に失敗しても主operationの終了状態は維持し、stderrへwarningを出します。
`doctor`、`config path/explain/validate`、plugin listは設定を作成・変更しません。

読み込み対象の既存 config、overlay、使用する data/plugin root、managed output は symlink または Windows reparse point を含められない。不安全な path を「欠落」として無視せず `ConfigurationError` または storage safety failure にする。

設定解決は`plugins.root`の型・絶対パスを検証するが、プラグインを使用しない操作ではその配置を検査しない。問い合わせ指定のないstate操作、verify workflow、Cookie、credential、vaultは、プラグインが未配置・検査不能でも保存済み情報を処理できる。`config explain`は設定値と由来を表示し、配置・プラグイン検証の診断は`doctor`で行う。明示的な`--plugin-root`には引き続き安全な絶対ディレクトリパスを要求する。

`state workflow targets/set/reset`で`--query-targets-from-workflow-url WORKFLOW_INPUT_URL`を指定すると、`--plugin-root`と`--plugin-verification-override`を受理し、通常workflowと同じ優先順位でその実行の探索・検証に適用する。サイト設定は問い合わせに使うworkflow入力URLのホストで解決する。設定ファイルは書き換えない。`--filter-workflow-url`による保存済み登録の絞り込みを含む、問い合わせ指定のないstate操作・verifyでは両プラグインオプションを拒否する。

<a id="config-schema"></a>

<a id="schema"></a>

## 設定スキーマ

以下の表は互換性を維持するPythonの`AppConfig`実行時フィールドです。ファイル形式とは分けて扱います。
`network.auth_refresh_attempts`はファイルでは`auth.yaml`の`execution.auth_refresh_attempts`、
`notification.email.credential_reference`は`smtp.credential_reference`へ移りました。
`plugin_settings.<id>`以下のファイル上の名称・配置は[形式v2](../how-to/configuration-v2-migration.md)を参照してください。

| キー | 型・既定値・制約 |
| --- | --- |
| `profile.default` | `[A-Za-z0-9_-]+` 文字列。 `default` |
| `storage.data_root`, `plugins.root` | `null` または 絶対パス文字列; `null` は OS標準のルート |
| `storage.auth_session_save_timing` | `on_exit`, `operation_boundary`; `on_exit` |
| `plugins.execution_mode` | `in_process`, `supervised`; `in_process` |
| `plugins.hook_timeout_seconds` | `null`（無期限）または有限の数値 `>0`; `null` |
| `plugins.transform_timeout_seconds` | `null`（無期限）または有限の数値 `>0`; `null` |
| `download.chapter_concurrency` | 厳密な整数 `>=1`; `3` |
| `download.image_concurrency_per_chapter` | 厳密な整数 `>=1`; `8` |
| `download.continue_on_image_error`, `download.allow_empty_chapter_manifest` | 厳密な真偽値; `true`, `false` |
| `output.directory_format`, `output.filename_format` | 文字列。 `%CHAPTER_NUMBER%_%CONTENT_TITLE%_%CHAPTER_TITLE%`, `%IMAGE_INDEX%.%EXT%`。`%NUM%`、`%TITLE%`、`%SUBTITLE%` は 設定エラー |
| `output.existing_file` | `overwrite|skip|rename|error`; `overwrite` |
| `output.image_format` | `null|ORIGINAL|JPEG|PNG|WEBP`; `null`。操作単位の形式指定を優先し、`null` は最終画像の形式を維持 |
| `output.isolate_by_plugin` | 厳密な真偽値; `false` |
| `output.max_component_length` | `null`または 厳密な整数 `>=16`; `null`。利用者指定のPython文字数による短縮。OSの要素上限対策は別途適用 |
| `output.lock_timeout_seconds` | 有限の数値 `>=0`; `30`; 0は待機しない |
| `media.input_validation` | `content_type|decode|both`; `both` |
| `media.content_type_mismatch` | `accept|error`; `accept` |
| `media.max_image_pixels` | `null`または 厳密な整数 `>=1`; `null` |
| `media.worker_timeout_seconds` | `null`（無期限）または 有限の数値 `>0`; `null` |
| `logging.console.enabled` | 厳密な真偽値; `true` |
| `logging.safe_query_parameters`, `logging.safe_fragment_parameters` | 重複のない非秘密の識別子一覧; `[]` |
| `network.request_concurrency` | 厳密な整数 `>=1`; `8` |
| `network.origin_request_concurrency`, `network.registrable_domain_request_concurrency` | `null`または 厳密な整数 `1..network.request_concurrency`; `null` |
| `network.request_timeout_seconds`, `network.connect_timeout_seconds`, `network.read_timeout_seconds`, `network.write_timeout_seconds`, `network.pool_timeout_seconds` | requestは有限な`>0`で既定値`30`。他は`null`または有限な`>0`で、`null`なら`network.request_timeout_seconds`を継承 |
| `network.max_attempts` | 厳密な整数 `>=1`; `3` 初回の要求を含む |
| `network.retry_max_delay_seconds` | 有限の数値 `>=0`; `30` |
| `network.auth_refresh_attempts` | 厳密な整数 `>=0`; `1` 追加の認証更新 |
| `network.global_request_interval_seconds` | 有限の数値 `>=0`; `0` |
| `network.pool_max_connections`, `network.pool_max_idle_connections` | 厳密な整数 `>=1` / `0..network.pool_max_connections`; `8` / `8` |
| `network.max_response_bytes` | 厳密な整数 `>=1`; `67108864` |
| `network.http2`, `network.follow_redirects` | 厳密な真偽値; どちらも`true` |
| `network.proxy` | `null`または 文字列。 `null` |
| `network.destination_policy` | `unrestricted`, `public_only`; `unrestricted` |
| `network.headers` | 文字列のマッピング; `{"User-Agent": "image-downloader/0.0.0.1b0"}` |
| `notification.enabled` | 厳密な真偽値; `false` |
| `notification.methods` | `desktop|email`の一覧; `[desktop]` |
| `notification.notify_on` | 通知分類の一覧。既定値 `fetch_error, process_error, save_error, auth_error, config_error, plugin_error, update_error, storage_error, runtime_error` |
| `notification.routes` | 通知分類から通知方法一覧へのマッピング; `{}` |
| `notification.desktop` | マッピング。 `{}` |
| `notification.email.smtp_host`, `notification.email.from`, `notification.email.username` | 文字列。 `''` |
| `notification.email.smtp_port` | 厳密な整数 `1..65535`; `465` |
| `notification.email.use_tls` | 厳密な真偽値; `true` |
| `notification.email.to` | 文字列の一覧; `[]` |
| `notification.email.credential_service` | 非使用の互換項目。文字列、既定`image-downloader.smtp` |
| `notification.email.credential_reference` | SMTP保管庫の参照名。大文字英数字・アンダースコア、既定`null`。旧`username`も非使用 |
| `security.plugin_verification` | `strict|bypass-catalog|bypass-signature|bypass-all`; `strict`; メイン・プロファイルのアプリ設定レイヤーだけで指定可能 |
| `image_processors.chain` | 重複のない逆DNS形式の画像処理プラグインID; `[]` |
| `image_processors.transport_metadata_access` | 画像処理プラグインIDから、有効な非組み込みサイトプラグインIDの空でなく重複しない一覧へのマッピング; `{}`。チェーンに含まれるプロセッサーと、列挙したサイトの組合せだけが生の画像通信メタデータを受け取る |
| `plugin_settings.<id>.enabled` | 厳密な真偽値; `true` |
| `plugin_settings.<id>.config` | マッピング。 `{}` |
| `plugin_settings.<id>.host_groups` | ユーザー専用の名前→DNSホスト配列。`${host_groups.<name>}`の展開元。省略時`{}`、参照時は非空必須 |
| `plugin_settings.<id>.auth_access.sites.<site>.secrets` | `lower_snake_case -> UPPERCASE_REFERENCE` マッピング。 `{}` |
| `plugin_settings.<id>.download_policy.request_concurrency` | `null`または 厳密な整数 `>=1`; 選択した操作のHTTP通信上限。実効値は `network.request_concurrency` との最小値 |
| `plugin_settings.<id>.download_policy.chapter_concurrency` | `null`または 厳密な整数 `>=1`; 実効値は `download.chapter_concurrency` との最小値 |
| `plugin_settings.<id>.download_policy.image_concurrency_per_chapter` | `null`または 厳密な整数 `>=1`; 実効値は `download.image_concurrency_per_chapter` との最小値 |
| `plugin_settings.<id>.download_policy.preserve_image_start_order` | 厳密な真偽値; `true` なら 章・画像の処理開始をmanifestの順に直列化する。既定値`false` |
| `fallback.generic_html.enabled` | 厳密な真偽値; `true` |

<a id="network-destination-policy"></a>

`network.destination_policy: public_only` は、通信先を公開ユニキャストアドレスに限る直接接続モードです。
初回要求と各リダイレクトの接続先に適用します。特別用途のアドレス範囲も拒否対象です。
宛先の拒否は `destination_policy_error` として記録し、自動再試行の対象外とします。
`network.proxy` との併用やカスタムトランスポートでの使用は設定エラーになります。
環境や OS の設定からプロキシが選ばれる要求も拒否します。
`NO_PROXY` が選んだ直接接続には、同じ公開宛先の制限を適用します。
通常の CLI でローカルサイトや社内サイトに接続する場合は、既定の `unrestricted` を使用します。

`download.allow_empty_chapter_manifest`は章一覧0件だけを制御し、各章の画像0件は制御しない。
`false`はプラグインの`DownloadManifest.allow_empty_chapters=True`より優先して拒否する。
`true`でもプラグインが`allow_empty_chapters=False`を返せば拒否する。
この設定は互換性のため当面維持する、将来の整理対象である。今回は削除・無効化・自動移行を
行わず、整理時期と移行方法は別途決定する。[空結果の規則](plugin-hooks.md#empty-result-permissions)を参照する。

`finite number`の設定では、float変換限界を超える巨大整数も、項目名・設定層を持つ既存の
`ConfigurationError`として拒否する。bool・文字列・NaN・無限値、正数／非負数の既存条件と
既定値は維持し、実用的な数値上限や新しい設定項目は追加しない。入力値を診断へ出力しない。

`NotificationCategory` の全 literal は `fetch_error`、`process_error`、`save_error`、`auth_error`、`parse_error`、`plugin_error`、`config_error`、`storage_error`、`runtime_error`、`update_error`、`auth_cookie_store_access`、`auth_credential_store_access`、`auth_login_success`、`auth_session_refresh_success`、`download_success`、`download_partial_success` である。category が設定可能であることと core が自動発火することは同義ではない。[ログ・イベント・通知の解説](../explanation/observability.md) を参照する。

<a id="config-storage-layout"></a>

<a id="inputs-storage-layout-and-output-names"></a>

## 入力・保存先の構成・出力名

設定ファイル自体は入力であり、保存ルートではありません。`storage.data_root`と`plugins.root`は絶対パスまたは`null`だけを受理し、`null`ならOS標準の場所を使います。相対パス、既存の構成要素にシンボリックリンク・再解析ポイントを含むパス、安全に解決できないルートは拒否します。`resolve_paths(config)`は選択したプロファイルから、次のパスを導出します。

`storage.auth_session_save_timing`はメインの`app.yaml`に設定する。既定の`on_exit`はCLI終了時に永続認証セッションを保存する。`operation_boundary`は通常の`workflow`・`download` CLIで、更新確認と対象URLの確定時にも変更差分を暗号化保存する。プロセス内・監視付きの両実行方式に対応する。単独の更新確認、inspect、dry-run、管理コマンドおよびPython APIでは従来の保存タイミングを適用する。詳細は[実行時動作](runtime-behavior.md#auth-session-checkpoints)を参照する。

| 用途 | 保存先 | 読み書きを行う処理 |
| --- | --- | --- |
| メイン設定 | 明示的な`--config`、省略時はOS標準の利用者設定`conf/app.yaml` | 設定解決を行う全コマンド。状態変更コマンドは初回に作成できる |
| プロファイルのデータルート | `<storage.data_root or platform data root>/profiles/<profile>` | 全実行操作で解決 |
| 取得画像と章レポート | `<profile data root>/downloads` | 通常の`download`が書き込み、`--refresh-update-snapshot`は画像出力を割り当てない |
| 暗号化Cookie jarとlock | `<profile data root>/cookie/cookies.v2.enc`、`cookie/cookies.v2.lock` | Cookie操作と構築済みダウンロードサービス |
| 更新スナップショットとlock | `<profile data root>/state/updates.json`、`state/updates.lock` | 更新一覧と`DownloadService.check_updates()` |
| ワークフローの対象状態 | `<profile data root>/state/workflow.json`、`state/workflow.lock` | 通常workflowと`state workflow set/reset`が保存。状態表示とdry-runは読み取りのみ |
| ワークフロー実行履歴とロック | `<profile data root>/state/workflow-history.json`、`state/workflow-history.lock` | 通常の workflow が記録し、`state workflow prune` が手動で整理 |
| ワークフロー専用ログと整理用ロック | `<profile data root>/logs/workflow`、`state/workflow-logs.lock` | 通常の workflow が記録し、`state workflow prune-logs` が手動で整理 |
| ログ | `<profile data root>/logs` | 構築済みダウンロードサービスとログ処理 |
| サイト・画像処理のソース単位とカタログ | `<plugins.root or platform data root/plugins>` | プラグインコマンドと実行時の発見処理。カタログはこのルート直下の`catalog.json` |

出力ディレクトリは、プロファイルのdownloadsルートに`output.directory_format`を適用したものです。章内のファイル名は`output.filename_format`で決まります。`directory_format`は`%CHAPTER_NUMBER%`（4桁の`Chapter.number`）、`%CONTENT_TITLE%`（`DownloadManifest.title`）、`%CHAPTER_TITLE%`、`%CHAPTER_SUBTITLE%`、既存の`%EXT%`展開（`jpeg`）を受け付けます。`filename_format`では、これらの作品・章トークンに加えて、`%IMAGE_INDEX%`（4桁の`ImageResource.index`）と`%EXT%`（保存画像の拡張子から先頭のドットを除いたもの）を使えます。また、ファイル名でだけ`%ORIGINAL_STEM%`、`%ORIGINAL_FILENAME%`、`%ORIGINAL_EXT%`を使えます。それぞれ、選択元ファイル名から最後の拡張子を除いた名前、選択元の完全なファイル名、最後の拡張子から先頭のドットを除いた値です。

`%NUM%`、`%TITLE%`、`%SUBTITLE%`は、どちらの形式でも受理しません。意図した階層に合う作品・章・画像の明示的なトークンへ移行してください。`directory_format`に画像専用の`%IMAGE_INDEX%`や`%ORIGINAL_*%`を指定すると設定エラーです。`%CHAPTER_NUMBER%`はファイル名でも使えるため、たとえば`%CHAPTER_NUMBER%_%IMAGE_INDEX%.%EXT%`で両方の階層を識別できます。

処理に参加するプラグインは、任意の`OutputFormatValueProvider.output_format_values()`フックで、操作内では変化しない非秘密の値を返せます。参照形式は`%PLUGIN[com.example.gallery:SERIES_ID]%`です。プラグインは`{"SERIES_ID": "..."}`だけを返し、逆DNS形式のID名前空間はコアが管理します。プラグイントークンは両方の形式で使用できます。フックは検査前に一度だけ呼び、その不変の値を全章・全画像で共有します。フック未実装、無効・未選択のプラグインID、存在しないキーはエラーにせず、トークンをそのまま残してから通常の名前の安全化を行います。そのため、誤記や削除済みキーはダウンロードを失敗させず、出力名に見える形で残ります。値は再帰的に展開せず、秘密情報を含めてはいけません。不正な`%PLUGIN[...]%`構文は設定エラーですが、その他の未知のパーセント区切りの文字列は互換性のためそのまま残します。

元のファイル名は、サイトプラグインの非秘密な`ImageResource.original_filename`、成功応答の`Content-Disposition`（`filename*`を`filename`より優先）、最終応答URLのパス、manifestの絶対URL形式のlocatorのパス、4桁の画像番号の順で選びます。URLのクエリ・フラグメントは使用しません。`filename*`はRFC 8187に従って復号します。基底名と元の拡張子は、常に同じ一つの選択名から取ります。拡張子がなければ`%ORIGINAL_EXT%`は空で、MIME、Pillow、優先度の低い別名から拡張子を補いません。保存形式が元と異なり得る場合は`%ORIGINAL_STEM%.%EXT%`を使ってください。`%ORIGINAL_FILENAME%`は元の拡張子を保つため、加工後のバイト列と一致しないことがあります。

その後、整形処理で安全な一つのパス要素に変換し、連続するアンダースコアをまとめ、末尾のアンダースコアを削除します。トークンの値をパス区切りとしては扱いません。`output.isolate_by_plugin=true`なら、画像出力ルートと整形済みの章ディレクトリの間に、安全な`<normalized-host>/<selected-plugin-id>/`を挿入します。既定のルートは`downloads`です。通常のダウンロードの`--output-dir ABSOLUTE_PATH`はこのルートだけを置き換え、プロファイルのCookie・ログ・状態のルートは変えません。競合時の`existing_file`の扱いは[実行時の挙動](runtime-behavior.md#output-allocation-and-locks)を参照してください。

次は、メイン設定とプロファイル・サイトの重ね合わせ設定について、妥当な全体構造を示す例です。各レイヤーで許可するキーだけを載せています。既定値と許可値の完全な参照は、コメント付きの[設定テンプレート](../../../src/image_downloader/config-template.yaml)を参照してください。

```yaml
# app.yaml（メインのレイヤー）
config_version: 2
profile: {default: comics}
storage: {data_root: 'D:/image-data'}
plugins: {root: 'D:/image-plugins'}
output:
  directory_format: '%CHAPTER_NUMBER%_%CONTENT_TITLE%_%CHAPTER_TITLE%'
  filename_format: '%IMAGE_INDEX%.%EXT%'
  existing_file: skip
security: {plugin_verification: strict}
```

```yaml
# profiles/comics/app.yaml（プロファイルのレイヤー。profile・storage・pluginsは指定不可）
network: {max_attempts: 4}
```

```yaml
# sites/example.test/plugin-settings/com.example.gallery.yaml
config: {page_size: 50}
download_policy:
  image_concurrency_per_chapter: 1
```

YAMLは永続設定を指定します。CLIの実行時上書き（`--existing-file`、`--directory-format`、プラグイン設定・方針の上書きJSON、フォールバックモード）は、その操作のレイヤー解決後に適用し、ファイルへ書き戻しません。`--output-dir`も`AppConfig`のフィールドではなく、ダウンロード専用の依存構築時の上書きであり、保存しません。対応する設定上書きとその由来は`config explain --json`で確認できます。このコマンドは、ダウンロード専用の`--directory-format`・`--output-dir`・`--image-format`・`--image-quality`を受理しません。

<a id="image-save-format"></a>

### 変換後の画像と保存形式

保存形式は、操作の`image_format` / CLI `--image-format`、設定の`output.image_format`、最終`ImageArtifact`の実データ形式の順に決める。`output.image_format`は`null`（既定）・`ORIGINAL`・`JPEG`・`PNG`・`WEBP`を受理する。通常の設定レイヤーで解決し、上位レイヤーの`null`は下位の指定を解除する。操作引数の`None`は設定を参照し、操作単位の指定を設定ファイルへ保存しない。`--force-image-format`と旧API引数は受け付けない。API番号・マニフェストのバージョン値は変更しない。

設定の`null`は形式を指定せず、プラグインの補助設定による同じ形式への再エンコードを許容する。設定の`ORIGINAL`はCLIでの明示指定と同じく最終バイト列を維持し、エンコード設定を適用しない。操作引数が未指定で設定が`ORIGINAL`の場合も、品質指定との併用は`output.image_format`を示す設定エラーとして、通信・プラグイン呼び出し前に拒否する。CLIや操作引数で`JPEG`等へ上書きすれば品質指定を利用できる。検査・更新一覧では保存形式の解決や保存条件フックを実行しない。

画像処理は、取得→サイト変換→入力検証→全プロセッサー→最終検証→保存条件フック→必要な場合だけ一度エンコード→保存の順に行う。プラグイン自身の変換・エンコードはこの回数に含まない。形式を変えるプラグインは`data`・`content_type`・`extension`を一致させる。MIME不一致の扱いと入力検証設定は維持する。

サイトと各有効プロセッサーの任意同期フック`image_save_options(artifact, context)`は、同じ最終Artifactを受け取り、`ImageSaveOptions`または`None`を返す。コンテキストは各プラグイン自身の設定と既存のtransport metadataアクセス制約を使う。

| 条件 | 集約方法 |
| --- | --- |
| `min_width`・`min_height` | 各項目の最大値。正の整数。EXIF Orientationを考慮した表示寸法の下限 |
| `quality` | 0〜100の最大値。非可逆再エンコード時の設定値の下限で、入力画像の実画質を保証しない |
| `lossless` | 一つでもTrueなら追加劣化なしを要求。Falseは他の要求を解除しない |
| `optimize`・`progressive`・`compress_level`・`exif` | サイト→プロセッサーの順に、項目ごとの最後の明示指定を採用 |

全項目の未指定値は`None`。空のオプションやフックの`None`は前段の条件を解除しない。例えば1920×1080・品質90と800×600・ロスレスは、1920×1080以上・品質90以上・追加劣化なしへ集約する。

寸法条件だけで拡大・縮小せず、品質下限だけでも再エンコードしない。JPEGを含めバイト列維持は追加劣化なしとみなす。既にプラグインが行った縮小・劣化を巻き戻さない。補助設定のためだけにロスレス要求を破ることも避ける。

`--image-quality 80` / `image_quality=80`はJPEG・WEBPでの非可逆再エンコード要求であり、プラグインの品質90やロスレス要求より優先する。品質非対応形式では形式を維持して非適用を記録する。`--image-format ORIGINAL`と品質指定の併用は入力エラー。JPEGへの変換でロスレス要求を満たせない場合、CLI品質未指定なら品質100を使う。

寸法不足・判定不能・CLIによる品質低下・適用できない補助設定は通常ログと章ログの`image_save_policy_unmet`へ記録する。`field`、`requested`、`actual`、`reason`と安全な画像識別情報を含め、保存は成功扱いとし、不足だけでは再試行しない。不正なフック戻り値は`PluginError`、デコード・エンコード失敗は通常の処理エラーとする。

`ORIGINAL` は全変換後のバイト列を維持する指定で、HTTP応答へ戻すものではない。明示指定時はエンコード設定を適用しないが、画像検証は行う。

`ORIGINAL` の保存拡張子は、最終artifactの次の情報から順に決める。

1. 有効な `artifact.extension`（前後空白を除去し、ドット省略可の1～16文字の英数字を小文字化）。
2. `artifact.content_type` に対応する既知の画像拡張子。
3. `artifact.source_url` のパス末尾にある有効な拡張子。
4. いずれも得られなければ `.bin`。

この拡張子選択では、`artifact.data` のデコード結果を使わない。`source_url` は通常manifestの
locatorであり、リダイレクト後の応答URLではない。例えば実体PNG・宣言`image/jpeg`・
`artifact.extension`未指定のまま`ORIGINAL`にすると、既定の`accept`ではPNG bytesが
`.jpeg`名で保存され得る。プラグインが形式を変えた場合は `data` に合わせて
`content_type` と `extension` も更新する。明示した `artifact.extension` が実体と異なる場合も、
コアは `ORIGINAL` の拡張子を自動補正しない。

形式指定も宣言MIMEもなく、データが画像としてデコードできない場合は、既定の`both`で
`ImageDecodeError`になり、保存しない。形式不明のデータを自動的にJPEGへ変換する処理はない。
設定も操作引数も形式未指定なら、必要なエンコード設定がない限り最終バイト列を維持する。
`media.input_validation: content_type` と既定の `content_type_mismatch: accept` を明示的に使う場合は、
非空本文と空のMIMEでも検証を通る。有効な保存形式が`ORIGINAL`ならそのbytesを保存し、
拡張子の手掛かりもなければ `.bin` になる。空本文はこの場合も拒否する。

<a id="image-input-validation"></a>

### 保存前の画像検査

既定の`media.input_validation: both`は、site transform後とprocessor完了後の画像を検査する。
空本文は全モードで拒否する。`content_type`／`both`では、許可された画像MIMEと形式未指定
（Content-Typeなし・`application/octet-stream`）だけを受け付ける。許可する画像MIMEは
`image/jpeg`、`image/png`、`image/webp`、`image/gif`、`image/bmp`、`image/tiff`、`image/x-icon`、
`image/vnd.microsoft.icon`、`image/avif`、`image/heic`、`image/heif`、`image/svg+xml`である。
未知の`image/*`、HTML、JSON等は拒否する。`decode`はこのMIME許可リストを適用しない。

`decode`／`both`はPillowの構造検査に加え、全フレームの画素を読み込む。各フレームに
`max_image_pixels`を適用し、切り詰めや読込み失敗は`image_decode_error`として保存を中止する。
ORIGINALでも検査するが、正常な入力bytesを再エンコードしない。複数フレームや大きな画像では
検査のCPU使用量・処理時間が増える。検査は利用環境のPillowが読める形式に限られ、
SVG・HEIC等を読めない環境では既定で拒否する。

`media.max_image_pixels`は既定・明示的な`null`ともに無制限である。巨大画像を扱う必要がない場合は、
例えば次のように各フレームを5,000万画素までに制限できる。値は必要な画像サイズと利用可能なメモリに合わせて選ぶ。

```yaml
media:
  max_image_pixels: 50000000
```

圧縮されたHTTP応答のサイズ制限は、展開後の画素メモリを制限しない。Pillowを別プロセスで実行しても、
OSによるメモリ・CPUの強制上限は設けていない。この値も全フレームの合計画素数や、
加工プラグインが独自に確保するメモリの上限ではない。既存設定の`null`を自動変更しない。

コア画像ワーカーが実行中に異常終了した画像は `image_worker_error` になります。
操作が画像エラー後も継続する設定では、後続の画像を新しいワーカーで処理します。

`media.worker_timeout_seconds`はコアの画像検査・寸法取得・変換を実行する常駐単一ワーカーの
1回の処理に対する時間上限です。既定の`null`では無期限です。例えば120秒に制限するには
次のように設定します。

```yaml
media:
  worker_timeout_seconds: 120
```

開始許可後のワーカー起動・画像データ送受信・Pillow処理を計測し、他の画像の処理完了を待つ
時間は含めません。期限超過時は該当のワーカーを終了・回収し、`image_worker_error`として
タイムアウトの診断を記録します。後続処理は新たなワーカーを利用し、対象画像の再試行は
既存のワークフロー再試行設定に従います。キャンセルされた処理に対するワーカー回収は
上限設定が`null`でも行います。HTTPやプラグイン加工フックには別の実行規則を適用します。

`content_type_mismatch: accept`が既定で、正常な画像の宣言MIMEと実体の不一致は許容する。
`error`では宣言が`image/*`の場合にデコードを行って一致を確認する。形式未指定は不一致判定の対象外。
`content_type`だけを選択し、`accept`を維持した場合は非空本文の実体を検査しない。
Pillow非対応形式をORIGINALで保存する必要がある利用者は、この弱い検査を明示的に選択できるが、
本文が正常な画像であることは保証されない。

既存設定は自動移行しない。初回操作で生成された設定snapshotに`content_type`が残る場合、
アップデートだけでは`both`に変わらない。`image-downloader config explain --json`で有効値を確認し、
使用しているmain／profile／site設定の`media.input_validation`を`both`へ変更する。
これは保存前検査であり、保存済みファイルのhash検査や`verify workflow`の検査範囲は変更しない。

<a id="config-plugin-settings"></a>

<a id="plugin-settings-and-secrets"></a>

## プラグインの設定と秘密情報

通常の `workflow` と `download` CLI は、main `app.yaml` で監視付き実行を選択できる。
既定は従来の `in_process`。監視付きでも期限が `null` ならフックは無期限である。

```yaml
plugins:
  execution_mode: supervised
  hook_timeout_seconds: 120
  transform_timeout_seconds: 180
```

`hook_timeout_seconds` はロード、選択、設定、認証、取得、後始末等のフックを対象とする。
`transform_timeout_seconds` は `transform_image`、`transform`、`image_save_options` の実行時間を制限する。
加工の実行枠待ち、コアによるユーザー承認の入力待ちを含めない。有限の期限を設定するには
`supervised` を選択する。CLIのワーカー起動確認には独立した120秒の上限を設ける。
期限超過では協調的なキャンセルを試み、約5秒で終了しなければワーカーを強制回収する。
通常のworkflowでは処理中の対象URLを失敗とし、後続URLを新しいワーカーで処理する。
単独update（`download --refresh-update-snapshot`を含む）、inspect、dry-run、ライブラリ呼出しには
従来のプロセス内実行を適用する。詳細は[実行時の挙動](runtime-behavior.md#supervised-plugin-execution)を参照する。

<a id="config-secrets"></a>

manifest `config_file` が指す author-default YAML（固定名ではない）、persistent `plugin_settings.<id>.config`、operation override はこの順に deep merge する。author-default file は必須の `config` と、任意の `authentication`・`endpoints` をルートに持つ。プラグイン固有の検証に渡すのは `config` だけで、接続先・認証方針はコアが扱う。[接続先と認証方針](#config-plugin-connections)を参照する。disabled site plugin は selection candidate ではない。chain 上の disabled processor は error でなく skip される。processor に `auth_access`・`host_groups` を置くことは設定エラーである。

`core.generic-html` は通常の site plugin ではなく、外部 plugin が一致しないときだけ選ばれる組み込み fallback である。この ID を `plugin_settings`、`--plugin-config`、`--plugin-config-file`、`--plugin`、`--force-plugin` の対象にはできず、指定は 設定エラー になる。generic fallback が自動選択された download operation に限り、core 所有の一回限りの `--plugin-download-policy core.generic-html=<JSON>` または `--plugin-download-policy-file` は利用できる。これは persistent 設定ではなく、画像抽出や request/auth の振る舞いを変更しない。fallback の有効/無効は `fallback.generic_html.enabled` または `--fallback-generic` で制御する。

`plugin_settings.<id>.download_policy` は plugin private `config` と別の、core 所有の operation 制御である。`request_concurrency` は selected operation 内の transport/retry を、chapter/image concurrency は image job scheduler を制限する。いずれも resolved global/host setting と最小値を採用する。`preserve_image_start_order: true` は chapter と image concurrency をともに `1` にする。plugin は `config.network.request_concurrency` を読めるが、それだけでは core scheduler を変更できない。CLI の一回限りの policy override は [CLI options](cli.md#cli-options) を参照する。

`image_processors.transport_metadata_access` は、selected site plugin の画像 fetch に関する raw request/response metadata を processor へ渡すための明示 allow-list である。key は enabled な `image_processors.chain` の processor ID、value は enabled かつ non-builtin な site plugin ID の重複なし配列にする。wildcard は使えない。未登録の processor/site、chain 外 processor、builtin/disabled site は 設定エラー である。許可されない processor も transform ごとに同型の metadata を受けるが、URL query、header/cookie 値、plugin data は redacted される。これは persistent config だけで指定でき、CLI/runtime の一時 override はない。

```yaml
image_processors:
  chain:
    - com.example.watermark
  transport_metadata_access:
    com.example.watermark:
      - com.example.gallery
```

<!-- claim: TAX-CONFIG-SECRETS -->
raw credentialをYAML、manifest、catalog、plugin source、log、exceptionへ書かない。
`plugin_settings.<id>.auth_access.sites.<site>.secrets`にはlogical nameから参照名（大文字英数字・アンダースコア）への対応だけを書く。
`auth_context.credentials.get(name)`は現在のデータルート・プロファイルの暗号化保管庫から毎回取得する。
環境変数と旧keyring項目へのfallbackはない。未構成なら`SecretNotFoundError("required plugin secret is not configured")`、
未登録なら`SecretNotFoundError("required plugin secret is unavailable")`となる。

`credential plugin set <plugin-id> <REFERENCE>`でプロファイルごとに登録する。SMTPは
`credential smtp set <REFERENCE>`でユーザー名・パスワードを一組として登録し、
`auth.yaml`の`smtp.credential_reference`で選択する。Python APIの
`notification.email.credential_reference`は維持する。旧`username/credential_service`は新形式で受理しない。

SMTP認証を使う場合は`notification.email.use_tls: true`が必須である。
ポート465は暗黙TLS、それ以外はSTARTTLSを使い、TLSの確立に失敗した場合は認証しない。
`credential_reference`と`use_tls: false`の組合せは、資格情報の取得・SMTP接続前に
`ConfigurationError`となる。通知無効・メール経路未使用の設定は事前検証の対象外であり、
認証情報を指定しないローカルSMTPでは`use_tls: false`を引き続き使用できる。

OSストアにはマスターキーだけを保存し、資格情報とCookieの暗号文はデータルートへ保存する。
`--data-root`の変更は資格情報の取得先も変更する。旧データの移行・削除は行わない。
保管形式、上限、管理CLI、backup/restore、鍵更新、直接構築APIの変更は
[資格情報保管庫](credential-vault.md)を参照する。プラグインの再署名は不要である。

<a id="config-migration"></a>

<a id="migration-compatibility"></a>

## 移行と互換性

プラグインAPI v3と設定形式v2は別の版番号です。現在の未版付けv3設定は
`config migrate --config ABSOLUTE_PATH --destination NEW_DIRECTORY`で静的な同値性を検査し、
`--apply`で新しい別ディレクトリへ出力します。未知・廃止キーを新しい設定へ推測変換しません。
元設定、資格情報保管庫、Cookieは変更せず、未完了の出力は通常ローダーが拒否します。
[移行手順・中断と復帰・保証範囲](../how-to/configuration-v2-migration.md#移行手順と復帰)を確認してください。

<a id="workflow-retention"></a>

## Workflow実行履歴の保持設定

```yaml
workflow_history:
  max_age_days: 90
  max_size_bytes: 104857600
```

`workflow_history.max_age_days`と`workflow_history.max_size_bytes`は正の整数。既定は90日・100 MiB。通常 workflow の終了時に、実行履歴台帳と専用ログをプロファイル単位で別々に確認する。設定日数に達した実行があるか、設定容量を超えた場合は手動整理を案内する。CLI は標準エラー出力に案内を表示し、結果と終了コードを維持する。

- 実行履歴の判定には実行の終了日時と `state/workflow-history.json` 全体のUTF-8保存サイズを使う。期限が過ぎた履歴も、手動で整理するまで表示・検証できる。`state workflow prune --dry-run` で整理予定を確認できる。
- 専用ログの判定にはファイル名にある UTC の実行開始日時と、`logs/workflow` 直下にある取得予定 JSON・逐次 JSONL・逐次 `.log` の合計サイズを使う。案内された `state workflow prune-logs ... --dry-run` で対象を確認できる。成果物、`debug.log`、ロック、一時ファイルは容量に含めない。

通常 workflow は CLI/API ともに実行結果を自動保存する。dry-run は記録も整理の判定も行わない。保存や訂正では過去の実行履歴と専用ログを保持する。状態管理コマンドによる対象状態の変更は実行履歴へ追記しない。

手動の `prune` は期限切れを先に削除し、容量が上限を超える場合は古い順に削除する。期間内の記録は最低1件残すため、整理後も上限を超える場合がある。`prune-logs` は明示された実行の専用ログを削除する。設定変更は次の案内判定と履歴の手動整理から適用する。 [手動整理コマンド](cli.md#workflow-state-cli)

## 画像変換のワーカー数

`media.transform_workers` は厳密な整数1〜4、既定2。サービス所有の専用スレッド数で、サイトとprocessorの変換が共有する。通信並列数やコア画像検証プロセス数を変更しない。画素数制限の既定値Noneは維持する。[移行と終了待ち](../maintenance/synchronous-image-transforms.md)を参照する。

<a id="config-plugin-connections"></a>

## 接続先と認証方針

`authentication` は選択したサイトプラグインの認証確認・期限更新の共通方針、`endpoints` は接続先originごとの認証利用と確認方針を宣言する。ログイン方法、確認用URL、Bearer tokenの付与方法は設定から自動生成せず、プラグインの `AuthFlow` が実装する。ここでいう確認は `AuthFlow.verify()` の呼出しであり、HTTPの疎通確認や画像検査ではない。

作者はmanifestの`config_file`が指すYAMLに`config`と並べて記述する。利用者は共通・プロファイル・サイトの`plugin-settings/<id>.yaml`で、`connections.authentication/endpoints`を部分的に上書きする。Python APIの`plugin_settings.<id>.authentication/endpoints`は維持する。作者設定に利用者設定をdeep mergeしてから、接続先と方針の整合性を検証する。省略項目は作者設定を維持する。`--plugin-config` / `--plugin-config-file`とプラグインの`validate_config()`は固有の`config`だけを扱う。

<a id="config-authentication-defaults"></a>

### 省略時の動作

`authentication` と `endpoints` はそれぞれ省略できる。作者・利用者の両方が省略した場合の値は次のとおり。作者YAML自体は `config: {}` だけでよい。

```yaml
authentication:
  verify_on_start: false
  verify_before_request: false
  verify_interval_seconds: null
  refresh_skew_seconds: 0
endpoints: {}
```

`authentication` の省略や `verify_***: false` は認証全体の無効化ではない。フローがあれば最初の認証対象要求前に `initialize()` を実行し、同期 `apply()` で資格情報を付与する。期限切れ・明示的な無効化・応答判定による更新も行う。既定で省略するのは、方針による追加の `verify()` 呼出しである。フローを返さないサイトの `AUTO` 要求では、認証処理を実行しない。

operation開始URLのoriginに宣言がなければ、フローありでは `auth: session`、フローなしでは `auth: none` の既定接続先を補う。`context.endpoints["operation"]` も自動的に用意する。`operation` を明示宣言する場合は、そのoperationのoriginと一致しなければならない。単一originで完結する認証は `endpoints` なしで実装できるが、追加originの扱いは下記の認証モードによる。

<a id="config-authentication-policy"></a>

### 認証確認と期限更新の値

| `authentication` のキー | 値・既定値 | 呼出しのタイミング・役割 |
| --- | --- | --- |
| `verify_on_start` | 真偽値。既定 `false` | operationで初めて認証を準備する際、`initialize()` に加えて `verify()` を実行する。アプリ起動時・各ホストへの初回アクセス時という意味ではない。 |
| `verify_before_request` | 真偽値。既定 `false` | 認証対象要求の認証準備時に `verify()` を要求する。間隔設定より優先する。 |
| `verify_interval_seconds` | 正の有限数、または `null`。既定 `null` | 最後に `verify()` がVALIDを返してから指定秒数以上経過していれば、次の認証対象要求前に確認する。未確認なら初回要求前に確認する。`null` は間隔による確認を無効にする。 |
| `refresh_skew_seconds` | 0以上の有限数。既定 `0` | `AuthLease` の期限の何秒前から更新対象にするか。残存600秒・skew 30秒なら、約570秒後以降の認証準備時に更新する。 |

真偽値はYAMLの `true` / `false` を使う。秒数は数値の整数・小数を受け付け、文字列、真偽値、NaN、無限大は拒否する。間隔の0・負数、skewの負数も設定エラーである。無効化は間隔に `null`、skewに `0` を指定する。

間隔確認・期限更新は要求時に必要性を判定し、バックグラウンドの定期通信やタイマー更新は行わない。`AuthLease(expires_in_seconds=None)` のように期限不明なら、skewによる期限前更新は行わない。`initialize()` / `refresh()` の成功だけでは追加確認済み時刻を記録せず、更新後は未確認になる。期限・経過時間はコアの単調時計で管理する。

正常応答・期限切れなしの認証対象3要求を順番に送る場合、既定ではinitialize 1回・verify 0回・apply 3回、開始時確認だけならverify 1回、毎要求確認ならverify 3回となる。開始時確認と毎要求確認を併用しても初回に同じ確認を二重実行しない。同時要求は実行中の確認を共有し得るが、毎要求確認で完了済みの結果を後続要求へ使い回さない。

現行の「毎要求」はoperationの要求経路で認証準備する単位である。認証再試行・画像URL回復後の再送では再び準備するが、低層transport内部の通信再試行やリダイレクト各hopで `verify()` を呼び直すことはない。`inspect` の実効要求プレビューも認証準備を通るため、画像を送信しなくても確認通信が起こり得る。

`verify()` はプラグインが実装する。VALIDなら続行、INVALIDなら更新、不明なら `AuthStateUnknownError` で停止する。`BaseAuthFlow.verify()` の既定値はUNKNOWNなので、追加確認を有効にするサイトでは確認手順を実装する。`await context.auth.ensure_ready(check=True)` と応答分類UNKNOWNによる確認は、間隔内であっても明示的な確認を要求する。各フックとエラーの契約は[認証フロー](plugin-hooks.md#plugin-authentication)を参照する。

<a id="config-endpoints"></a>

### 接続先の値と上書き規則

| `endpoints.<name>` のキー | 値・省略時の動作 |
| --- | --- |
| `origin` | 必須のHTTP(S) origin、または空でない文字列配列。候補はOR条件。変数参照とホスト左端の `*.` を利用できる。パスは空または `/` だけで、ユーザー情報・query・fragmentは不可。 |
| `auth` | 必須の `session` / `none`。`session` はoperationの認証フローを使い、`none` は通常要求で認証フローを通さない。 |
| `verification.before_request` | 真偽値。省略時は `authentication.verify_before_request` を継承する。 |
| `verification.interval_seconds` | 正の有限数、または `null`。省略時は `authentication.verify_interval_seconds` を継承する。明示的な `null` はそのoriginの間隔確認を無効にする。 |

`authentication.verify_before_request` と `endpoints.<name>.verification.before_request` は、同じ `AuthFlow.verify()` の呼出しを制御する。前者は共通の既定値、後者はそのoriginだけの上書きである。接続先では `verify_on_start` と `refresh_skew_seconds` を上書きできない。

上書きはキーごとに行う。`before_request: false` だけでは継承した間隔確認を止めない。両方を無効にする場合は次を指定する。開始時・明示的な確認・応答UNKNOWNによる確認や、必要な更新は引き続き行う。

```yaml
verification:
  before_request: false
  interval_seconds: null
```

認証セッション・資格情報の世代・最後の確認時刻はoperation内で一つである。接続先ごとに別のセッションや確認時計を持たず、あるoriginへの要求前に成功した確認は、別originの間隔判定にも使う。接続先の宣言は、確認用のURLや確認処理そのものを指定するものではない。

originはscheme・正規化したhost・portで比較し、`https://example.test` と `https://example.test:443` は一致する。HTTPとHTTPS、異なるportは別originである。名前やURLパスでは方針を分けない。同一の完全一致origin、または同一ワイルドカードの別名は実効的な `auth`・確認方針が一致する必要があり、矛盾は設定エラーになる。完全一致指定はワイルドカードより優先し、起点の既定方針は明示ルールが一致しない場合だけ補う。リダイレクト先を自動追加しない。

<a id="config-endpoint-patterns"></a>

### 複数origin・変数・ワイルドカード

起点ごとにCDNが変わる場合、次の宣言なら対応ホストを追加してもendpointを増やす必要がない。`supported_hosts` 自体の意味やサイト選択はプラグインが実装する。

```yaml
config:
  supported_hosts: [host1.com, host2.com]
endpoints:
  images:
    origin: "https://cdn.${operation.site_domain}"
    auth: session
```

`https://host1.com/page` または `https://www.host1.com/page` が起点なら `https://cdn.host1.com:443` に解決する。起点変数はoperation開始URLから一度だけ解決し、リダイレクト後も変えない。

| 変数 | 値 |
| --- | --- |
| `${operation.origin}` | 起点のscheme・正規化host・port。既定portも含む。 |
| `${operation.host}` | 起点hostそのもの。www等を維持し、IPv6には角括弧を付ける。 |
| `${operation.site_domain}` | PRIVATE領域を含むPublic Suffix Listによる登録可能ドメイン。 |
| `${operation.scheme}` | http / https。 |
| `${operation.port}` | 既定値を補ったportの文字列。 |
| `${config.xxx}` | 作者・利用者・実行時上書きを反映した固有config。ドット区切りで階層参照可能。 |

config参照は空でない文字列または空でない文字列配列を受け取る。`origin: "https://cdn.${config.supported_hosts}"` は全対応ホストへ展開するため、host1.comの操作でもhost2.com系が同じ認証対象になる。URL配列なら `origin: "${config.image_origins}"` と直接参照できる。一つのテンプレートの配列参照は一つまで。変数値を再帰展開せず、式・環境変数・秘密情報も参照しない。未定義参照、不正な型、空配列、不正な展開結果は通信・`auth_flow()` 呼出し前に設定エラーとなる。

```yaml
endpoints:
  images:
    origin:
      - "https://cdn.${operation.site_domain}"
      - "https://*.images.${operation.site_domain}"
    auth: session
  public_images:
    origin: "https://public.images.${operation.site_domain}"
    auth: none
```

配列はOR条件で、正規化後に重複を除去する。利用者の `origin` 指定は文字列・配列とも値全体を置換する。上例のpublic_imagesは完全一致なのでimagesより優先する。

ワイルドカードはホスト左端の一ラベル全体だけに許可する。`https://*.example.com` は `cdn.example.com` に一致し、`example.com`、`a.cdn.example.com` には一致しない。`cdn*`、`**`、scheme・portのワイルドカード、IPに対するワイルドカードは不可。`*.com`・`*.co.jp`・`*.github.io` など公開サフィックス直下の指定と、サフィックスを判定できない指定も拒否する。

`site_domain` は `reader.alice.github.io` を `alice.github.io` とする。IP・localhost・未知サフィックス・公開サフィックスそのもの、またはPSLを利用できない環境では、この変数を参照した設定だけをエラーにする。通常の固定originにPSLによる有効性判定は行わない。認証範囲の導出に簡易的なドメイン推定は使わない。PSLはアプリに同梱した公式スナップショットをpublicsuffix2で読み、実行時に取得しない。[リリース時の更新手順](../maintenance/release.md#release-psl)を参照する。

`doctor` はconfig参照と静的ルールを検証するが、起点のない検証ではoperation変数を保留する。予約名 `endpoints.operation` の明示宣言は、起点が確定した時点で同じ単一の具体originに解決されなければならない。

<a id="config-authentication-scope"></a>

### 通常通信・認証用通信への適用範囲

ページ取得、API取得、画像取得、補助ファイル取得は、同じ要求経路を使う範囲で以下の方針を適用する。ログイン要求だけを制御する設定ではない。

| 通信・要求モード | 動作 |
| --- | --- |
| 通常要求の `AuthMode.AUTO`、フローあり、`auth: session` のorigin | 初期化・期限更新・方針による確認・apply・応答分類・必要な認証再試行を行う。 |
| 通常要求の `AUTO`、`auth: none` のorigin | 認証フローを通さず通常のHTTP処理を行う。 |
| フローがない通常要求の `AUTO` | 通常のHTTP処理。未宣言の追加originも、この認証設定によっては拒否しない。 |
| 通常要求の `AuthMode.NONE` | 認証フローを通さない。追加originの認証宣言も要求しない。 |
| 通常要求の `AuthMode.REQUIRED` | フローと認証対象originを必須にする。フローなし・`auth: none` は `AuthScopeError`。 |
| フローあり、未宣言の追加originへの `AUTO` / `REQUIRED` | `AuthScopeError`。公開の接続先は `auth: none` と宣言するか、通常要求で `NONE` を使う。 |
| 認証フック内の `AuthContext.requests` | 初期化・確認・apply・応答分類・認証更新を自動実行しない。operationの既定originを含む宣言済みoriginだけに送信でき、リダイレクト先も制限する。`NONE` でもこの制限を迂回できない。 |

`auth: session` の宣言に対して `auth_flow()` がNoneを返す場合は `AuthScopeError` になる。`endpoints` はアプリ全体の通信先を制限するファイアウォールではなく、このoperationの認証利用・認証用通信の範囲を決める。

`auth: none` と `AuthMode.NONE` はCookie jarを無効にせず、要求に明示した資格情報を自動的に削除する指定でもない。認証用クライアントも通常要求とCookie jarを共有する。ただしBearer等のヘッダーは認証フック側が必要に応じて明示する。cross-origin redirectのヘッダー除去・本文転送制限は別途適用する。

<a id="config-authentication-example"></a>

### 作者設定と利用者上書きの例

次は `AuthFlow.verify()` を実装したサイトプラグインの作者YAMLである。

```yaml
config: {}
authentication:
  verify_on_start: true
  verify_before_request: false
  verify_interval_seconds: 300
  refresh_skew_seconds: 30
endpoints:
  gallery:
    origin: https://www.example.test
    auth: session
  api:
    origin: https://api.example.test
    auth: session
    verification:
      before_request: true
  login:
    origin: https://accounts.example.test
    auth: none
  images:
    origin: https://cdn.example.test
    auth: none
```

galleryは共通の300秒間隔、apiは毎要求確認を使う。loginとimagesへの通常要求では認証フローを通さない。apiの確認が成功すればgalleryの間隔判定にもその時刻を使う。認証開始時の追加確認と期限前30秒の更新はoperation共通である。

利用者がapiの毎要求・間隔確認を無効にし、共通の間隔を600秒へ変える場合は、利用者YAMLへ次を指定する。作者のorigin・auth・他の接続先は維持する。

```yaml
# plugin-settings/com.example.gallery.yaml (or sites/<input-host>/plugin-settings/com.example.gallery.yaml)
connections:
  authentication:
    verify_interval_seconds: 600
  endpoints:
    api:
      verification:
        before_request: false
        interval_seconds: null
```

要求構築の例は[接続先から画像要求を作る](../how-to/dynamic-urls-and-auth.md#endpoint-image-requests)、Cookie共有と実装の移行は[認証APIの移行手順](../how-to/authentication-migration.md)を参照する。

旧Python APIではサイト別の提供・ログイン許可を `plugin_settings.<id>.auth_access` で指定する。通常CLIのファイルでは `auth.bindings` と三権限を使い、上記の現行設定ガイドに従う。匿名モードは空のセッションで開始し、認証を許可すれば通常どおりCookieを利用するが、終了時に認証状態を保存しない。[サイト選択・既定値・承認・実行時上書きの仕様](../how-to/auth-access-and-ephemeral-sessions.md)。

Python APIの`auth_access.sites.<site>.origins`は文字列・配列・`${host_groups.<name>}`とHTTPSの左端1階層ワイルドカードを受理します。本体originは別指定し、異なるsite間の重複範囲を拒否します。ユーザーファイルでは`auth_host_groups`と`${auth_host_groups.<name>}`を使い、接続用・選択用から補完しません。固有configへは展開しません。[変数・共有単位・展開後の表示](../how-to/auth-access-and-ephemeral-sessions.md#ユーザー管理のホスト変数とワイルドカード)を参照してください。


## 明示的なサイトプラグイン選択

メインapp.yamlに`site_plugins.order`を必ず記載します。`SitePlugins.order`は重複のない外部サイトIDの配列で、空配列を許可します。
`PluginSettings.selection`の`PluginSelection.origins`はユーザーが許可する入力originです。共通・profile・siteで合成し、配列は置換します。
登録IDのorigin未設定、未定義・参照された空の選択用グループはエラーです。ユーザーファイルの選択用変数はレイヤー合成後に展開し、`PluginSelection.origins`へ確定originを渡します。作者設定や操作単位のconfig上書きから選択範囲を変更しません。操作時のアプリ上書きでも`site_plugins`・`selection`は変更できません。Python APIで直接構築した既存の選択式が接続用`host_groups`を参照する場合は、その一覧も操作時に変更できません。
origin比較と、番号を据え置いた構造変更は[手動移行ガイド](../how-to/plugin-security-migration.md)を参照してください。

## 新形式のaskとCookie参照

`config_format: auth-targets`の`auth.bindings.<name>.access`では、credential_access・login・auth_useの全項目を`allow|ask|deny`で明示します。askは権限ごとに独立し、標準CLIで対話できなければ承認未取得エラーです。旧Pythonモデルの受理値は変更しません。

設定されたaskは診断でも保持し、承認未評価をdenyへ読み替えて表示しません。auth_useのdenyまたはask拒否はコアのCookie送信・認証付与・jar参照を制御し、受信Set-Cookieの公開は維持します。[完全な動作説明](../how-to/plugin-configuration.md#askの承認)を参照してください。
## 保存時の画像照合記録

既定で単独ダウンロードとworkflowの新規保存画像をすべて記録します。次の例は負荷を抑えたいプロファイルで、保存時のハッシュ計算を限定する設定です。

```yaml
output:
  verification:
    enabled: true
    include: ["*.jpeg", "*.png", "*.webp"]
    exclude: ["thumb_*"]
    min_bytes: 4096
    max_bytes: 33554432
    min_width: 640
    max_height: 8192
    max_frames: 60
    decode_before_save: false
```

各条件は最終出力に適用します。相対パス区切りは /、大文字と小文字を区別し、同じリストのパターンはいずれかが一致すれば該当します。exclude が優先です。min_ と max_ は bytes、width、height、frames の各項目に使えます。寸法は先頭フレームの格納ピクセル数で、範囲は両端を含みます。reencoded と decoded は true または false で、最終形式への本体変換の有無と全フレーム検査実績を指定します。

既存の検査結果を優先し、条件判定に必要な未取得情報だけをメモリ上で調べます。判定できない場合は理由とハッシュを残します。decode_before_save を true にすると、保存前に未検査の最終画像を開き、すべてのフレームを展開します。既定では保存後のハッシュ照合時に未検査分を展開します。

enabled を false にすると実行別記録を無効にできます。保存条件で除外された画像や既存ファイルをスキップした場合、今回のSHA-256は残りません。後日の検査対象だけを限定したい場合は、保存時の条件を省略し、[照合コマンド](cli.md#保存画像の内容照合)に条件を指定してください。
