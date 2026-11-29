# ダウンロード開始前のエラーとCLI表示の現状

調査日: 2026年11月29日。対象コミット: `942c543b9bcb1c787b3b0e396886df4c4ff32a6f`。

この文書は変更前の調査記録です。改修後の状態は[実装対応表と検証記録](implementation-coverage.md)を参照してください。

この文書はダウンロード開始前の基準一覧である。開始から終了まで対象を広げた追加調査は[全実行経路の評価](lifecycle-analysis.md)にまとめた。結果・履歴への変換、複数失敗、後始末、worker、補助処理を含む52経路と、設計に追加すべき対応を参照できる。

通常の `download URL` とURLだけを指定する実行について、引数解析から設定読込み、プラグイン探索と選択、認証、ページとmanifestの取得、最初の画像HTTPリクエストの準備までを対象にする。`inspect`、`doctor`、`plugin list`は診断の見え方を比較するために含める。workflow専用の更新判定と保存済み状態管理、管理コマンド、画像取得後のデコードと変換は主一覧の対象外。共有関数の後段の検出条件は発生箇所索引で区別する。

プラグインID重複と未知のID参照は、内部に具体的な説明を持つ `ConfigurationError` が発生している。CLIが例外の本文を採用せず、分類用の固定文言を表示するため、原因が分からなくなる。プラグインの読込み失敗やフック内の例外には、その前に別の変換が入る経路もある。

実アカウントの認証情報や実サイトを使わず、専用ディレクトリの設定と模擬プラグイン、`httpx.MockTransport`で再現した。アプリケーション本体とユーザー設定は変更していない。

## 例外から画面表示まで

```mermaid
flowchart TD
  A[コアまたは外部ライブラリでエラー] --> B{どこで捕捉するか}
  B -->|設定スキーマ| C[ValidationErrorを安全なDiagnosticへ変換]
  B -->|プラグインフック| D[既知の公開例外は維持 その他はPluginError]
  B -->|探索 検証 初期import| E[PluginDiagnosticに格納し候補から除外]
  B -->|直接伝播| F[CommandOutcomeが本処理失敗を保持]
  C --> F
  D --> F
  E --> G[後続の未知ID 利用不可 不一致などへ]
  G --> F
  F --> H[error_info_forがcode reason 固定messageを生成]
  H --> I{元の公開例外にDiagnosticがあるか}
  I -->|ある| J[CLIだけmessageを具体文に置換しdetailsを付加]
  I -->|ない| K[固定messageを使用]
  J --> L[通常表示はcodeとmessage JSONは構造化情報も表示]
  K --> L
```

1. `dispatch._execute()`がコマンドの例外を`CommandOutcome`に保持する。構文解析自体のエラーは`main()`側で保持する。
2. `error_info_for()`は原則として`str(error)`を公開せず、例外クラスごとの`code`と`reason`を返す。`message`にも同じ分類文を入れる。通常の`__cause__`と`__context__`は表示に使わない。
3. `_error_payload()`だけが`Diagnostic`の存在を調べ、あれば`message`と`details`を具体化する。一般の`ConfigurationError(...)`や`PluginError(...)`には自動で付かない。
4. 通常表示は`error [code]: message`だけ。`details.field`、`source`、`line`、`column`などは通常表示に追記しない。
5. JSONは`execution.error`と`shutdown.error`に分ける。`--json`は診断未付与の例外本文を復元しない。詳細付きでも`reason`は共通文言のままで、読むべき項目は`message`と`details`。

`operation_cause()`が外すのは`WorkflowExecutionError`と`WorkflowPlanError`の専用ラッパー。一般の例外チェーンを掘り下げる仕組みではない。

