# プラグインの選択・接続・認証を設定する

通常CLIは`config_version: 2`と`config_format: auth-targets`を使います。APIは3、manifest/catalogのschemaは1、catalog_formatはtrust-pinsのままです。
既存設定は[手動移行](plugin-configuration-migration.md)が必要です。パッケージ・作者YAML・署名・承認pinは編集しません。

## ファイルの役割

`app.yaml`は全体設定と選択順、`plugin-settings/<id>.yaml`は一つのプラグインの選択・接続・資格情報参照・認証権限を管理します。
`auth.yaml`は共有する認証対象と認証用変数、既存のSMTP・実行方針だけを管理し、プラグインIDを記述しません。
共有が不要ならbindingにoriginを直接書けるため、auth.yamlは不要です。

| 用途 | 定義場所 | 許可する参照式 | 合成範囲 |
| --- | --- | --- | --- |
| 選択 | プラグイン設定の`selection.host_groups` | `${selection.host_groups.name}` | 共通→profile→site |
| 接続 | プラグイン設定の`connections.host_groups` | `${connections.host_groups.name}` | 共通→profile→site |
| 認証 | auth.yamlの`auth_host_groups` | `${auth_host_groups.name}` | 共通→profile |

別用途の変数・未定義・参照された空グループはエラーです。別名前空間から補完しません。
変数は任意で、originの直接記述も可能です。endpointでは`${config.*}`・`${operation.*}`も使えます。
プラグイン固有`config`の文字列はコアが変換・展開しません。
originはscheme・正規化host・実効portで比較します。path・query・fragment・userinfoは使えません。
HTTPSの`*.example.com`は左端一階層だけに一致し、本体は別指定です。IP・portはoriginに直接書きます。
グループは具体的DNSホスト名の配列、名前は`[a-z][a-z0-9_]{0,63}`です。URL・IP・port・ワイルドカード・再帰変数は値に使えません。
IDNA・大小文字・末尾ドットを正規化し、重複を除きます。origin式の配列参照は一つまでです。

`site_plugins.order`は明示した順序です。具体性で並べ替えません。最初の有効な一致IDを選び、未配置・検証失敗・matches不一致なら停止します。
候補がない場合だけ既定で有効な汎用HTML fallbackを使います。リスト外は自動選択しません。
`--plugin`にもenabled・origin・種別・検証を適用し、`--force-plugin`が省略するのはmatchesだけです。
操作時に選択範囲・順序を変更できません。

## 認証なしの最小構成

各例の先頭コメントは配置先です。プラグイン本体は別途[配置・承認](../reference/plugin-package.md)してください。

```yaml
# minimal/app.yaml
config_version: 2
config_format: auth-targets
site_plugins:
  order: [com.example.gallery]
```

```yaml
# minimal/plugin-settings/com.example.gallery.yaml
selection:
  origins: [https://gallery.example.com]
```

bindingがなければ、資格情報取得・ログイン・認証状態の利用はすべて拒否です。旧profile共通Cookieは読みません。

## 認証あり・originを直接指定

```yaml
# direct/app.yaml
config_version: 2
config_format: auth-targets
site_plugins: {order: [com.example.gallery]}
```

```yaml
# direct/plugin-settings/com.example.gallery.yaml
selection: {origins: [https://gallery.example.com]}
credentials:
  personal: {username: GALLERY_USERNAME, password: GALLERY_PASSWORD}
auth:
  bindings:
    main:
      origins: [https://gallery.example.com]
      credentials: personal
      access: {credential_access: allow, login: ask, auth_use: allow}
```

`credentials.personal`は論理名から保管庫参照名への対応です。秘密値は`credential plugin set com.example.gallery GALLERY_PASSWORD`等で登録します。
設定・登録・実行でdata rootとprofileを揃えます。bindingのcredentials省略時は資格情報なしで、許可は推測しません。

## 共有targetを使う

```yaml
# shared/app.yaml
config_version: 2
config_format: auth-targets
site_plugins: {order: [com.example.gallery]}
```

```yaml
# shared/auth.yaml
auth_host_groups:
  gallery: [gallery.example.com, login.example.com]
targets:
  gallery:
    origins: ["https://${auth_host_groups.gallery}"]
```

