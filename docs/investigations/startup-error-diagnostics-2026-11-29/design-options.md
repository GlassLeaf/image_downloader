# 具体的なエラー説明を維持する改修案の比較

検討日: 2026年11月29日。[現状のエラー一覧](README.md)を前提に、機微情報の表示抑制を維持しながら、原因を特定できる説明をCLIへ届ける方法を比較する。

既存の`Diagnostic`を補完し、エラーの種別と公開可能な情報から具体文を生成する方式へ段階的に広げる案を推奨する。`code`・`reason`・終了コードと共有`ErrorInfo`の安全性は維持し、CLIの`message`と構造化された原因情報を改善する。例外の発生元、途中のラップや候補除外、最終表示の各段階で情報を保持する必要がある。

開始から終了までの追加調査で、この方針を全体へ適用するには結果DTO、独自の描画、process転送、履歴、主副エラー、補助処理にも対応が必要と分かった。[52経路の対応表と追加設計](lifecycle-analysis.md)を併せて参照する。

## 維持する情報と表示を抑制する情報

原因の説明まで捨てる必要はない。ただし、外部の例外本文には原因と入力値が一体になっていることがある。「任意の本文をすべて残す」と「名前や形式から秘密と判断できない値も出さない」を、自動の文字列マスクだけで同時に保証することはできない。

| 情報 | 推奨する扱い |
| --- | --- |
| コアが把握する検出条件 | 未知のID、ID重複、数値制約、通知依存不足などの具体文を保持する |
| 操作の文脈 | 設定解決、plugin import、選択、inspect、認証、画像リクエスト準備などを保持する |
| 公開可能な識別情報 | 現行の診断でも扱うplugin ID、コアの設定フィールド名、既知のhook名などを、型・形式・長さを検証して保持する |
| 設定元 | 現行の`configuration_source()`と同等のルールで、役割・許可されたファイル名・行・列を保持する |
| 型付けされた原因 | HTTP読込みtimeout、アクセス拒否、依存モジュール不足などを既知の例外型や数値から分類する |
| 入力値・認証情報・任意の設定キー・絶対パス | 現行の診断で抑制しているものは、新しい診断でも自動転載しない |
| 外部例外の任意本文とtraceback | 通常CLIへの一括公開を行わない。既存のマスク済みファイルログと区別する |

正規表現に一致することだけで、文字列が秘密ではないと証明できるわけではない。plugin IDのように既存仕様で公開識別子として扱う値と、単に英数字で構成された任意値を区別する。

## 改修案の比較

| 案 | 内容 | 原因の説明を残す範囲 | 既存の抑制との関係 | 変更と互換性 | 評価 |
| --- | --- | --- | --- | --- | --- |
| A 最後に例外本文をマスクする | `mask_log_text(str(error))`等を最終messageへ採用する | 最終例外の本文は広く残るが、途中で別文へ短縮された原因は戻らない | ログ向けマスクでは無名の秘密、入力値、絶対パスを取り切れず、現在より公開範囲が広がる | 実装量は小さい。多くのmessage契約と機微情報テストが変わる | 主方式には不適切 |
| B 既存Diagnosticを発生元で補完する | 一般の`ConfigurationError(...)`等を、具体文と安全なdetailsを持つ生成処理に置換する | コアが明示的に検出する条件に強い。wrapperと候補除外は追加対応が必要 | 生の例外本文を公開せず改善できる | 小さい単位で導入可能。code・例外クラスを維持しやすい | 最初の改善に適する |
| C 構造化した診断の定義と伝播を共通化する | 種別ごとの文面・引数型・公開規則を定義し、安全な原因と文脈を保持する | 発生元からCLIまで一貫して保持。既知の外部例外も分類できる | 公開する情報を明示できる。任意本文を扱う必要がない | 診断モデル・wrapper・loader・表示に変更。段階移行が必要 | 推奨する到達点 |
| D 条件ごとに例外サブクラスを増やす | DuplicatePluginIdError等を作り、各クラスに表示規則を持たせる | 明示的なコア条件は識別しやすい。外部例外と診断の伝播は別途必要 | クラス別の規則を設ければ抑制を維持可能 | 公開例外一覧・API文書・捕捉処理・テストへの変更が大きい | 回復処理が違う条件に限定して使う |
| E 詳細表示オプションやログだけを追加する | 通常表示を維持し、別モードで詳細を表示する | 通常実行の原因不明は残る。既に捨てた情報は復元できない | 生本文を出せば抑制が弱まる。安全な構造情報だけなら維持可能 | 表示機能は小さく追加できるが、情報保持の改修は依然必要 | 補助機能として検討 |

