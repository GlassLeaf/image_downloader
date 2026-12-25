# プラグイン開発支援CLI

## 通常CLIのコマンドを開発環境で実行する

`run PROJECT -- CLI_ARGUMENTS...`は通常CLIと同じparser・ハンドラー・実行処理を使います。
更新確認、download、inspect、workflow、state、verify、doctorと、config、plugin、credential、
vault、cookieの管理操作を実行できます。既存の`call`・`simulate`・`session`は単体試験用として残ります。

```powershell
# 更新確認。取得結果と前回の状態を比較し、スナップショットを保存する
image-downloader-dev run C:\work\my-gallery -- download https://example.test/gallery --refresh-update-snapshot --json

# 更新確認から取得までを通常のworkflowとして実行する
image-downloader-dev run C:\work\my-gallery -- workflow https://example.test/gallery
image-downloader-dev run C:\work\my-gallery -- state workflow list --json

# 通常ログを検証。生の診断ディレクトリではなく通常ログ・画像の保存先を渡す
image-downloader-dev run C:\work\my-gallery -- verify logs C:\work\my-gallery\.plugin-dev\env\data\profiles\default
image-downloader-dev run C:\work\my-gallery -- verify workflow RUN_ID --source-dir C:\work\my-gallery\.plugin-dev\env\data\profiles\default\downloads

# 開発側のオプションは -- より前。通常CLIのオプションは後ろ
image-downloader-dev run C:\work\my-gallery --fixture C:\work\my-gallery\fixtures\replay.yaml --log-view all -- download https://example.test/gallery

# インストール・署名・信頼・失効を通常の経路で検証
image-downloader-dev run C:\work\my-gallery --installed-only -- plugin install C:\packages\gallery --yes
image-downloader-dev run C:\work\my-gallery --installed-only -- doctor
```

最初の`--`以降を引数配列のまま渡します。`--config`は通常CLIのメイン設定、`--profile`は
実行先のプロファイル、`--json`は通常CLIのJSON出力です。開発側の`--json`は実行では受理しません。
両側のヘルプ表示ではworker起動、プラグイン読込み、開発ファイル生成を行いません。

既定のメイン設定は`plugin-dev.yaml`の`app_config`（そのファイルからの相対パス）、未指定なら
`PROJECT/conf/app.yaml`です。直接この設定を使い、コピーやOS標準利用者設定の自動読込みはしません。
通常CLIで明示した`--config`を優先し、選んだ設定の隣接・profile・siteレイヤーを通常どおり解決します。
設定ファイルが未作成なら通常の既定設定・初期化規則に従います。

未指定またはnullのdata/plugin rootは、それぞれ`PROJECT/.plugin-dev/env/data`と`env/plugins`です。
引数や設定レイヤーで明示した非nullの保存先を優先します。資格情報、Cookie、状態、通常ログ、
画像は実行間で保持します。`run`はOS領域への書込みを禁止するサンドボックスではありません。
既定の開発保管庫の鍵は`env/keys`に保存し、外部data rootを指定した場合は通常のOS鍵ストアを使います。
資格情報は`run ... -- credential ...`で登録し、`--stdin`や対話入力も利用できます。
単体試験用の`plugin-dev.yaml`の`config`・旧`application`・`secrets`・`cookies`は自動投入しません。

既定ではプロジェクトの`target`（省略時`plugin`）のソースを直接読みます。`--source PATH`を
繰り返すと追加でき、同じIDのインストール済み版より開発ソースを優先します。
enabled設定、URLのマッチング、プロセッサーチェーン、認証許可は通常設定に従い、ソースの指定だけで
強制選択やチェーンへの追加はしません。設定・保管庫・検証等ではソースを読み込みません。
plugin管理操作は実際のカタログを操作し、ソースを自動インストールしません。
配布状態を確認するときは`--installed-only`を使います。`--source`との併用はエラーです。

プラグインを使うコマンドで`target`が存在せず、追加の`--source`もない場合は、
`development_sources_missing`のWARNINGを実行ごとに1回記録します。探索した絶対パスと
対処方法を既定の要約表示でstderrへ出し、通常のプラグイン選定を続けます。
警告自体は終了コードを変えません。表示フィルターで隠しても`events.jsonl`には残ります。
有効な`--source`、`--installed-only`、ソースを使わないコマンド、ヘルプ表示では警告しません。
存在しない`--source`や不正なmanifestなどは従来どおりエラーです。