発生元: [例外の分類](../../../src/image_downloader/exceptions.py#L462)、[CLI用の具体化](../../../src/image_downloader/commands/errors.py#L25)、[通常表示](../../../src/image_downloader/commands/outcome.py#L165)、[コマンド境界](../../../src/image_downloader/commands/dispatch.py#L49)。

## 表で使用する表示の対応

| 記号 | 通常表示の全文 | 終了コード | JSONの特徴 |
| --- | --- | --- | --- |
| C | `error [configuration_error]: configuration is invalid` | 2 | 本文、プラグインID、設定元などは自動では残らない |
| P | `error [plugin_error]: plugin operation failed` | 4 | フック名とプラグインIDも自動では残らない |
| A | `error [authentication_error]: authentication failed` | 3 | ログイン失敗などの個別説明は残らない |
| U | `error [unexpected_runtime_error]: an unexpected runtime failure occurred` | 1 | `exception`も`UnknownError`になる |
| V | `error [configuration_error]: <安全な具体的メッセージ>` | 2 | `details.kind`、`field`、条件に応じて`source`や行・列 |
| ARG | `error [argument_error]: <安全な具体的メッセージ>` | 2 | オプション名、引数名、選択肢など |
| D | その場では末尾の`error [...]`を出さず診断一覧に格納 | 後続処理による | `doctor`や`plugin list`の結果を参照。通常downloadへ自動転載しない |
| N | 処理を継続し付随処理の結果または固定warningへ | 主処理による | 主処理の`execution.error`と同じ扱いではない |

VとARGは、以下の表で`message`に入る文言を併記する。`<id>`などは実行時の値を表す。内部説明は固定文言に変換される前の例外本文を指す。


## 引数の解析と検証

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| ARG01 | 未知のオプション | ARG: `unrecognized option: --<name>` | `kind=unknown_option`, `option` | [commands/parser.py:118](../../../src/image_downloader/commands/parser.py#L118) |
| ARG02 | 値または必須URLの省略 | ARG: `--<name> requires a value` / `required argument missing: url` | `kind=missing_value/missing_argument` | [commands/parser.py:125](../../../src/image_downloader/commands/parser.py#L125) |
| ARG03 | 選択肢外の値、数値の型不正 | ARG: `invalid value for --<name>`。選択肢があれば`choose from: ...`を追加 | `option`, 条件に応じ`choices` | [commands/parser.py:66](../../../src/image_downloader/commands/parser.py#L66) |
| ARG04 | 余分な位置引数、未知のコマンド、コマンド未指定 | ARG: `unexpected positional argument` / `a command or absolute HTTP(S) URL is required`等 | `argument`など | [commands/parser.py:240](../../../src/image_downloader/commands/parser.py#L240) |
| ARG05 | オプション競合、コマンドに適用できない指定 | ARG: `cannot combine ...` / `--<name> is not valid for <command>` | `kind=option_conflict/option_scope` | [commands/validation.py:320](../../../src/image_downloader/commands/validation.py#L320) |
| ARG06 | CLIで相対パス、リンク、ファイルをディレクトリとして指定 | パスのConfigurationError → ARG: `--<name> requires an absolute safe directory path`等 | オプションは残る。絶対・権限・リンク等の下位原因は統合 | [commands/validation.py:86](../../../src/image_downloader/commands/validation.py#L86) |
| ARG07 | 不正なURL、プロファイル名、数値範囲、画像形式と品質 | ARG: `URL must be an absolute HTTP(S) URL with a host`等 | 対象の引数・オプションとkind | [commands/validation.py:202](../../../src/image_downloader/commands/validation.py#L202) |
| ARG08 | プラグインのJSON上書きが不正、ファイル未読込、形式不正 | ARG: `--<name> JSON is invalid` / `--<name> requires an absolute existing regular JSON file`等 | ファイルのOSエラー等は残らずoptionだけ | [commands/setup.py:131](../../../src/image_downloader/commands/setup.py#L131) |
| ARG09 | download policy上書きの値がスキーマ違反 | ValidationError → ARG: `plugin download policy: <具体文>` | `options`, `field` | [commands/validation.py:270](../../../src/image_downloader/commands/validation.py#L270) |

## 設定ファイルとパス

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| CFG01 | 明示した設定ファイルが存在しない | V: `configuration file not found; create it with 'config init'` | `kind=configuration_missing`, `source` | [commands/setup.py:290](../../../src/image_downloader/commands/setup.py#L290) |
| CFG02 | `--config`がディレクトリ | V: `--config must point to a configuration file, not a directory` | `kind=configuration_not_file`, `option` | [commands/setup.py:275](../../../src/image_downloader/commands/setup.py#L275) |
| CFG03 | 固定ユーザー設定の探索中のアクセス拒否、非通常ファイル、リンク等 | パス安全性チェック → C。例: `could not inspect configuration file: <path>`が消える | 下位のOSエラーと設定パスは残らない | [commands/setup.py:282](../../../src/image_downloader/commands/setup.py#L282) |
| CFG04 | 設定レイヤーのパスを安全な通常ファイルとして扱えない | パスエラーに診断を追加 → V: `configuration file requires an absolute safe regular file path` | `kind=configuration_read`, `source`。個別のOS理由は統合 | [configuration/resolution.py:110](../../../src/image_downloader/configuration/resolution.py#L110) |
| CFG05 | YAML構文エラー | YAMLError → V: `configuration YAML syntax is invalid` | `kind=configuration_syntax`, `source`, 存在すれば`line/column` | [configuration/resolution.py:87](../../../src/image_downloader/configuration/resolution.py#L87) |
| CFG06 | YAMLに明示キーの重複 | V: `configuration YAML contains a duplicate explicit key` | `kind=configuration_duplicate_key`, `source`, `line/column` | [configuration/resolution.py:80](../../../src/image_downloader/configuration/resolution.py#L80) |
| CFG07 | UTF-8で読めない、読み取り時のI/O失敗 | V: `configuration file cannot be read as UTF-8` | `kind=configuration_read`, `source`。文字コードとI/O理由は統合 | [configuration/resolution.py:94](../../../src/image_downloader/configuration/resolution.py#L94) |
| CFG08 | YAMLのルートが配列またはscalar | V: `configuration root must be a mapping` | `field=configuration`等 | [configuration/resolution.py:98](../../../src/image_downloader/configuration/resolution.py#L98) |
| CFG09 | 設定形式2が未指定、型不正、別バージョン | V: `configuration format 2 is required; use 'config migrate'` | `kind=configuration_version`, `field=config_version`等 | [configuration/documents.py:167](../../../src/image_downloader/configuration/documents.py#L167) |
| CFG10 | 未知キー、app.yamlに旧plugin_settings、profile/siteへの禁止キー | V: `configuration contains an unsupported field` / `field is not allowed in this application document` | `kind=configuration_unknown_field/configuration_layer`, `field`等 | [configuration/documents.py:178](../../../src/image_downloader/configuration/documents.py#L178) |
| CFG11 | 認証・SMTP情報を旧app.yaml位置へ記載 | V: `use auth.yaml execution.auth_refresh_attempts` / `SMTP credentials belong in auth.yaml` | 該当fieldとsource等 | [configuration/documents.py:181](../../../src/image_downloader/configuration/documents.py#L181) |
| CFG12 | 旧sites/*.yaml配置、移行未完了マーカー | V: `legacy site layout is not supported; use 'config migrate'` / `configuration migration is incomplete` | `configuration_version/incomplete`, `field` | [configuration/document_layers.py:135](../../../src/image_downloader/configuration/document_layers.py#L135) |
| CFG13 | プラグイン設定のファイル名がreverse-DNS形式ではない | V: `plugin setting filename must be a reverse-DNS ID` | `field=plugin-settings`。そのファイル名自体は表示しない | [configuration/document_layers.py:162](../../../src/image_downloader/configuration/document_layers.py#L162) |
| CFG14 | appでbinding削除、siteでSMTPやbindingを指定 | V: `binding deletion is only allowed in a profile` / `SMTP credential selection is not allowed in a site layer` / `site layers allow only connection policy overrides` | fieldと取得できるsource/行列 | [configuration/documents.py:240](../../../src/image_downloader/configuration/documents.py#L240) |
| CFG15 | 型、数値上下限、選択肢、必須項目の違反 | ValidationError → V: `<field> must be an integer` / `must be greater than or equal to <n>` / `must use a supported choice` / `is required`等 | 最初のエラーだけ。マッピング中の利用者定義名を省略する場合あり | [diagnostics.py:132](../../../src/image_downloader/diagnostics.py#L132) |
| CFG16 | カスタム制約が許可済みの固定文に一致 | ValidationError → V: `<field> <制約の説明>` | 例: `network pool_max_idle_connections must not exceed pool_max_connections`。source行列が付かない場合もある | [diagnostics.py:186](../../../src/image_downloader/diagnostics.py#L186) |
| CFG17 | カスタム制約が固定文の許可リストにない | ValidationError → V: `<field> does not satisfy the configuration constraints` | fieldは残るが個別の理由は消える。SMTP参照形式、endpoint宣言競合等 | [diagnostics.py:212](../../../src/image_downloader/diagnostics.py#L212) |
| CFG18 | 設定内のdata/plugin/output/profile rootがファイル、リンク、検査不能等 | パス安全性チェック → C。例: `plugins.root must be a directory ...` | CLI指定のARG06と異なりfield診断が付かない経路がある | [storage/path_safety.py:29](../../../src/image_downloader/storage/path_safety.py#L29) |
| CFG19 | 設定読込み対象ホストが空、IDNA不正、DNS形式不正 | `site host is empty/is not valid IDNA/is not a DNS hostname` → C | ホストと個別理由は残らない。`--host`の引数検証はARG | [configuration/hosts.py:33](../../../src/image_downloader/configuration/hosts.py#L33) |
| CFG20 | 設定ファイルが設定rootを逸脱 | `configuration file escapes configuration root: <path>` → C | 詳細なし。通常は事前のリンク検査等で先に拒否 | [configuration/resolution.py:134](../../../src/image_downloader/configuration/resolution.py#L134) |

## プラグインの探索と読込み

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| PLG01 | 探索できたmanifestのIDが重複 | `duplicate plugin manifest ID` → C | 重複IDもフォルダーも残らない。bypass-allでも同じ | [plugins/lifecycle.py:149](../../../src/image_downloader/plugins/lifecycle.py#L149) |
| PLG02 | strictでcatalogが不正、同一ID、schema・pin値不正等 | `plugin catalog is invalid` / `plugin catalog contains duplicate IDs` → C | catalogの問題という情報が消える。warnはD、bypass-all等はcatalogを読まない | [plugins/plugin_catalog.py:53](../../../src/image_downloader/plugins/plugin_catalog.py#L53) |
| PLG03 | manifest欠落、JSON不正、wrapper/API/ID/version/entryの不正 | PluginErrorをDへ格納。候補から除外 | doctorとplugin listの診断detail。後続はC/Pまたはgeneric fallback | [plugins/lifecycle.py:139](../../../src/image_downloader/plugins/lifecycle.py#L139) |
| PLG04 | kindと格納フォルダーの不一致、不正なunit、リンク | D: `manifest kind does not match containing directory` / `plugin unit must be a non-link directory`等 | 通常downloadの末尾エラーには自動添付されない | [plugins/lifecycle.py:143](../../../src/image_downloader/plugins/lifecycle.py#L143) |
| PLG05 | 署名不正、未信頼、catalogとmanifestのpin不一致、tree/hash不一致 | 検証モードに従いDへ格納または警告付き採用 | 正常候補にしない原因は診断detailへ。別のC/Pになる場合がある | [plugins/lifecycle.py:197](../../../src/image_downloader/plugins/lifecycle.py#L197) |
| PLG06 | author YAML不在、読込不能、構文・構造不正 | `plugin author YAML is invalid`等をDへ格納 | 通常downloadの上位エラーに作者設定の失敗を含めない | [plugins/plugin_manifest.py:276](../../../src/image_downloader/plugins/plugin_manifest.py#L276) |
| PLG07 | importで依存不足、SyntaxError、クラス欠落、ソース不正 | 一部は`plugin entry import failed`に変換 → prepareがDへ格納し候補から除外 | 元のModuleNotFoundError等は既にwrapperのcause。doctor detailも外側の文だけの場合あり | [plugins/lifecycle.py:342](../../../src/image_downloader/plugins/lifecycle.py#L342) |
| PLG08 | コンストラクター失敗、v3メソッド不足、async transform等 | `plugin construction failed` / `plugin class does not implement the v3 contract`等 → D | 後続選択は利用不可C/不一致P/fallback。実行時に再生成して失敗すればPへ直接伝播もある | [plugins/runtime.py:368](../../../src/image_downloader/plugins/runtime.py#L368) |
| PLG09 | root内の未知ファイル・フォルダー | Dのwarning: `unknown plugin-root entry` | 警告だけで通常は継続 | [plugins/lifecycle.py:135](../../../src/image_downloader/plugins/lifecycle.py#L135) |
| PLG10 | root/種別フォルダーの列挙時のPermissionError等、個別try外のI/O例外 | 外部例外 → U | OS理由・対象フォルダー・例外型は消える | [plugins/lifecycle.py:133](../../../src/image_downloader/plugins/lifecycle.py#L133) |

## プラグイン設定と実行対象の整合性

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| SET01 | auth.yamlやplugin-settingsに存在しないID。`plugin_settings contains unknown plugin ID: <id>` | C | 具体ID、設定元、読込失敗との関係は残らない | [plugins/runtime.py:188](../../../src/image_downloader/plugins/runtime.py#L188) |
| SET02 | builtinにconfig/enabled等の非対応設定 | `core.generic-html accepts only auth_access and host_groups in plugin_settings` → C | 詳細なし | [plugins/runtime.py:191](../../../src/image_downloader/plugins/runtime.py#L191) |
| SET03 | image processorにauth_access/host_groups | `image processor <id> cannot declare auth_access or host_groups` → C | 詳細なし | [plugins/runtime.py:203](../../../src/image_downloader/plugins/runtime.py#L203) |
| SET04 | chainのprocessorが存在しない、種別違い、import後に除外 | `configured image processor is unavailable: <id>` → C | どのprocessorか分からない | [plugins/runtime.py:209](../../../src/image_downloader/plugins/runtime.py#L209) |
| SET05 | transport metadata accessのprocessor/siteが不在 | `transport metadata processor/site plugin is unavailable: <id>` → C | 詳細なし | [plugins/runtime.py:218](../../../src/image_downloader/plugins/runtime.py#L218) |
| SET06 | プラグイン設定上書きが利用不可または未選択のIDを対象 | `runtime plugin config targets an unavailable/unselected plugin: <id>` → C | 利用者の誤指定でもargument_errorではない | [plugins/runtime.py:348](../../../src/image_downloader/plugins/runtime.py#L348) |
| SET07 | download policy上書きが未選択IDを対象 | `runtime download policy targets an unselected plugin: <id>` → C | 詳細なし | [plugins/runtime.py:303](../../../src/image_downloader/plugins/runtime.py#L303) |
| SET08 | 認証上書きが選択site plugin以外を対象 | `authentication change must target the selected site plugin` → C | 対象IDは表示されない | [credentials/overrides.py:56](../../../src/image_downloader/credentials/overrides.py#L56) |
| SET09 | 上書きがmappingでない、download policy最終値が不正 | `runtime plugin override must be a mapping`等 → C | 通常CLIは前段で型検証するため、主にライブラリ呼出しや異常な内部値で到達 | [plugins/runtime.py:238](../../../src/image_downloader/plugins/runtime.py#L238) |
| SET10 | 明示したsite pluginが不在・無効・種別違い・読込除外 | `requested site plugin is unavailable: <id>` → C | 不在、disabled、import不良を区別できない | [plugins/runtime.py:459](../../../src/image_downloader/plugins/runtime.py#L459) |
| SET11 | 明示pluginとfallbackの同時指定、forceなのにIDなし | 内部の`explicit plugin selection cannot be combined with fallback_override`等 → C | 通常CLIでは事前ARGで拒否。API/内部値での最終防御 | [application/requests.py:23](../../../src/image_downloader/application/requests.py#L23) |

## 実行環境とサービスの初期化

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| ENV01 | 通知有効だがdelivery methodなし | `enabled notification categories require at least one delivery method` → C | 通知設定という情報が消える | [observability/notification_delivery.py:106](../../../src/image_downloader/observability/notification_delivery.py#L106) |
| ENV02 | desktop通知の追加依存がない | `desktop notification requires image-downloader[notify]` → C | 必要な追加インストールが表示されない | [observability/notification_delivery.py:109](../../../src/image_downloader/observability/notification_delivery.py#L109) |
| ENV03 | email通知のsmtp_host/from/to不足 | `email notification requires smtp_host, from, and to` → C | 不足項目が消える | [observability/notification_delivery.py:111](../../../src/image_downloader/observability/notification_delivery.py#L111) |
| ENV04 | SMTP資格情報を使うがTLS無効 | `SMTP authentication requires TLS; enable notification.email.use_tls` → C | 対処方法が消える | [observability/notification_delivery.py:97](../../../src/image_downloader/observability/notification_delivery.py#L97) |
| ENV05 | HTTPクライアント生成時の不正proxy、任意依存不足等 | ValueError/ImportError等 → U | proxy設定不備でもconfiguration_errorに分類しない | [transport/gateway.py:116](../../../src/image_downloader/transport/gateway.py#L116) |
| ENV06 | debug.logの親作成・open失敗 | PermissionError/FileExistsError等 → U。StorageSafetyErrorなら専用コード | コア外例外の型とOS理由は消える | [observability/log_sinks.py:58](../../../src/image_downloader/observability/log_sinks.py#L58) |
| ENV07 | 初回ユーザー設定の自動保存に失敗 | N: `warning: could not create initial user configuration: <例外本文>` | 主処理は継続。通常のErrorInfoと違いstr(exc)を直接使用する別経路 | [commands/setup.py:107](../../../src/image_downloader/commands/setup.py#L107) |
| ENV08 | 初期化の巻戻し処理で別の失敗 | N: `warning: runtime initialization cleanup failed (<resource>)` | 主エラーを維持し、巻戻しの例外本文は出さない | [application/construction.py:19](../../../src/image_downloader/application/construction.py#L19) |

## プラグイン選択とフックの呼出し

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| RUN01 | 一致なし、fallback不可、builtin不在 | `no enabled site plugin matched and generic fallback is disabled` / `generic fallback is unavailable`等 → P | 候補の不一致理由や読込み診断なし | [plugins/runtime.py:114](../../../src/image_downloader/plugins/runtime.py#L114) |
| RUN02 | manifest priorityとcatalog priorityを比較しても同順位 | `plugin priority conflict for URL` → P | 競合IDもpriorityも残らない。manifest ID重複のCとは別 | [plugins/runtime.py:131](../../../src/image_downloader/plugins/runtime.py#L131) |
| RUN03 | 明示指定pluginがURLに一致しない | `requested plugin did not match URL` → P | 不一致という説明が消える | [plugins/runtime.py:474](../../../src/image_downloader/plugins/runtime.py#L474) |
| RUN04 | matches/validate_config/output_format_values/auth_flow/inspect等の一般例外 | ValueError等 → `plugin hook failed (plugin=<id>, hook=<hook>)` → P | 元の理由、id、hookが最終出力から消える | [plugins/plugin_invoker.py:102](../../../src/image_downloader/plugins/plugin_invoker.py#L102) |
| RUN05 | フックが公開ConfigurationError/AuthenticationError等を直接raise | フック境界では維持し、最終表示はC/A等。DiagnosticがあればV等 | 元の公開例外のcodeは保持するが、本文は自動表示しない | [plugins/plugin_invoker.py:105](../../../src/image_downloader/plugins/plugin_invoker.py#L105) |
| RUN06 | matchesがbool以外、validate_configがNone以外 | `plugin match hook must return bool` / `validate_config must return None` → P | 契約違反の説明とhookが消える | [plugins/plugin_invoker.py:191](../../../src/image_downloader/plugins/plugin_invoker.py#L191) |
| RUN07 | output_format_valuesの型・キー・値が不正 | `output_format_values must return Mapping[str, str]`等 → P | どの出力変数が不正か残らない | [plugins/plugin_invoker.py:196](../../../src/image_downloader/plugins/plugin_invoker.py#L196) |
| RUN08 | auth_flowが現行AuthFlow契約を満たさない | `auth_flow must return new AuthFlow or None; ...` → P | 移行の説明とhookが消える | [plugins/plugin_invoker.py:258](../../../src/image_downloader/plugins/plugin_invoker.py#L258) |
| RUN09 | inspectがDownloadManifest以外、chapter/image/metadata/publication/plugin_data不正 | `inspect must return DownloadManifest` / `inspect returned ... chapters[n]...`等 → P | plugin ID、要素位置、違反項目が消える。DTO生成中のTypeError等はRUN04経由 | [plugins/plugin_validation.py:46](../../../src/image_downloader/plugins/plugin_validation.py#L46) |
| RUN10 | 許可しない空manifest/空画像一覧 | `plugin returned an empty manifest` / `plugin returned an empty image list` → P | 空結果であることが消える | [application/download_executor.py:246](../../../src/image_downloader/application/download_executor.py#L246) |
| RUN11 | create_image_requestが例外、RequestSpec/ImageFetchRequestの返値・URL等が不正 | フック変換/返値検証 → P。画像GETの前に起こる | fatal伝播時は`stage=image_fetch`、`transport=failed`等が付く。本文とhookは復元しない | [plugins/plugin_invoker.py:269](../../../src/image_downloader/plugins/plugin_invoker.py#L269) |
| RUN12 | 設定にORIGINAL、CLIでimage_qualityを指定 | V: `output.image_format ORIGINAL cannot be combined with image_quality; override the format with JPEG, PNG, or WEBP` | `field=output.image_format`。この条件は具体文が維持される | [application/requests.py:49](../../../src/image_downloader/application/requests.py#L49) |

## 認証宣言とendpointの解決

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| AUTH01 | host_groupsの型、名前、host、不在参照、空参照、展開不正、旧allowed_hosts | HostGroupError → V。下の固定文一覧を参照 | `kind=host_groups_<kind>`, field/group/plugin_id/reference_field等 | [diagnostics.py:44](../../../src/image_downloader/diagnostics.py#L44) |
| AUTH02 | auth originの参照、wildcard、構造不正、認証site範囲の重複 | AuthOriginError → V。下の固定文一覧を参照 | `kind=auth_origins_<kind>`, field/plugin_id/source等 | [credentials/access.py:49](../../../src/image_downloader/credentials/access.py#L49) |
| AUTH03 | config変数未定義、配列展開後のorigin不正、endpoint宣言競合 | ValueError → `endpoints.<name>.origin: <reason>`等のConfigurationError → C | endpoint名、変数名、展開失敗の理由が消える | [transport/endpoint_rules.py:48](../../../src/image_downloader/transport/endpoint_rules.py#L48) |
| AUTH04 | 接続スキーマの検証失敗 | ValidationError → V。ただし後段のexpanded宣言競合はC | fieldと許可された制約文。任意のvalidator本文は出さない | [plugins/runtime.py:287](../../../src/image_downloader/plugins/runtime.py#L287) |
| AUTH05 | auth_accessの一般的な値エラー | `invalid plugin auth_access configuration` → C。Pydantic/HostGroup系の診断がある経路とは異なる | 詳細なし | [application/site_operation.py:167](../../../src/image_downloader/application/site_operation.py#L167) |
| AUTH06 | request originがユーザー許可外、または作者のsession宣言なし | 診断付きAuthScopeError: `request origin is outside the user's auth_access site group` / `request origin is undeclared or not declared for session authentication` | code=`auth_scope_error`, exit=2, plugin_id/field/kind | [transport/auth.py:175](../../../src/image_downloader/transport/auth.py#L175) |
| AUTH07 | session endpointにAuthFlowなし、REQUIREDなのにflowなし/auth:none、予約operationを変更、applyでorigin/authを変更等 | 診断なしAuthScopeError → `error [auth_scope_error]: request origin has no compatible authentication declaration` | 個別の契約違反は消える。AUTH06と同じcodeでmessageだけ違う | [transport/auth.py:91](../../../src/image_downloader/transport/auth.py#L91) |
| AUTH08 | 認証hookから通常requestsへ再入、同期処理で資格情報要求、initializeから通信等 | AuthReentryError → `error [auth_reentry_error]: authentication hooks must use AuthContext.requests` | exit=4。再入・資格情報phase違反・initialize通信を統合 | [transport/auth.py:128](../../../src/image_downloader/transport/auth.py#L128) |
| AUTH09 | 資格情報の配信deny、参照未設定、保存先にsecretなし | 専用コード: `credential_access_denied` / `secret_not_found` | exit=3。文言は下の全コード表。secret名や保存先は出さない | [credentials/plugin_secrets.py:26](../../../src/image_downloader/credentials/plugin_secrets.py#L26) |
| AUTH10 | login deny、非対話で承認が必要、verify UNKNOWN | 専用コード: `login_denied` / `login_approval_required` / `auth_state_unknown` | exit=3。個別メッセージは下の全コード表 | [transport/auth.py:290](../../../src/image_downloader/transport/auth.py#L290) |
| AUTH11 | 認証更新上限、非冪等リクエストの再試行不許可、任意のAuthenticationError | 内部理由 → A | refresh上限とretry設定の違いが消える | [transport/operation.py:186](../../../src/image_downloader/transport/operation.py#L186) |
| AUTH12 | auth hookの返値がAuthLease/AuthVerification/AuthDecisionでない | 契約検証 → P | どのauth hook、返値型かは消える | [plugins/plugin_invoker.py:412](../../../src/image_downloader/plugins/plugin_invoker.py#L412) |
| AUTH13 | Cookieロードの復号・形式エラー | VaultError等の既知AuthenticationErrorは維持。それ以外は`encrypted cookie file cannot be decrypted`のAuthenticationError → A | Cookie形式の不良理由は消える。vault専用コードは下表 | [storage/cookies.py:61](../../../src/image_downloader/storage/cookies.py#L61) |
| AUTH14 | 保管庫未初期化、OS鍵なし、keyring不対応、破損、未完了状態、アクセス拒否等 | VaultError → `vault_<kind>`と固定の具体的分類文 | exit=3。OSの詳細や暗号処理の原文は出さない。検査パスのConfigurationErrorはCとなる場合あり | [credentials/vault.py:95](../../../src/image_downloader/credentials/vault.py#L95) |

## ページ取得と最初の画像リクエストの周辺

| 項目 | 発生条件と内部の説明 | 変換と通常表示 | JSONに残る情報 | 主な発生元 |
| --- | --- | --- | --- | --- |
| HTTP01 | DNS、接続、TLS、read/write/pool timeout等のhttpx.TransportError | リトライ後にHttpTransportError → `error [http_transport_error]: HTTP transport failed` | exit=1。DNS/TLS/timeout種別・試行回数・元例外は残らない | [transport/gateway.py:239](../../../src/image_downloader/transport/gateway.py#L239) |
| HTTP02 | HTTP 4xx/5xxが最終応答 | HttpStatusError → `error [http_status_error]: HTTP server returned an error response` | exit=1。`http_status`と安全化した`response_url`はJSONに残るが通常行には出ない | [transport/operation.py:203](../../../src/image_downloader/transport/operation.py#L203) |
| HTTP03 | redirect上限超過、bodyありでcross-originへredirect | RedirectPolicyError → `error [redirect_policy_error]: HTTP redirect violates the configured policy` | exit=1。response_url/http_statusはJSON。redirect_urlと個別理由は自動出力しない | [transport/gateway.py:282](../../../src/image_downloader/transport/gateway.py#L282) |
| HTTP04 | 認証redirectがHTTPへdowngrade、許可origin外、宣言なし | AuthScopeError → AUTH07の固定文 | exit=2。redirect原因の区別なし | [transport/gateway.py:359](../../../src/image_downloader/transport/gateway.py#L359) |
| HTTP05 | 応答がmax_response_bytesを超える | ResponseSizeLimitError → `error [response_size_limit_error]: HTTP response exceeds the configured byte limit` | exit=1。response_url/http_statusはJSON。limit_bytesは自動出力しない | [transport/gateway.py:381](../../../src/image_downloader/transport/gateway.py#L381) |
| HTTP06 | HTTP(S)以外の要求、SSE要求またはSSE応答 | UnsupportedSiteFeatureError → `error [unsupported_site_feature]: site requires an unsupported feature` | exit=4。非対応機能の名称が消える | [transport/gateway.py:442](../../../src/image_downloader/transport/gateway.py#L442) |
| HTTP07 | request URLのscheme/host/portが不正 | `request URL must be absolute HTTP(S)`等 → C。PluginInvokerのRequestSpec検証ではPとなる経路もある | URLのどの部分が不正か消える | [transport/metadata.py:40](../../../src/image_downloader/transport/metadata.py#L40) |
| HTTP08 | httpxの一般的なInvalidURL/ValueError等がTransportErrorのcatch外 | inspect等のhook内ならRUN04を経てP。コア境界へ直接伝播すればU | 発生箇所により最終コードも変わる | [transport/gateway.py:310](../../../src/image_downloader/transport/gateway.py#L310) |
| OUT01 | 最初のchapterディレクトリを作れない | 一般OSErrorはU。StorageSafetyErrorは`storage_safety_error`。パス長診断は下表 | ファイルがdirectory位置にある例でUを再現。画像通信前に発生する | [observability/chapter_reporter.py:49](../../../src/image_downloader/observability/chapter_reporter.py#L49) |
| OUT02 | 保存先の相対パス逸脱・リンク・途中差替え | `error [storage_safety_error]: storage operation would escape its trusted root` | exit=1。unsafe component、link、差替え等の詳細は統合 | [storage/filesystem.py:208](../../../src/image_downloader/storage/filesystem.py#L208) |
| OUT03 | 付随ファイルや保存のlock timeout、競合、unique名枯渇 | 専用コードは下表。付随ファイル内ではNへ格納 | first image前にも付随ファイル保存経由で到達。主処理停止とは限らない | [output/output_allocator.py:156](../../../src/image_downloader/output/output_allocator.py#L156) |
| OUT04 | 付随ファイルの宣言・hook・spec・受信・保存・callbackの失敗 | N: AdditionalFileOutcomeへ記録し原則継続。ErrorInfoで固定文へ変換 | `execution.result.additional_files[].error`。Diagnosticの具体文を読むCLI用_payloadを通らない | [application/additional_files.py:88](../../../src/image_downloader/application/additional_files.py#L88) |
| OUT05 | 診断ログ書込みが失敗 | N: `warning: diagnostic logging failed; saved files are unchanged` | ログ原因は出さない。debug.logの初期open失敗ENV06とは別 | [observability/diagnostic_safety.py:12](../../../src/image_downloader/observability/diagnostic_safety.py#L12) |

## 具体文が維持されるhost groupとauth originの全分類

| details.kind | 通常表示のmessage |
| --- | --- |
| `host_groups_legacy` | `allowed_hosts was removed; define host_groups.<name> and reference it explicitly` |
| `host_groups_mapping` | `host_groups must be a mapping of names to DNS hostname arrays` |
| `host_groups_name` | `host group names must match [a-z][a-z0-9_]{0,63}` |
| `host_groups_array` | `each host group must be a DNS hostname array` |
| `host_groups_host` | `host groups must contain only concrete DNS hostnames` |
| `host_groups_undefined` | `referenced host group is not defined` |
| `host_groups_empty` | `referenced host group must not be empty` |
| `host_groups_reference` | `host group references must use host_groups.<name>` |
| `host_groups_arrays` | `an origin template may contain at most one array reference` |
| `host_groups_expansion` | `host group expansion must produce a valid origin` |
| `auth_origins_reference` | `auth origins may reference only host_groups.<name>` |
| `auth_origins_array` | `an origin template may contain only one host group reference` |
| `auth_origins_invalid` | `auth origin must be an HTTP(S) origin without userinfo, path, query or fragment` |
| `auth_origins_wildcard` | `auth wildcard must be HTTPS with one complete leftmost wildcard label and a registrable base` |
| `auth_origins_overlap` | `authentication site ranges must not overlap` |

通常行の先頭はすべて`error [configuration_error]:`。元のhost値やorigin文字列を表示せず、コアで定義した固定文と安全な構造情報を維持している。

## 公開例外ごとの固定メッセージ

起動後にも使われる公開例外を含む全分類の実際の描画結果。`ImageDecodeError`等の画像取得後の分類は、開始前の発生条件数には含めない。専用workflowラッパー2種は通常causeへ展開するため省略した。

| 入力例外 | code | 通常表示のmessage | 終了コード |
| --- | --- | --- | --- |
| `ImageDownloaderError` | `image_downloader_error` | `image downloader operation failed` | 1 |
| `WorkflowRetryTimeoutError` | `workflow_retry_timeout` | `workflow retry time limit was reached` | 1 |
| `ConfigurationError` | `configuration_error` | `configuration is invalid` | 2 |
| `ArgumentError` | `argument_error` | `command-line arguments are invalid` | 2 |
| `PluginError` | `plugin_error` | `plugin operation failed` | 4 |
| `UpdateCheckUnsupportedError` | `update_check_unsupported` | `selected plugin does not support update checks` | 4 |
| `UnsupportedSiteFeatureError` | `unsupported_site_feature` | `site requires an unsupported feature` | 4 |
| `AuthenticationError` | `authentication_error` | `authentication failed` | 3 |
| `AuthScopeError` | `auth_scope_error` | `request origin has no compatible authentication declaration` | 2 |
| `AuthReentryError` | `auth_reentry_error` | `authentication hooks must use AuthContext.requests` | 4 |
| `AuthStateUnknownError` | `auth_state_unknown` | `authentication state could not be verified` | 3 |
| `CredentialAccessDeniedError` | `credential_access_denied` | `credential delivery is denied for this site` | 3 |
| `LoginDeniedError` | `login_denied` | `login or credential renewal is denied for this site` | 3 |
| `LoginApprovalRequiredError` | `login_approval_required` | `login requires approval; configure auth_access for unattended use` | 3 |
| `SecretNotFoundError` | `secret_not_found` | `required secret was not found` | 3 |
| `VaultError` | `vault_missing` | `credential vault is not initialized` | 3 |
| `VaultError` | `vault_key_missing` | `credential vault master key is missing` | 3 |
| `VaultError` | `vault_access` | `credential vault cannot be accessed` | 3 |
| `VaultError` | `vault_backend` | `a supported secure OS keyring backend is required` | 3 |
| `VaultError` | `vault_corrupt` | `credential vault data cannot be authenticated` | 3 |
| `VaultError` | `vault_format` | `credential vault format is unsupported` | 3 |
| `VaultError` | `vault_scope` | `credential vault data belongs to a different scope` | 3 |
| `VaultError` | `vault_pending` | `credential vault operation is incomplete; resume the operation` | 3 |
| `VaultError` | `vault_rotation` | `credential vault key rotation requires vault rotate-key --resume` | 3 |
| `VaultError` | `vault_no_rotation` | `credential vault has no key rotation to resume` | 3 |
| `VaultError` | `vault_size` | `credential vault input exceeds the size limit` | 3 |
| `VaultError` | `vault_input` | `credential vault input is invalid` | 3 |
| `VaultError` | `vault_destination` | `credential vault restore requires an empty destination` | 3 |
| `VaultError` | `vault_exists` | `credential vault backup destination already exists` | 3 |
| `RequestError` | `request_error` | `HTTP request failed` | 1 |
| `HttpTransportError` | `http_transport_error` | `HTTP transport failed` | 1 |
| `HttpStatusError` | `http_status_error` | `HTTP server returned an error response` | 1 |
| `RedirectPolicyError` | `redirect_policy_error` | `HTTP redirect violates the configured policy` | 1 |
| `ResponseSizeLimitError` | `response_size_limit_error` | `HTTP response exceeds the configured byte limit` | 1 |
| `ImageProcessingError` | `image_processing_error` | `image processing failed` | 1 |
| `ImageDecodeError` | `image_decode_error` | `image data cannot be decoded` | 1 |
| `UnsupportedImageFormatError` | `unsupported_image_format` | `image format is unsupported` | 1 |
| `ImageContentTypeError` | `image_content_type_error` | `image response has a non-image content type` | 1 |
| `ImageMimeMismatchError` | `image_mime_mismatch` | `declared image MIME does not match image data` | 1 |
| `ImageDimensionLimitError` | `image_dimension_limit_error` | `image dimensions exceed the configured pixel limit` | 1 |
| `ImageWorkerError` | `image_worker_error` | `image worker process failed` | 1 |
| `ImageProcessorClosedError` | `image_processor_closed` | `image processor is closed` | 1 |
| `StorageError` | `storage_error` | `storage operation failed` | 1 |
| `WorkflowPlanLogError` | `workflow_plan_log_error` | `workflow execution plan could not be saved` | 1 |
| `OutputAllocationError` | `output_allocation_error` | `could not allocate a unique output filename` | 1 |
| `ExistingFileConflictError` | `existing_file_conflict` | `output file already exists and existing-file=error prevents overwrite` | 1 |
| `UpdateStateError` | `update_state_error` | `update state is invalid or cannot be read` | 1 |
| `WorkflowStateFormatError` | `workflow_state_format_error` | `workflow.json uses the obsolete completed format; recreate it with status records` | 1 |
| `WorkflowStateConflictError` | `workflow_state_conflict_error` | `workflow state changed during confirmation; rerun the command and confirm the new plan` | 1 |
| `StorageSafetyError` | `storage_safety_error` | `storage operation would escape its trusted root` | 1 |
| `InterProcessLockError` | `interprocess_lock_error` | `inter-process lock operation failed` | 1 |
| `ValueError` | `unexpected_runtime_error` | `an unexpected runtime failure occurred` | 1 |

`StorageError`そのものにはパス長診断の例外があり、次の具体文を表示する。`StorageSafetyError`等のサブクラス一般へ適用する仕組みではない。先頭は`error [storage_error]:`、終了コードは1。

| パス長診断 | 通常表示のmessage |
| --- | --- |
| `component` | `A file or directory name exceeds the filesystem limit. Shorten the output name or configured path.` |
| `path` | `The storage path exceeds a path length limit. Use a shorter --output-dir for downloads or storage.data_root for profile data; on Windows, check long-path support.` |
| `possible` | `The parent directory exists, but creation failed on a long Windows path. A path length limit may be responsible. Use a shorter --output-dir or storage.data_root and check Windows long-path support.` |
## 通常表示とJSONとログの違い

| 出力先 | 具体的な情報が残る条件 | 限界 |
| --- | --- | --- |
| 通常の末尾エラー | Diagnostic付き、または専用code自体が具体的な分類文を持つ | `details`も通常のcause-chainも表示しない |
| `--json`の`execution.error` | Diagnosticの`message/details`、HTTP status、応答URL、画像処理stage等 | Diagnosticなしの本文は同じ共通文言。元のPython例外名も外部例外ならUnknownError |
| `doctor --json` | `execution.result.plugins[].detail`で探索・検証・importの診断を見る | prepareより前の重複ID・unknown ID等で失敗すると結果自体を返せない。import wrapper以前のcauseは復元しない |
| 通常の`doctor` | 成功して診断レポートまで進めば`plugin diagnostics:`以下にdetail | unhealthyでも`execution.error`なし・exit=4の場合がある |
| `plugin list --json` | `execution.result.diagnostics[].detail`と`catalog_warning` | クラスのimportやサイト選択を検証しない。診断の失敗があってもexit=0の場合がある |
| 通常の`plugin list` | catalogの一覧 | diagnosticsを通常表示へ印字しない |
| debug.log | DownloadExecutor内の失敗では`logger.error_detail()`が現在の例外のマスク済み本文を書く | 設定解決・registry構築など、それ以前の失敗にはloggerがない。通常のcause-chainまでは辿らない |
| 付随ファイルの結果 | AdditionalFileOutcome.errorのcode/reasonと一部HTTP情報 | `error_info_for()`を使い、CLIのDiagnostic具体化は行わない。失敗しても画像処理を継続しうる |
| 通知とイベント | 安定したcode/reason、許可済み属性 | CLI専用の具体文を共有ErrorInfoへ逆流させない現行設計 |

`reason`を固定したまま安全な`message/details`を追加する既存の経路があるため、すべての例外に`str(error)`を直接表示する修正は不要。現在のデータ流では「安全な具体化が未付与」「途中で説明を短縮」「別の診断格納先へ移動」「画面が構造化詳細を表示しない」を分けて扱う必要がある。

## 再現結果

以下は隔離したCLIの実処理経路と`CommandOutcome.finish()`を通した結果。JSON列は同一Outcomeの`payload()`を確認した。再現データには入力、例外チェーン、通常出力、JSONの全体を保存した。表中の内部説明は作成した模擬入力の値であり、実ユーザーの設定値ではない。

| 再現ケース | 内部の例外と説明 | 通常表示 | JSONの追加情報 | 終了コード |
| --- | --- | --- | --- | --- |
| unknown-plugin-id | `ConfigurationError`: `plugin_settings contains unknown plugin ID: com.example.missing` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| duplicate-plugin-id | `ConfigurationError`: `duplicate plugin manifest ID` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| configuration-version | `ConfigurationError`: `configuration format 2 is required; use 'config migrate'` | `error [configuration_error]: configuration format 2 is required; use 'config migrate'` | `details` | 2 |
| configuration-syntax | `ParserError`: `while parsing a flow node expected the node content, but found '<stream end>'   in "<unicode string>", line 3, column 1:          ^` → `ConfigurationError`: `configuration YAML syntax is invalid` | `error [configuration_error]: configuration YAML syntax is invalid` | `details` | 2 |
| configuration-duplicate-key | `DuplicateYamlKeyError`: `YAML mapping contains a duplicate explicit key` → `ConfigurationError`: `configuration YAML contains a duplicate explicit key` | `error [configuration_error]: configuration YAML contains a duplicate explicit key` | `details` | 2 |
| configuration-root | `ConfigurationError`: `configuration root must be a mapping` | `error [configuration_error]: configuration root must be a mapping` | `details` | 2 |
| configuration-unknown-field | `ConfigurationError`: `configuration contains an unsupported field` | `error [configuration_error]: configuration contains an unsupported field` | `details` | 2 |
| configuration-constraint | `ValidationError`: `1 validation error for default[constrained-int]   Input should be greater than or equal to 1 [type=greater_than_equal, input_value=0, input_type=int]     For further information visit https://errors.pydantic.dev/2.13/v/greater_than_equal` → `ConfigurationError`: `network.request_concurrency must be greater than or equal to 1` | `error [configuration_error]: network.request_concurrency must be greater than or equal to 1` | `details` | 2 |
| configuration-model-constraint | `ValidationError`: `1 validation error for AppConfig network   Value error, pool_max_idle_connections must not exceed pool_max_connections [type=value_error, input_value={'request_concurrency': 8...-downloader/0.0.0.1b0'}}, input_type=dict]     For further information visit https://errors.pydantic.dev/2.13/v/value_error` → `ConfigurationError`: `network pool_max_idle_connections must not exceed pool_max_connections` | `error [configuration_error]: network pool_max_idle_connections must not exceed pool_max_connections` | `details` | 2 |
| configuration-layer | `ConfigurationError`: `field is not allowed in this application document` | `error [configuration_error]: field is not allowed in this application document` | `details` | 2 |
| configuration-migration-marker | `ConfigurationError`: `configuration migration is incomplete` | `error [configuration_error]: configuration migration is incomplete` | `details` | 2 |
| configuration-old-sites | `ConfigurationError`: `legacy site layout is not supported; use 'config migrate'` | `error [configuration_error]: legacy site layout is not supported; use 'config migrate'` | `details` | 2 |
| configuration-invalid-plugin-filename | `ConfigurationError`: `plugin setting filename must be a reverse-DNS ID` | `error [configuration_error]: plugin setting filename must be a reverse-DNS ID` | `details` | 2 |
| configuration-invalid-utf8 | `UnicodeDecodeError`: `'utf-8' codec can't decode byte 0xff in position 0: invalid start byte` → `ConfigurationError`: `configuration file cannot be read as UTF-8` | `error [configuration_error]: configuration file cannot be read as UTF-8` | `details` | 2 |
| configuration-is-directory | `ConfigurationError`: `--config must point to a configuration file, not a directory` | `error [configuration_error]: --config must point to a configuration file, not a directory` | `details` | 2 |
| configuration-is-missing | `ConfigurationError`: `configuration file not found; create it with 'config init'` | `error [configuration_error]: configuration file not found; create it with 'config init'` | `details` | 2 |
| data-root-is-file | `ConfigurationError`: `storage.data_root must be a directory without links or reparse points: <fixture-root>\data-root-is-file\data` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| plugin-root-is-file | `ConfigurationError`: `plugins.root must be a directory without links or reparse points: <fixture-root>\plugin-root-is-file\file-root` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| catalog-invalid-strict | `ValueError`: `schema` → `ConfigurationError`: `plugin catalog is invalid` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| manifest-invalid-selected | `ConfigurationError`: `requested site plugin is unavailable: com.example.gallery` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| plugin-import-failed-selected | `ConfigurationError`: `requested site plugin is unavailable: com.example.gallery` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| no-plugin-match | `PluginError`: `no enabled site plugin matched and generic fallback is disabled` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| plugin-priority-conflict | `PluginError`: `plugin priority conflict for URL` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| plugin-match-value-error | `ValueError`: `specific match failure` → `PluginError`: `plugin hook failed (plugin=com.example.gallery, hook=matches)` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| plugin-validation-value-error | `ValueError`: `specific validation failure` → `PluginError`: `plugin hook failed (plugin=com.example.gallery, hook=validate_config)` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| plugin-validation-config-error | `ConfigurationError`: `specific configuration failure` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| plugin-inspect-value-error | `ValueError`: `specific inspect failure` → `PluginError`: `plugin hook failed (plugin=com.example.gallery, hook=inspect)` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| plugin-inspect-invalid-result | `PluginError`: `inspect must return DownloadManifest (plugin=com.example.gallery, hook=inspect)` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| plugin-empty-manifest | `PluginError`: `plugin returned an empty manifest` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| image-processor-unavailable | `ConfigurationError`: `configured image processor is unavailable: com.example.missing` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| transport-metadata-processor-unavailable | `ConfigurationError`: `transport metadata processor is unavailable: com.example.missing` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| builtin-plugin-invalid-setting | `ConfigurationError`: `core.generic-html accepts only auth_access and host_groups in plugin_settings` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| plugin-override-unavailable | `ConfigurationError`: `runtime plugin config targets an unavailable plugin: com.example.missing` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| endpoint-undefined-variable | `ValueError`: `undefined endpoint variable: config.missing` → `ConfigurationError`: `endpoints.api.origin: undefined endpoint variable: config.missing` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| auth-origin-invalid | `ValidationError`: `1 validation error for AuthDocument plugins.`com.example.gallery`.bindings.sample.origins   Value error, auth origin must be an HTTP(S) origin without userinfo, path, query or fragment [type=value_error, input_value=['https://example.test/path'], input_type=list]     For further information visit https://errors.pydantic.dev/2.13/v/value_error` → `ConfigurationError`: `auth origin must be an HTTP(S) origin without userinfo, path, query or fragment` | `error [configuration_error]: auth origin must be an HTTP(S) origin without userinfo, path, query or fragment` | `details` | 2 |
| host-group-undefined | `HostGroupError`: `referenced host group is not defined` → `ConfigurationError`: `referenced host group is not defined` | `error [configuration_error]: referenced host group is not defined` | `details` | 2 |
| image-request-hook-value-error | `ValueError`: `specific image request failure` → `PluginError`: `plugin hook failed (plugin=com.example.gallery, hook=create_image_request)` | `error [plugin_error]: plugin operation failed` | `stage`, `transport`, `image_url` | 4 |
| auth-session-no-flow | `AuthScopeError`: `endpoint declares session authentication but auth_flow returned None` | `error [auth_scope_error]: request origin has no compatible authentication declaration` | 共通5項目のみ | 2 |
| auth-flow-invalid | `PluginError`: `auth_flow must return new AuthFlow or None; migrate initialize/apply/classify_response/verify/refresh (plugin=com.example.gallery, hook=auth_flow)` | `error [plugin_error]: plugin operation failed` | 共通5項目のみ | 4 |
| output-root-is-file | `FileExistsError`: `[WinError 183] 既に存在するファイルを作成することはできません。: '<fixture-root>\\output-root-is-file\\data\\profiles\\default\\downloads'` | `error [unexpected_runtime_error]: an unexpected runtime failure occurred` | 共通5項目のみ | 1 |
| notification-no-method | `ConfigurationError`: `enabled notification categories require at least one delivery method` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| notification-email-missing | `ConfigurationError`: `email notification requires smtp_host, from, and to` | `error [configuration_error]: configuration is invalid` | 共通5項目のみ | 2 |
| http-client-invalid-proxy | `ValueError`: `Unknown scheme for proxy URL URL('unsupported://localhost')` | `error [unexpected_runtime_error]: an unexpected runtime failure occurred` | 共通5項目のみ | 1 |
| image-format-quality-conflict | `ConfigurationError`: `output.image_format ORIGINAL cannot be combined with image_quality; override the format with JPEG, PNG, or WEBP` | `error [configuration_error]: output.image_format ORIGINAL cannot be combined with image_quality; override the format with JPEG, PNG, or WEBP` | `details` | 2 |
| doctor-import-diagnostics | 例外は外へ伝播しない | 末尾の例外行なし | `execution.result`の診断一覧 | 4 |
| plugin-list-manifest-diagnostics | 例外は外へ伝播しない | 末尾の例外行なし | `execution.result`の診断一覧 | 0 |
| manifest-request-404 | `HttpStatusError`: `HTTP request failed: 404` | `error [http_status_error]: HTTP server returned an error response` | `response_url`, `http_status` | 1 |
| manifest-request-timeout | `ReadTimeout`: `sample timeout` → `HttpTransportError`: `HTTP transport failed after configured attempts` | `error [http_transport_error]: HTTP transport failed` | 共通5項目のみ | 1 |
| argument-unknown | `ArgumentError`: `unrecognized option: --unknown` | `error [argument_error]: unrecognized option: --unknown` | `details` | 2 |
| argument-missing | `ArgumentError`: `required argument missing: url` | `error [argument_error]: required argument missing: url` | `details` | 2 |
| argument-relative-root | `ConfigurationError`: `--plugin-root must be an absolute path` → `ArgumentError`: `--plugin-root requires an absolute safe directory path` | `error [argument_error]: --plugin-root requires an absolute safe directory path` | `details` | 2 |
| argument-invalid-choice | `ArgumentError`: `invalid value for --plugin-verification-override; choose from: bypass-all, bypass-catalog, bypass-signature` | `error [argument_error]: invalid value for --plugin-verification-override; choose from: bypass-all, bypass-catalog, bypass-signature` | `details` | 2 |

## 確認範囲と参照先

- 主一覧は97項目に分類した。同じ検証関数の入力値ごとの組合せを別件として数えてはいない。
- 隔離したCLI実行は52ケース、公開例外などの表示確認は53ケース。実サイトへの通信は行わず、HTTP送信はMockTransportで2件確認した。
- 既存テスト `tests/v3/cli/test_argument_diagnostics.py`、`test_json_errors.py`、`test_shutdown_diagnostics.py` は126件成功。
- [発生箇所索引](error-sites.md)には関連モジュールの明示的raiseを601箇所掲載した。共有関数のAPI専用防御や画像取得後の処理も含むため、すべてが通常CLIの開始前に独立して再現可能という意味ではない。
- [再現データ](reproductions.json)には模擬入力、内部例外、通常出力とJSONを収録した。再現用設定の絶対パスは`<fixture-root>`等へ置換した。
- 起動前のPython自体の`ModuleNotFoundError`や、import時の必須依存不足はCLIの例外境界より前に発生する場合がある。その場合はPythonのtracebackとなり、`error [code]: ...`の分類へ入らない。
- 任意の外部プラグインとOS・第三者ライブラリが作る全メッセージは有限個に列挙できない。一般例外をどの境界で捕捉するかをRUN04、PLG07、HTTP08、Uで示した。

## 修正対象を判断するための整理

今回と過去のID重複について最初に改善すべき箇所はSET01とPLG01。どちらもコアが既に原因を認識しており、安全なDiagnosticを付ける経路が欠けている。

同じ問題は、利用不可plugin/processor、priority競合、通知設定、endpoint変数展開にも存在する。プラグインフックの一般例外は、元の例外本文の安全性と、コアが把握できるplugin ID・hook名・契約違反の分類を分ける必要がある。探索やimportの失敗は、候補除外後のエラーに診断を関連付けないと原因を辿れない。

CLI表示とJSONに残す情報、ログ・通知の安全な分類文を分ける既存方針は維持できる。修正では、具体的なコア検出条件、途中の変換、最終描画のそれぞれで情報が残るかを確認する必要がある。


## 起動失敗に伴う終了処理と中断

| 条件 | 通常表示と終了コード | JSON |
| --- | --- | --- |
| 本処理と終了処理が両方失敗 | 本処理の例外を主エラーとして表示。追加で`warning: service cleanup failed; original failure is unchanged` | `execution.error`と`shutdown.error`に別々に保持 |
| 本処理成功後に終了処理だけ失敗 | 終了処理の例外型に応じた同じ変換規則で表示し、終了コードを決定 | エラーは`shutdown.error`。`execution.error`はnull |
| asyncioのキャンセル | 通常は終了コード130。末尾の例外行は出さない | statusはcancelled。Exceptionではないためerrorはnull |
| KeyboardInterrupt | mainで130を返す。通常の`error [code]`へ変換しない | 経路により共通JSONを出さない |
| SystemExit等の致命的なBaseException | 通常のException用一般化をせず伝播する | 一般エラーと同じJSON化を保証する経路ではない |

発生元: [CommandOutcomeの終了処理](../../../src/image_downloader/commands/outcome.py#L90)、[mainの中断処理](../../../src/image_downloader/commands/dispatch.py#L83)。初期化途中の巻戻しはENV08の別のwarningを使う。