BとCは排他的ではない。先に重要な検出条件へ既存Diagnosticを付与し、その共通規則をCへまとめる進め方ができる。Dは表示の違いだけで例外クラスを増やすと、既存の`code`と`details.kind`に重複する分類を作ることになる。

## 最終段階の文字列マスクだけでは足りない理由

現在の[`mask_log_text()`](../../../src/image_downloader/privacy/log_safety.py#L41)は、機微な項目名、Bearer、URLのuserinfoやqueryなどを検出する。[`safe_log_text()`](../../../src/image_downloader/privacy/log_safety.py#L165)はさらに制御文字と長さを処理するが、任意本文を公開してよいかを判断する機能ではない。

模擬文字列で現在の動作を確認した結果は次のとおり。

| 模擬入力 | safe_log_textの結果 | 最終CLIに採用した場合の意味 |
| --- | --- | --- |
| `password=DEMO_VALUE_7QZ` | `password=[REDACTED]` | 名前付きの秘密は抑制できる |
| `DEMO_VALUE_7QZ` | 同じ文字列 | 名前のない値は秘密と判断できない |
| `failed reading C:/Users/demo-user/private-app/app.yaml` | 同じ文字列 | 診断が現在抑制する絶対パスまで出てしまう |
| `https://example.test/DEMO_VALUE_7QZ?token=DEMO_VALUE_7QZ` | pathは維持し、token値だけを抑制 | URLの任意箇所をすべて秘密として消す処理ではない |
| `invalid value input_value=DEMO_VALUE_7QZ` | 同じ文字列 | 検証例外に埋め込まれた入力値が残りうる |

同じ`DEMO_VALUE_7QZ`を本文に持つ`ConfigurationError`は、現在のCLIでは`configuration is invalid`となり、その値を出さない。Aはこの保護を変更する。

[`safe_url()`](../../../src/image_downloader/privacy/log_safety.py#L71)がHTTP診断のURLのpathを残す現行仕様を、一律に変える提案ではない。用途の異なるログ用・URL用・CLI用の規則を、同じ安全性の保証として扱わないという判断である。

また、importの`ModuleNotFoundError`が`PluginError("plugin entry import failed")`に変わった後では、最後の`str(error)`は既に一般化した文である。最終表示の改修だけではこの損失を防げない。[importの変換](../../../src/image_downloader/plugins/lifecycle.py#L313)、[フックの変換](../../../src/image_downloader/plugins/plugin_invoker.py#L102)。

## 推奨する診断データの構成

共有分類とCLI向けの説明を引き続き分離する。

| 要素 | 役割 |
| --- | --- |
| `code` | 既存の大分類。`configuration_error`、`plugin_error`等を維持する |
| `reason` | ログ・通知などで使う既存の安定した分類文を維持する |
| `details.kind` | `plugin_id_unknown`、`plugin_id_duplicate`、`http_read_timeout`等の具体的な原因を識別する |
| 文面定義 | コアで管理する種別ごとの説明。任意の例外本文や入力値から作らない |
| 型を制限した引数 | plugin ID、既知のhook、数値制約、設定元の役割など。許可されていない任意キーや値を除外する |
| 文脈 | 外側で何を実行していたか。内側の原因を付けても消さない |
| 関連する安全な原因 | wrapperの内側や候補除外時に確定した診断。生の例外チェーンとは別に保持する |

例えば`plugin_id_duplicate`は、文面とともに`plugin_id`および出現数の型を定義する。描画側がメッセージからIDを抽出するのではなく、重複を検出した箇所でIDと件数を取得する。既存の本文`duplicate plugin manifest ID`にはIDが含まれないため、表示側だけで具体化することはできない。

最初の実装では現在の`Diagnostic(message, details)`を利用できる。その場合でも、helperに任意文字列を渡せば安全になるわけではない。コアの固定した文面と明示した引数から生成し、共有する型検証を設ける。中期的には、文面定義と引数規則を一元化して、許可された種別から生成する。

不明な種別、不正な引数、描画時の失敗は、該当する値を非表示にして安全な分類文と既知の文脈へ戻す。診断の描画失敗で本来のエラーを置き換えない。

## 原因を途中で失わせない伝播

| 変換箇所 | 推奨する変更 | 注意点 |
| --- | --- | --- |
| コアの一般ConfigurationError | 発生時に具体的な種別、field、plugin IDなどを付与 | 本文に埋め込んだ値の後付け抽出をしない |
| Pydantic検証 | 自作validatorを構造化した原因種別へ対応させる | `errors()`のinputや任意のctx.error本文を公開しない。現在の安全なfieldの追跡を維持 |
| endpointの変数展開 | 未定義・値型不正・宣言競合を区別した診断を生成 | 解決後の値やユーザーが書いた任意originを本文へ転載しない |
| PluginInvoker | plugin ID、hook、失敗分類を付与し、既存の安全な診断を維持 | 公開例外クラスであることだけで本文を信頼しない |
| plugin importとprepare | 候補から除外するときにも安全な読込み失敗の情報を保存 | 診断を単なるdetail文字列だけに潰さない |
| 選択したpluginが利用不可 | 同じIDの読込み失敗が確定していれば関連原因を付加 | 無関係な候補の失敗を原因と断定しない。IDを確認できないmanifest不良は区別する |
| OS・HTTP等の既知例外 | 例外型、errno、winerror等から安全な分類を生成 | 任意の`str(error)`、要求ヘッダー、proxy文字列を流さない |
| 付随ファイルの結果 | ErrorInfoへ縮約する前に安全な診断を別途保持し、CLI結果へ反映 | 今の`safe_error()`の後では具体文が失われている。描画側だけでは直らない |
| 最終CLI描画 | 一つの診断モデルから通常表示とJSONを生成 | messageとdetailsが食い違わないようにする |

[`prepare()`](../../../src/image_downloader/plugins/runtime.py#L368)は候補を除外し、現在の[`PluginDiagnostic`](../../../src/image_downloader/plugins/lifecycle.py#L41)には主に文字列の`detail`を残す。この型は公開APIに含まれる。最初から既存の位置引数や必須フィールドを変えず、内部の読込み失敗記録を追加し、公開DTOへの変換を分離する方法が取りやすい。

[`AdditionalFiles.safe_error()`](../../../src/image_downloader/application/additional_files.py#L140)は共有`ErrorInfo`へ変換する。ここにはCLI専用の安全な診断を別途運ぶ設計が必要であり、共有`ErrorInfo.message`を一律に詳細化するだけの変更では、通知等への出力範囲まで変わる。

一般の`__cause__`や`__context__`を無条件に表示する案は採らない。コアが構成した安全な関連原因だけを対象にし、例えば深さ3・合計5件などの上限、循環検出、重複抑制を設ける。`raise ... from None`で意図的に隠した文脈や、保管庫の内部理由を復元して公開しない。

## 外部プラグインの説明をどこまで残せるか

コアで分かる情報と、プラグイン作者だけが分かる情報を区別する。

| 外部エラー | 推奨する既定表示 | 具体性の限界 |
| --- | --- | --- |
| 一般ValueErrorやRuntimeError | どのpluginのどのhookが失敗したかを表示 | 元の任意本文の一字一句を保護しつつ保持する保証はできない |
| 既知のHTTP・OS例外 | timeout、アクセス拒否等を分類し、hookなどの文脈を表示 | 認証値やOSの生本文は出さない |
| コアが生成した診断付き例外 | 安全な具体文と文脈を維持 | 既存の認証・設定診断を一般化し直さない |
| プラグイン固有の設定違反 | 将来的に宣言した診断種別と引数規則から表示 | 作者がAPIへ移行する必要がある |

例えば作者が「supported_hostsは空でないホスト名の配列である必要がある」と伝えたい場合、自由な実行時の本文をpublicとするだけでは抑制規則を維持できない。診断種別、固定した説明、公開可能な引数の型を宣言し、コアが解釈できる範囲で表示する拡張が考えられる。未対応のプラグインにも、先にplugin ID・hook・既知の失敗分類を出す改善は適用できる。

`ConfigurationError`はプラグインからもraiseできる。また、現在の`diagnostic_for()`は属性の型を確認するが、メッセージの安全性を再検証しない。したがって「公開例外クラスだから安全」「private属性に格納されているから安全」という判断はしない。[現行の参照処理](../../../src/image_downloader/diagnostics.py#L27)。

診断種別と引数の規則は、誤って機微情報を出さないための契約である。同一Pythonプロセスで動作するプラグイン全体を隔離する境界としては扱わない。

## 表示例

次は改修後の提案であり、現在の出力ではない。行・列は取得できる場合だけ付ける。

未知のIDでは、原因と設定元を通常表示にも残す。

```text
error [configuration_error]: plugin ID 'com.example.abc' is configured but unavailable
  source: app_auth:auth.yaml
  field: plugins.com.example.abc
```

ID重複は利用不可とは別の種別にする。

```text
error [configuration_error]: duplicate plugin manifest ID: com.example.c (2 manifests)
```

フック内の任意例外でも、コアが把握できる文脈は残す。

```text
error [plugin_error]: plugin 'com.example.a' failed in hook 'inspect'
```

元の原因を既知のHTTP読込みtimeoutとして安全に分類できれば、それを本文に使える。公開済みのHttpTransportErrorのcodeと終了コードは変えない。

```text
error [http_transport_error]: HTTP read timed out
  plugin: com.example.a
  hook: inspect
```

import失敗で候補から除外された後に、その同じIDを明示指定した場合には外側と内側の両方を示す。

```text
error [configuration_error]: requested plugin 'com.example.a' is unavailable
  cause: plugin import failed because a required module could not be imported
```

不足したmodule名を公開する場合は、その値も公開識別子として検証する規則を別途定める。任意のImportError本文を採用する変更にはしない。

JSONは既存のenvelopeを維持し、例えば次のように具体化する。

```json
{
  "code": "configuration_error",
  "reason": "configuration is invalid",
  "exception": "ConfigurationError",
  "message": "plugin ID 'com.example.abc' is configured but unavailable",
  "operation": "download",
  "details": {
    "kind": "plugin_id_unknown",
    "plugin_id": "com.example.abc",
    "field": "plugins.com.example.abc",
    "source": "app_auth:auth.yaml"
  }
}
```

関連原因をJSONへ追加する場合は、`details.causes`などの任意フィールドとしてschemaを明文化する。上の例にない新しいフィールドは、利用側が未知フィールドを許容するかも確認する。通常表示ではfield/source/行列と少数の関連原因を整形し、内部のmapping全体をdumpしない。

## 互換性と出力先の扱い

[`error_info_for()`](../../../src/image_downloader/exceptions.py#L462)は共有分類として維持し、[`_error_payload()`](../../../src/image_downloader/commands/errors.py#L25)と通常CLIの描画を中心に具体化する。現在のテストにも、診断付き引数エラーであっても共有ErrorInfoのmessageを分類文に保つ契約がある。[互換性テスト](../../../tests/v3/cli/test_argument_diagnostics.py#L292)。

| 対象 | 最初の導入での方針 |
| --- | --- |
| 公開例外クラス、既存code、reason、終了コード | 維持する。表示改善とエラー分類の変更を同時に行わない |
| CLIのmessage | 具体化を許容する。利用側は機械判定をcodeとkindで行う |
| CLIのdetails | 既存項目を維持し、新たな原因に任意の項目を追加する |
| 通常CLI | 説明だけでなく安全なfield/source/原因も表示するため、テキスト出力は変わる |
| ログと通知 | 既存の分類文と既存の機微情報抑制を維持。CLI向け詳細を一括で流し込まない |
| doctorとplugin list | 安全な構造化情報から診断を描画する方向へ揃える。公開PluginDiagnosticの形は互換性を確認しながら扱う |
| 既存のマスク済み詳細ログ | 通常CLIと役割を分けたまま維持する。新しく生のtracebackを既定で保存しない |

例えば不正proxyが今は`unexpected_runtime_error`になる点を直すなら、それは分類変更として別に扱う。同じ変更で急に終了コード1から2へ変える必要はない。既存codeのまま安全な診断を追加することは可能である。

## 全実行経路へ広げるための追加設計

B/Cの方針は継続できるが、例外へのDiagnostic付与と共通CLI描画だけで全経路を解決することはできない。

| 対象 | 追加する設計 | B/Cだけを例外に適用した場合の限界 |
| --- | --- | --- |
| 画像・inspect・workflow・付随ファイルの結果 | 例外から独立した安全な診断データをDTOへ保持 | ErrorInfo等へ縮約した時点で詳細が落ちる |
| 通常表示・JSON・履歴表示 | nested failuresや専用表示も共通の診断規則で描画 | workflow/stateがreasonを表示し、既存の安全なmessageも上書きする |
| 並列・終了・rollback | 主エラーとcause/peer/cleanup/recoveryを分けて保持 | 代表一件以外は残らず、後始末が主エラーを置換する箇所もある |
| workerと履歴 | process転送用codec、厳密な保存schema、集約キーの更新 | 現行Diagnosticはそのままpickleできず、履歴schemaは追加項目を拒否する |
| ログ・通知・履歴記録の失敗 | 壊れたloggerに依存しない上限付きのnotice経路 | 固定warningやFalseだけになり、安全な具体的原因も残らない |
| import前・最終出力・異常終了 | bootstrapと出力障害の方針を別設計 | 通常の例外捕捉境界へ到達しない。強制終了等には表示保証ができない |

この拡張でも、共有の分類、機微情報抑制、既存の取消し・fatalの意味、best effortで主処理を続ける契約は維持する。既に安全なmessageや公開属性がある場合も、任意の値をそのまま採用せず、種別と検証した引数から表示を生成する。

## 段階的な導入

次は開始前の改善の導入順である。全実行経路への適用では、[追加調査の修正優先順](lifecycle-analysis.md#修正の優先順)にある主副エラーの保護と、診断データを途中で落とさない基盤も優先する。

1. ID重複・未知ID・利用不可plugin/processor・priority競合・通知設定に既存Diagnosticを付け、通常表示に必要な構造情報を追加する。現状一覧のPLG01、SET01、SET04、SET10、RUN02、ENV01からENV04が優先対象となる。
2. 診断の種別・文面・引数規則を共通化し、endpoint展開と自作validatorを移行する。安全な具体文を用意できない場合の既存fallbackも残す。
3. wrapper、loaderの候補除外、既知のOS・HTTP例外で、文脈と安全な原因を保持する。付随ファイルなど、ErrorInfoへ縮約する経路も合わせる。
4. プラグイン固有診断のAPIを必要に応じて追加する。自由なpublic_messageを無条件採用する方式にはしない。

最初に全エラーを一斉に移行する必要はない。ただし、最後に例外本文を表示する暫定fallbackを入れると、未移行部分の保護が崩れる。未移行の未知エラーには固定文と取得済みの安全な文脈を使う。

## 検証で確認すること

表示改善と抑制維持を、同じケースに対して確認する。

- 未知IDとID重複で、原因・対象ID・利用できる設定元が通常表示とJSONに残る。
- コアで定義した制約、endpoint変数展開の失敗、通知設定の不足項目が、包括的なmessageへ再変換されない。
- hookのラップ後、importの候補除外後、付随ファイルの結果化後でも、安全な診断と外側の操作文脈が残る。
- password等の名前付き値に加え、名前なしの模擬秘密、Pydanticのinput、絶対パス、ヘッダー、Cookie、proxyの資格情報、任意の例外本文は、新しいCLI経路へ出ない。
- 正常な識別子と機微情報を混在させ、すべてを非表示にして合格するだけのテストにしない。具体的な原因と必要な識別情報が表示されることも同時に検証する。
- 不正な診断引数、未知のkind、循環した原因、長い入力、制御文字、例外の`__str__`が失敗するケースでも、表示処理が本来のエラーを置き換えない。
- 主エラーと終了処理エラーの優先順位、共有ErrorInfo、通知、既存code・終了コードの契約が変わらない。

前回の52ケースの再現結果を変更前の基準にできる。今回は現行マスク処理の模擬文字列5例を追加確認し、アプリケーション本体の変更は行っていない。