`PROJECT`直下の`manifest.json`は自動認識しません。プラグイン一式を直下に置いた場合は、
`plugin-dev.yaml`に次のように指定します。

```yaml
target: .
```

または、manifestを開発側の追加ソースとして明示します。

```powershell
image-downloader-dev run C:\work\my-gallery --source C:\work\my-gallery\manifest.json -- doctor --json
```

通知は既定で無効です。実送信まで試す場合は開発側に`--enable-notifications`を指定します。
タイムアウトは既定ではありません。必要なら開発側の`--timeout SECONDS`を指定します。
`--fixture`と`--record`は既存のHTTP記録・再生と同じで、未登録要求を実通信へ切り替えません。
プラグイン独自の通信やbrowser-import等の外部処理はfixtureの対象外です。

通常の章ログ・debug.log・workflow記録には通常の伏字を適用します。それとは別に、実行ごとの
`.plugin-dev/runs/<実行ID>`へ伏字前のイベント・通信・traceback・Pythonログ・直接出力を保存します。
既定の要約表示でも`print()`等の直接出力はstderrに表示します。表示フィルターは保存内容を減らしません。
通常CLIの結果だけをstdoutへ出し、開発用JSONでは包みません。

`events.jsonl`・`stdout.log`・`stderr.log`は生の診断、`command.stdout.log`・`command.stderr.log`は
コマンド出力、`result.json`は通常CLIの構造化された結果、`run.json`は有効な設定先・保存先・
通常CLIの終了コード・診断保存の完了状況です。通常CLIの終了コードを維持し、runnerや診断保存のみの
失敗は終了コード1として別途記録します。Ctrl+Cは130、開発側のタイムアウトは1です。
保存状態や過去の通常ログは削除しないため、`verify`では以前の失敗も通常どおり検出します。

`image-downloader-dev` はローカルプラグインAPI v3の開発用CLIです。
サイトプラグインと画像プロセッサーの生成、読込み、単体呼出し、試験実行に対応します。
`python -m image_downloader.devtools` でも同じ機能を起動できます。

ヘルプは英語です。`image-downloader-dev help`は生成・検査・実行の目的別にコマンドを案内し、
`image-downloader-dev help simulate`または`image-downloader-dev simulate --help`は、
操作の意味、位置引数、目的別オプション、選択肢、省略時の扱い、適用条件と利用例を表示します。
同じ形式で`help call`、`help session`、`help sign`も確認できます。
通常CLIの`--config`がアプリケーション設定を指すのに対し、開発用の`--config`はプラグイン設定です。
ヘルプは`--json`併用時もプレーンテキストで、worker起動・ファイル読込み・生成・署名を行いません。

```powershell
python -m pip install -e ".[dev,parser]"

# 対話ウィザード
image-downloader-dev init C:\work\my-gallery

# 非対話生成。種別に適用できる全機能の空実装を生成
image-downloader-dev init C:\work\my-gallery --non-interactive `
  --id com.example.gallery --kind site_plugin

# 画像処理用。同期transformと設定検証が必須
image-downloader-dev init C:\work\my-processor --non-interactive `
  --id com.example.processor --kind image_processor_plugin

image-downloader-dev check C:\work\my-gallery --static-only --json
# 実装後にload / methods / call / simulateで検証する
```

## プロジェクトと生成設定

実行用の `plugin/` と、`scaffolds/`、`conf/`、`fixtures/`、`tests/`、`plugin-dev.yaml` を分離します。
ログ、本文、保管庫、一時出力、生成履歴、差分適用前のバックアップは `.plugin-dev/` に保存します。
署名対象は `plugin/` です。

`init --answers answers.yaml --non-interactive` は以下の形式を受け付けます。
質問は種別・ID・クラス名だけです。ウィザードの回答も同じ形式の `plugin-dev.yaml` に保存します。

```yaml
id: com.example.gallery
kind: site_plugin                 # または image_processor_plugin
class: GalleryPlugin
generation_format: 2
app_config: conf/app.yaml         # plugin-dev.yamlの所在から解決
target: plugin
sample_url: https://example.test/gallery
scenarios: []
```