```yaml
# shared/plugin-settings/com.example.gallery.yaml
selection:
  host_groups: {input: [gallery.example.com]}
  origins: ["https://${selection.host_groups.input}"]
credentials:
  personal: {password: GALLERY_PASSWORD}
auth:
  defaults:
    session: {persistence: persistent}
  bindings:
    main:
      target: gallery
      credentials: personal
      access: {credential_access: allow, login: ask, auth_use: allow}
```

targetはorigin集合だけです。権限・資格情報・セッション共有を生成しません。
bindingはtargetかoriginsの一方だけを必須とし、targetへのorigin追加・部分上書きはできません。
共有target同士の重複は許容します。同じプラグインの有効binding同士の重複は拒否します。

## 別ログイン先・CDNあり

```yaml
# separate/app.yaml
config_version: 2
config_format: auth-targets
site_plugins: {order: [com.example.gallery]}
```

```yaml
# separate/plugin-settings/com.example.gallery.yaml
selection: {origins: [https://gallery.example.com]}
connections:
  host_groups:
    identity: [login.example.com]
    assets: [cdn.example.net]
  endpoints:
    login: {origin: "https://${connections.host_groups.identity}", auth: session}
    assets: {origin: "https://${connections.host_groups.assets}", auth: none}
credentials:
  personal: {password: GALLERY_PASSWORD}
auth:
  bindings:
    main:
      origins: [https://gallery.example.com, https://login.example.com]
      credentials: personal
      access: {credential_access: allow, login: ask, auth_use: allow}
```

endpoint名・auth方式は作者宣言に合わせます。CDNを接続先へ追加しても、選択範囲や認証範囲は広がりません。

## 複数アカウント・profile

共通設定で選択と接続を持ち、profileで資格情報セット・bindingを全置換できます。

```yaml
# accounts/app.yaml
config_version: 2
config_format: auth-targets
site_plugins: {order: [com.example.gallery]}
```

```yaml
# accounts/plugin-settings/com.example.gallery.yaml
selection: {origins: [https://gallery.example.com]}
credentials:
  personal: {password: PERSONAL_PASSWORD}
auth:
  bindings:
    main:
      origins: [https://gallery.example.com]
      credentials: personal
      access: {credential_access: allow, login: ask, auth_use: allow}
```

```yaml
# accounts/profiles/work/app.yaml
{}
```

```yaml
# accounts/profiles/work/plugin-settings/com.example.gallery.yaml
credentials:
  personal: {password: WORK_PASSWORD}
auth:
  bindings:
    main:
      origins: [https://gallery.example.com]
      credentials: personal
      access: {credential_access: allow, login: ask, auth_use: allow}
      session: {persistence: ephemeral}
```

`--profile work`で切り替えます。同じ入力originで複数bindingを重ねることはできません。
target・資格情報セット・bindingは同名単位の全置換です。profileの`null`は名前単位の明示削除、unsetは編集レイヤーの記述だけを除去します。
ホストグループは名前単位、配列は置換です。共通配列への将来の追加は上書き配列へ継承されません。
認証用変数・target・資格情報セット・認証bindingはsiteへ配置できません。選択・接続はsiteで上書きできます。

## 三つの権限と状態保存

| 項目 | 制御する処理 |
| --- | --- |
| `credential_access: allow/ask/deny` | 選択した資格情報セットからの秘密値取得 |
| `login: allow/ask/deny` | login・refresh実行と承認 |
| `auth_use: allow/ask/deny` | コア管理Cookie送信・認証トークン付与・Cookie jarの参照 |

三項目をすべて指定します。`auth_use: deny`でも許可されたログインは実行できます。Cookieは受信・保存できますが送信せず、get_cookies()は空です。
認証必須要求は拒否時に停止し、AUTOは認証を付与せず実行できます。入力URLでbindingを決め、リダイレクトでも選び直しません。
実通信では入力origin・有効endpoint・選択した認証範囲を照合します。拒否時に別プラグインへ進みません。