`plugin/plugin.yaml`は作者既定値（最小`config: {}`）、`conf/app.yaml`は形式v2のメイン設定、
`conf/plugin-settings/<id>.yaml`は利用者の`enabled/config/download_policy`、`conf/auth.yaml`は認証方針です。
生成直後の利用者設定・認証設定は`{}`で、記述例はコメントです。プロセッサーには認証bindingや
download_policyの記述例を生成しません。作者設定に利用者設定の`config`、最後に開発CLIの`--config`を重ねます。

明示した`--app-config`を優先し、未指定ならプロジェクトの`app_config`を読みます。
選択したメイン設定の隣接ファイルとプロファイル・サイトレイヤーを既存ローダーで解決します。
二つの設定ツリーは統合せず、不正・欠落も黙って無視しません。
`--profile`は設定レイヤーの選択と従来の資格情報・Cookie読取りに作用します。
読取元は`--profile-data-root`、省略時は標準データルートです。設定の既定プロファイル選択だけでは読取りを開始しません。
対話sessionのサイト設定は開始時のsample_urlに基づき固定します。別ホストは個別のsimulateで検証します。

旧プロジェクトの`application`・`config`は従来どおり読み、作者既定値、applicationの設定、
開発設定のconfig、`--config`の順に重ねます。`--app-config`の実効値は旧applicationに重ねます。
新規生成では旧項目を二重生成しません。
開発ツールが読み込むYAML全体（回答設定、fixture、シナリオを含む）で、同じマッピング内の明示キー重複はエラーです。アンカーと通常のマージは利用できます。
試験用のデータ・プラグインルートと通知の無効化は開発ツールが設定します。

全必須フックは型注釈・責務・禁止事項・サンプル参照・説明付きNotImplementedErrorを持ちます。
`init`・`extend`が生成・更新するサンプル・ドキュメント参照は、image-downloaderリポジトリのルートを基準とした相対パスで表記します。
任意フックはscaffolds/optional_hooks.pyへ生成し、必要なメソッドだけを実装して入口クラスへ組み込みます。
参考クラスを丸ごと継承すると未使用フックまで有効になるため避けてください。
サイトには認証フローの参考用空実装も生成します。利用する場合は実装してplugin/へ移します。
生成直後のload/replayは成功しません。設定テストの成功と、skipされた実行テストを完成と混同しないでください。
checkは最初にプラグインをimportせずソースと設定を検査し、未実装を行番号付きで報告します。
`--static-only`ではフックもシナリオも実行しません。未実装がある場合は通常checkも実行検査へ進みません。
構造化データやmetadataは利用者が公開DTOへ設定します。
[フック契約](../reference/plugin-hooks.md)と[移行ガイド](structured-data-and-auth-snapshot-migration.md)を参照してください。

新規initは旧features/config/認証情報等の実装回答を受理しません。`--features`は旧形式プロジェクトのextend用です。
旧プロジェクトは自動移行せず、従来の実装を保った追加生成を行います。新形式extendは未編集生成物の更新を差分で提示し、
編集済みコード・設定・コメントは保護します。競合時は適用しません。
変更前バックアップと差分の削除行は元の内容を保持するため、過去のGitHub URLを含む場合があります。

### 設定の配置と配布

`conf/`は開発プロジェクト内の設定であり、通常CLIはCWDから自動採用しません。
通常CLIではメインの絶対パスを`--config`に指定します。設定ルートはその親で、保存先のデータルートとは別です。
通常CLIによるローカル試験では専用の絶対data/plugin rootを指定し、秘密値の登録と実行でprofileも一致させてください。
署名対象はplugin/だけです。作者plugin.yamlの変更後は再署名・再インストールします。
利用者conf・fixture・参考用scaffolds・開発ログは実行用パッケージへ含めません。

既存app.yamlや共有auth.yamlを生成物で置き換えず、対象plugins.<id>を差分確認して統合します。
plugin-settingsのファイル名はmanifest IDに一致させます。config_versionはメインだけに記述します。
共通・profiles/<name>・sites/<input-host>等の配置と、サイトauthのconnections/execution限定、
プロファイルの同名binding全置換は[設定形式v2の配置規則](configuration-v2-migration.md)を参照してください。
資格情報はauth.yamlに参照名だけを置き、credential CLIで保管庫へ登録します。
配置後はconfig validate、インストール後はdoctor等で確認します。設定形式の成功だけでは実装を検証できません。

### 画像処理用の試験入力

画像処理用には固定PNGと`inputs/transform.yaml`を生成します。`$file`で画像を読み、
`ImageArtifact`を明示し、`TransformContext`は引数補完を使います。作品・章・画像データを扱う例は
`inputs/transform-with-resources.yaml`です。必須フックを実装した後に実行してください。

```powershell
image-downloader-dev call C:\work\my-processor transform --input C:\work\my-processor\inputs\transform.yaml
```

プロセッサーの通常実行にはインストールと`image_processors.chain`への登録が必要です。
生の通信メタデータは、`image_processors.transport_metadata_access`でサイトとの組合せを明示した場合だけ利用できます。
生成時には許可せず、単体試験の人工contextだけではこの権限を検証できません。

## メソッド単体実行

対象にはプロジェクト、プラグインディレクトリ、`manifest.json`、Pythonソースを指定できます。
単独ソースのクラス候補が複数の場合は `--class`、必要なら `--kind` で指定します。
相対importはプラグインのディレクトリを基準に解決します。
開発時は編集可能なソースを読み、通常利用のカタログへインストールしません。

`call --args JSON --kwargs JSON` または `call --input input.yaml` で引数を渡せます。
公式フックの `context`、`config`、`app_settings`、`url` には既定の構築補助があります。
必要な画像、応答、artifactなどは明示指定します。