保存方針はbinding→`auth.defaults.session.persistence`→persistentの順に解決します。権限とは独立です。
新形式のCookieはprofile内でプラグインID・ローカルbinding名・正規化origin集合・論理資格情報名と保管庫参照の対応から分離します。
target名や資格情報セット名だけの変更では別アカウントと判定しません。ephemeralは永続領域を読み書きせず、同じコマンドの同じbindingだけで共有します。
トークン・AuthFlow・承認は実行コンテキストで分離し、inspect・workflow計画の変更を本実行へ戻しません。
旧profile Cookieとの同期はありません。任意のPythonコードや、一度渡した秘密値の独自利用を隔離する機能ではありません。

### askの承認

三権限は独立して承認します。同じコマンド・同じプラグイン・binding・権限について、承認と明示拒否を一度ずつ保持し、並行要求や再試行でも確認を繰り返しません。他の権限・profile・bindingへ承認を流用せず、設定・対象が変わった場合も区別します。承認は設定ファイルへ保存しません。

| 権限 | 初回確認の時点 |
| --- | --- |
| `auth_use` | プラグインへcontextを渡す前 |
| `credential_access` | 資格情報参照がある場合、最初の`initialize`・`login`・`refresh`・`verify`フック直前 |
| `login` | login・refresh実行直前 |

同期の`get_cookies()`・`credentials.get()`・`AuthFlow.apply()`内では対話を始めず、非同期の準備段階で結果を確定します。秘密値を使わない認証フックでも確認が出る場合があります。資格情報参照が空なら秘密値取得の確認は不要です。一方、AuthFlowや保存Cookieがないことだけでは、`auth_use`の確認を省略しません。

`initialize`が先に動くため、秘密値取得の確認がログイン確認より先になる場合があります。ログイン拒否から、秘密値取得やCookie利用の拒否を推測しません。明示拒否は対応する`deny`と同じ扱いです。`initialize`中の秘密値取得拒否を初期状態なしとして扱う既存動作は維持します。

標準CLIで対話できない場合や新権限の確認入力ができない場合は、`PermissionApprovalRequiredError`で停止します。`--yes`は認証権限の承認になりません。無人実行では`allow`・`deny`を設定するか、既存の`--auth-policy-patch`で明示してください。

inspect・workflow計画では実行用と別の承認コンテキストを使い、そこでの判断やCookie変更を本実行へ戻しません。Pythonでサービスを継続利用すると、通常実行の承認は既存のサービス寿命に従います。サービス終了時に破棄します。静的なvalidate・explain・doctor・管理操作は承認を求めません。

### Cookie参照の境界

`auth_use`は、コアが管理する認証状態の送信・付与・jar参照を制御します。保存済みの認証Cookieを含むjarへのアクセスと、新たに受信したHTTP応答の公開を区別しています。

| API・データ | `auth_use: deny`またはask拒否時 |
| --- | --- |
| `context.get_cookies()` | 空辞書。現在のjarへの参照を禁止する |
| `response.set_cookies()` | その応答のSet-Cookieから名前・値を取得できる。jarを変更しない |
| `response.set_cookie_headers`・`response.headers` | 受信したSet-Cookieを参照できる |
| 画像通信メタデータ | 既存の公開規則を維持する。画像processorへの生の値の公開には別の許可が必要 |

したがって、denyはプラグインにCookie値を一切見せない保証ではありません。受信応答の解析を維持するため、Set-Cookieは隠しません。CSRF用Cookieや独自トークンもこの境界に含まれます。ヘッダ名からコアが安全性や認証用途を自動判別することはありません。

プラグインが`RequestSpec.headers`へ指定する独自ヘッダは原則維持されます。ただし、CSRF方式によってはトークンをヘッダへ入れるだけでなくCookie送信も必要なので、denyのままでは動作しない場合があります。特定Cookieだけの参照・送信許可は提供しません。

## 管理コマンド

以下では`--config C:\Config\app.yaml`を省略しています。書込みは`--scope common|profile|site`が必須です。
profileは`--profile NAME`、siteは`--site global|HOST`と必要に応じてprofileも指定します。認証項目のsite編集は拒否します。