公式の画像変換フック `transform_image`／`transform` は、単体実行でも専用TransformExecutorで
同期関数として実行します。旧async宣言やawaitableの返却は許可せず、汎用メソッド呼び出しの
await処理で代替しません。変換内で非同期関数が必要な場合は
[FAQの制限](faq.md#faq-transform-async-dependencies)を確認してください。

```yaml
# create_image_request用のinput.yaml
args:
  - $type: ImageResource
    url: https://example.test/image.png
    image_id: image1
    index: 1
kwargs: {}
```

```powershell
image-downloader-dev call C:\work\my-gallery create_image_request --input input.yaml
```

`$type`と`$ref`は、引数として渡すオブジェクトの指定方法です。
型を指定して構築する場合は`$type`、すでに存在する値を参照する場合は`$ref`を使います。

| 指定 | 値が表すもの | 処理と結果の型 | 例 |
|---|---|---|---|
| `$type` | ツールに登録された型名 | フィールドから指定した型の値を構築する | `{$type: ImageResource, url: 'https://example.test/image.png'}` → `ImageResource` |
| `$ref` | 既存オブジェクトの参照名・ドット区切りのパス | 複製や型変換をせず、参照先の値をそのまま取得する。型は参照先による | `{$ref: context}` → 準備済みの`PluginExecutionContext` |

「公開DTO・Enumの名前を使う」とは、**`$type`キーの値に型名を書く**という意味です。
DTOの各フィールドは`$type`に隣接するキーで指定します。
`$type`を省略した辞書は、型注釈やフィールド名にかかわらず通常の辞書として渡されます。
Enumは `{$type: DownloadHookPoint, value: chapter_result_ready}` のように型名と列挙値を指定します。
この例の結果は`DownloadHookPoint.CHAPTER_RESULT_READY`です。

生成時の `additional_points: [all]` は8段階すべてで追加ファイルを購読します。
`download_hooks` の戻り値は `DownloadHook` のタプルです。
`image_failed` では設定に追加取得用 URL があっても、テンプレートはローカルで JSON を生成し、通信を行いません。
以前の設定を使うときは [段階名の移行表](../reference/plugin-hooks.md#旧-api-からの移行) に沿って値を変更してください。
日時は `{$type: datetime, value: '2026-10-31T00:00:00+00:00'}` で指定します。
`PluginExecutionContext`、`TransformContext`、`PluginFormatContext`も登録されています。
任意のPythonクラス名やモジュールパスを指定して読み込む機能はありません。

`$ref`では、次の参照を利用できます。

| 参照名 | 参照する値・利用条件 |
|---|---|
| `plugin` | 呼出し対象として読み込んだプラグインインスタンス。`call`時に用意される |
| `context` | ツールが準備した`PluginExecutionContext`。対象メソッドの引数名が`context`または`_context`など、先頭の`_`を除くと`context`になる場合に、呼出し前に用意される |
| `last` | 同じセッション内の直近の成功した返却値。呼出し成功後に利用できる |
| `save_as`で指定した名前 | 同じセッションやシナリオ内で、その名前で保存した返却値 |

たとえば`{$ref: manifest.chapters.0.images.0}`は、`save_as: manifest`で保存した返却値から、
最初の章の最初の画像を取得します。ドットの後には属性名・辞書のキー・リストなどの添字を指定できます。
存在しない参照名はエラーになり、型名として解釈したり、新しいオブジェクトを構築したりはしません。
返却値の参照は別々に起動した`call`コマンド間では引き継がれません。

次の入力では、画像DTOを`$type`で構築し、`$ref`で既存の実行コンテキストを渡します。
先の`create_image_request`の例と同じく`call --input input.yaml`で指定できます。

```yaml
args:
  - $type: ImageResource
    url: https://example.test/image.png
    image_id: image1
    index: 1
kwargs:
  context:
    $ref: context
```

`context`は型名ではなく参照名です。引数名が`ctx`などの場合は、
`PluginExecutionContext`という型注釈だけではこの参照を新たに用意しません。
`{$type: PluginExecutionContext}`だけでは必須引数が不足します。
構築には`config`、`app_settings`、`manifest`、`catalog`、`requests`の指定が必要です。
`$type`が通信や秘密情報のサービスを自動で準備するわけではないため、
ツールが準備済みのコンテキストを使う場合は`{$ref: context}`を指定します。

この`context`参照は常に`PluginExecutionContext`です。
公式フックの引数を省略したときの補完は別の仕組みで、
`transform`・`transform_image`では`TransformContext`、
`output_format_values`では`PluginFormatContext`を用意します。
これらのフックには、引数を省略する補助か、対応する`$type`で構築した値を使います。

`$file`は入力ファイルからの相対パスのバイナリ、`$base64`はBase64のバイナリを読みます。
入力のPython式の評価は行いません。

公式フックは本体の返却値検証を共用します。
追加ファイルの個々の保存条件など、operation全体が必要な条件は `simulate` で検証します。

### 構造化データを使う単体呼び出し

画像要求・回復の画像階層は引数の`ImageResource.plugin_data`から構築します。
作品・章は入力の`resources`で指定できます。省略した階層は空です。
シナリオ内なら、先のinspect結果を参照できます。

```yaml
steps:
  - method: inspect
    args: [https://example.test/gallery]
    save_as: work
  - method: create_image_request
    args:
      - {$ref: work.chapters.0.images.0}
    resources:
      manifest: {$ref: work}
      chapter: {$ref: work.chapters.0}
```

`transform_image`・`transform`では`resources.image`も指定します。
`resources`の値には`$type: DownloadManifest`・`Chapter`・`ImageResource`によるDTO構築も使えます。
明示的な`TransformContext`を引数に渡す従来の方法も利用できます。
実行コンテキスト用の簡便な入力として、トップレベルの`plugin_data`に
`{work: {...}, chapter: {...}}`または`$type: PluginDataView`を指定することもできます。
この指定でも画像階層は対象画像から取り、元の共有コンテキストは変更しません。

## 試験ダウンロードと記録・再生

```powershell
# 実通信でmanifestと画像要求まで確認。画像本文は取得しない
image-downloader-dev simulate C:\work\my-gallery https://example.test/gallery

# 実通信で取得・変換・追加ファイル・保存まで試験
image-downloader-dev simulate C:\work\my-gallery https://example.test/gallery --mode download --record

# 固定応答による再現。未登録要求は失敗し、実通信へ切り替わらない
image-downloader-dev simulate C:\work\my-gallery https://example.test/gallery `
  --mode replay --fixture C:\work\my-gallery\fixtures\replay.yaml
```

`preview`でも認証付与や画像URL解決用APIへの通信は行います。
`--fixture`は`preview`や`call`にも適用できます。
`--processor PATH`を繰り返すと、その順に画像プロセッサーを追加できます。
開発CLIのチェーンはこの指定と対象プロセッサーから構成し、通常CLIのapp.yamlのチェーン選択とは異なります。
結合試験では起点プロジェクトの設定だけを採用し、追加プロセッサー側のconfは自動統合しません。
作者既定値は読み、利用者による上書きは起点側のplugin-settings/<processor_id>.yamlへ配置します。
対象自体が画像プロセッサーの場合は、組込みHTML抽出と組み合わせて試験します。
ホスト不一致のサイトを明示的に試す場合は`--force-plugin`を指定します。

fixtureの形式は次のとおりです。

```yaml
requests:
  - match:
      method: POST               # 省略時GET
      url: https://example.test/api
      json: {page: 1}            # 任意の送信内容条件
      headers: {X-Mode: debug}    # 任意のヘッダー条件
    responses:                   # 同じ要求に返す順序
      - status: 401
      - status: 200
        json: {title: Book, images: []}
  - match:
      url: https://example.test/image.png
    response:
      headers: {content-type: image/png}
      body_file: image.png       # fixtureからの相対パス
```

応答には `body`、`body_file`、`body_base64`、`json`、接続失敗を表す`error`を指定できます。
要求条件には`body`や`body_sha256`も使えます。
応答列は消費され、`repeat_last: true`の場合だけ最後の応答を繰り返します。
並行要求は一致する要求ごとの応答列を使います。未消費応答はイベントに記録します。
`--record`の出力は実行ディレクトリの`recording.yaml`です。
途中で打ち切った本文は完全な応答として記録しません。
再生対象はAPI v3のHTTP経路です。プラグイン独自の通信やOSサンドボックスは対象外です。

## 状態保持セッションとシナリオ

```powershell
image-downloader-dev session C:\work\my-gallery --fixture fixtures\replay.yaml
```

```text
methods
call inspect {"args":["https://example.test/gallery"],"save_as":"manifest"}
call create_image_request {"args":[{"$ref":"manifest.chapters.0.images.0"}]}
refs
reload
quit
```

`call`間で同じインスタンスと返却値を保持します。独自・内部補助メソッドも明示指定で呼べます。
`last`は直近の成功した返却値、`plugin`は読み込んだプラグインインスタンスです。
`context`は対象メソッドの引数名に応じて用意する`PluginExecutionContext`です。
参照の指定方法と利用条件は「メソッド単体実行」の`$type`・`$ref`の説明を参照してください。
返却された認証フローなどのオブジェクトは`call flow.apply ...`の形式で呼び出せます。
`reload`はcleanup後にソースを読み直し、返却値参照を破棄します。
`simulate URL replay`は本体と同じoperation単位で新しいインスタンスを生成・cleanupします。

`plugin-dev.yaml`の`scenarios`、または`check --scenario PATH`でシナリオを実行できます。

```yaml
steps:
  - method: matches
    args: [https://example.test/gallery]
    expected: true
  - method: inspect
    args: [https://example.test/gallery]
    save_as: manifest
```

## 既存コードへの追加と署名

```powershell
image-downloader-dev extend C:\work\my-gallery --features updates,additional-files --non-interactive
image-downloader-dev extend C:\work\my-gallery --features updates,additional-files --non-interactive --apply
image-downloader-dev sign C:\work\my-gallery --key C:\work\keys\publisher.pem --create-key
```

`extend`は差分と競合を表示します。生成管理部分が手で変更されていた場合、
競合する変更は適用しません。手書きメソッドや設定は保持します。
生成済みfixture・テストも更新し、編集済みのファイルは競合として保護します。
競合部分の生成案は結果の`suggestions`に表示します。
適用時には変更検出とバックアップを行い、同じ指定による再適用で重複を作りません。
署名処理は既存の`tools/sign_local_site_plugin.py`と共用します。
署名鍵はプラグインのソースツリー外に指定します。

## 認証データ・出力・終了コード

資格情報提供とログインには、`application.plugin_settings.<id>.auth_access`か`--app-config`でユーザー許可を明示します。作者のconfig・secret_references・fixtureからサイト、参照設定、許可を補完しません。認証付きの生成replayテストは明示設定がある場合だけ生成します。`${host_groups.default}`・ワイルドカードも[通常の認証設定](auth-access-and-ephemeral-sessions.md)と同じ規則です。

通常は開発設定の`secrets`と`cookies`を使います。
`--profile NAME --profile-data-root PATH`を明示すると、既存保管庫の秘密値を必要時に読み、
Cookieを複製して使用します。試験中の変更は実行ディレクトリの保管庫へ保存します。
元プロファイルの資格情報・Cookieは更新しません。
開発用保管庫の鍵も実行ディレクトリに保存し、OSの鍵ストアを新規登録しません。

開発ツールのコンソール、JSON、ログ、本文には伏字を適用しません。起動時の追加確認もありません。
DTOは`repr`を使わずフィールドを展開します。
バイナリは`bodies/`に保存し、場所・サイズ・SHA-256を表示します。
`--binary base64`または`--binary hex`で全体表示もできます。
`--json`時は結果を標準出力、表示対象の診断情報を標準エラーへ出します。
`events.jsonl`、`stdout.log`、`stderr.log`、`result.json`で後から確認できます。
各操作の保存先は結果の`run_directory`に表示します。`--run-root`で親ディレクトリを変更できます。

### コンソール表示のフィルター

`load`、`methods`、`call`、`simulate`、`session`、`check`で次のオプションを共通に使えます。
表示条件は保存内容に影響しません。非表示のDEBUG、直接出力、通信本文もすべて伏字なしで保存します。
最終結果、終了コード、`run_directory`はフィルター対象外です。

| オプション | 指定内容 |
|---|---|
| `--log-view summary\|all` | 既定は`summary`。`all`は詳細を表示するプリセット |
| `--log-level LEVEL` | DEBUG / INFO / WARNING / ERROR / CRITICAL以上を表示。小文字も使用可能 |
| `--log-source SOURCE` | event / python / stdout / stderr。繰り返しで複数指定 |
| `--event PATTERN` / `--exclude-event PATTERN` | イベント名の包含／除外glob。繰り返し可能 |
| `--logger PATTERN` / `--exclude-logger PATTERN` | Pythonロガー名の包含／除外glob。繰り返し可能 |

既定の`summary`は構造化イベント・Pythonログともに**INFO以上**を表示します。
`print()`、`stdout.buffer`、`os.write()`、ネイティブ拡張、プラグインの子プロセスによる
標準出力・標準エラーは、いずれも既定では非表示です。
`all`を明示するとDEBUG以上と全出力元を表示します。
`--log-level`と`--log-source`の明示指定は、プリセットの対応する既定値を置き換えます。

同じ項目の複数指定はOR、異なる項目はANDで判定し、除外を優先します。
globは大文字小文字を区別します。`--logger`の包含指定時は一致するPythonログだけを表示し、
ロガー名を持たないイベントや直接出力は表示しません。
`--exclude-logger`だけを指定した場合は他の出力元に影響しません。
直接出力にはログレベルを推測して付けず、出力元とイベント名相当の`stdout`／`stderr`で制御します。

```powershell
# 既定: 両ログ種別ともINFO以上の要点表示
image-downloader-dev simulate . https://example.test/gallery
# WARNING以上、直接出力は非表示
image-downloader-dev simulate . https://example.test/gallery --log-level WARNING
# DEBUG・全出力元・完全なイベント内容
image-downloader-dev simulate . https://example.test/gallery --log-view all
# HTTPイベントだけを詳細表示（Pythonログ・直接出力は一致しない）
image-downloader-dev simulate . https://example.test/gallery --log-view all --event "http_*"
# 特定のPythonロガーのINFO以上だけを表示
image-downloader-dev simulate . https://example.test/gallery --logger "my_plugin.*"
# stdoutだけを表示
image-downloader-dev simulate . https://example.test/gallery --log-source stdout
```

構造化イベントには`source`と`level`を記録します。
操作開始・完了はINFO、再試行・HTTPの400以上・回復可能な通信失敗はWARNING、
メソッド・操作・cleanupの例外はERROR、通常のフック呼出し・HTTP詳細・画像単位の処理はDEBUGです。
Pythonログは独自レベルも含め元のレベルを保持し、数値で最低レベルと比較します。

`summary`の診断表示は、識別情報・メッセージ・例外の種類とメッセージを1行のJSONにまとめます。
引数、返却DTO、設定、ヘッダー、本文、traceback全体は`all`か保存ファイルで確認できます。
表示する値に伏字や文字数切り詰めは適用しません。バイナリ全体のBase64／16進表示は、
詳細表示では`--log-view all --binary base64`または`--log-view all --binary hex`を使用します。
終了時は、非表示イベント件数、非表示のstdout／stderrのバイト数、保存先を
`diagnostics_summary`として標準エラーへ表示します。この集計は表示フィルターの対象外です。

セッションの条件は起動時に決まり、`reload`でも維持します。
今回のフィルターは実行時オプション専用で、`plugin-dev.yaml`には保存しません。
不正なレベル・出力元・空パターンは、ワーカー起動前に終了コード`2`で拒否します。

既定の操作タイムアウトは120秒で、`--timeout`で変更できます。
中断時はcleanupを試み、終了しないワーカーを停止します。
終了コードは成功`0`、実行・検証失敗`1`、入力不正`2`、中断`130`です。