```powershell
image-downloader config plugin origins set com.example.gallery --origin https://gallery.example.com --scope common
image-downloader config routing add com.example.gallery --scope common
image-downloader config routing list
image-downloader config routing move com.example.gallery --before com.example.other --scope common --dry-run
image-downloader config plugin enabled unset com.example.gallery --scope profile --profile work
image-downloader config hosts set com.example.gallery input --purpose selection --host gallery.example.com --scope common
image-downloader config hosts set com.example.gallery identity --purpose connection --host login.example.com --scope common
image-downloader config auth hosts set gallery --host gallery.example.com --host login.example.com --scope common
image-downloader config auth target set gallery --origin 'https://${auth_host_groups.gallery}' --scope common
image-downloader config plugin credentials set com.example.gallery personal --credential password=GALLERY_PASSWORD --scope common
image-downloader config plugin auth binding set com.example.gallery main --target gallery --credentials personal --credential-access allow --login ask --auth-use allow --scope common
image-downloader config plugin auth binding show com.example.gallery main
image-downloader config plugin auth binding remove com.example.gallery main --scope profile --profile work
image-downloader config plugin apply com.example.gallery --file C:\Config\gallery-edit.yaml --scope common --dry-run
```

routingはlist/add/remove/move/clear、origins・enabled・hostsはset/unset、target・credentials・bindingはshow/set/unset/removeです。
addは実効originが必要で、既定末尾です。既存IDにはmoveを使い、`--before`か`--after`を指定します。
binding setはtargetかoriginと三権限が必須、credentials setは繰り返す`--credential 論理名=保管庫参照名`でセット全体を置換します。秘密値は扱いません。
applyは入力に書いたトップレベル項目を置換し、未記載項目を保持します。routing・共有targetを同時更新しません。
共有targetの変更では利用先と展開範囲を表示し、参照切れを生む削除は保存しません。

各操作は一ファイルだけを更新します。全profile・site検証、コメント・改行保持、排他、読込ファイル・配置一覧・apply入力の変更検出、同一ディレクトリからの原子的置換を行います。
複数コマンド間の全体原子性は保証しません。`--dry-run`は変更案だけです。外部プラグインコード・保管庫読取り・catalog更新を行いません。
不正・旧形式の設定は管理コマンドで段階修復せず、手動編集してください。YAMLマージからのunsetは手動修正が必要な場合があります。

```powershell
image-downloader config validate --config C:\Config\app.yaml
image-downloader config explain --config C:\Config\app.yaml --url https://gallery.example.com/work --json
image-downloader doctor --config C:\Config\app.yaml --host https://gallery.example.com/work --json
image-downloader cookie export C:\Backup\gallery.enc --plugin com.example.gallery --binding main
image-downloader cookie import C:\Backup\gallery.enc --plugin com.example.gallery --binding main
image-downloader cookie browser-import gallery.example.com --plugin com.example.gallery --binding main
```

Cookie操作は永続bindingだけが対象です。対象外Cookieを含む入力は変更前に拒否します。
explain/doctorの`file_configuration`・`shared_authentication`・`authentication_selection`で原式・出典・target利用先・資格情報の論理名・三権限・セッション識別を確認できます。
秘密値と保管庫参照名は表示しません。matchesは静的説明では未実行です。作者宣言未調査の接続変数は未使用と断定しません。

## Python APIとの違い

```python
from pathlib import Path
from image_downloader import load_runtime_configuration, apply_runtime_overrides, compose_runtime

configuration = load_runtime_configuration(Path("C:/Config/app.yaml"))
configuration = apply_runtime_overrides(configuration, auth_patches={
    "com.example.gallery": {"login": "deny", "auth_use": "deny"}
})
service = compose_runtime(configuration)
# await service.download(DownloadRequest(url=...)); finally: await service.close()
```

RuntimeConfigurationは設定・認証ポリシー・配置情報・出典を不変データとして保持します。
既存Request型を使えますが、新経路では旧Requestの認証上書きフィールドを拒否し、apply_runtime_overridesを使います。
`override`は共通設定、`auth_replacements`はplugin→binding単位の全置換、`auth_patches`は選択bindingの三権限・sessionだけです。
CLIの`--auth-binding-replace`も新binding形式、`--auth-policy-patch`はこの限定patchです。
旧load_application_config/resolve_application_config・RuntimeComposer(AppConfig)・直接構築モデルは互換Python経路として維持します。
旧読込APIに新形式を渡すと新APIの案内付きエラーです。作者YAML・旧Python APIの`${host_groups.*}`は変更しません。
RuntimeConfigurationをAppConfigだけへ落として権限を渡す使い方は避け、構成全体をcompose_runtimeへ渡してください。
