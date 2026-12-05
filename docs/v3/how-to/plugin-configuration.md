# プラグインの選択・接続・認証を設定する

この手順はユーザー設定ファイル用です。プラグインの配置・信頼管理は
[パッケージリファレンス](../reference/plugin-package.md)、既存ファイルの変更は
[手動移行ガイド](plugin-configuration-migration.md)を参照してください。
API v3、config_version 2、manifest/catalog schema_version 1は維持します。

## 三つのホスト一覧

| 用途 | 定義場所 | 参照式 | 適用範囲 |
| --- | --- | --- | --- |
| 入力URLからプラグインを選択 | `plugin-settings/<id>.yaml`の`selection.host_groups` | `${selection.host_groups.<name>}` | 共通→profile→site |
| endpointの接続先を構成 | `auth.yaml`の`plugins.<id>.connections.host_groups` | `${connections.host_groups.<name>}` | 共通→profile→site |
| 資格情報・認証方針を共有する範囲 | `auth.yaml`の`plugins.<id>.auth_host_groups` | `${auth_host_groups.<name>}` | 共通→profile |

同じ名前を定義しても別々の一覧です。接続用一覧の編集では選択・認証範囲を変更しません。
`selection.origins`は選択用だけ、`bindings.<name>.origins`は認証用だけ、endpointの`origin`は接続用だけを
参照できます。別用途・未定義・参照された空グループはエラーです。別ファイルや作者の設定から補完しません。
endpointでは`${config.*}`・`${operation.*}`も利用できます。固有`config`の文字列はコアが展開しません。

変数は任意です。各originへ直接`https://example.com`と書けます。originはscheme・正規化host・実効portで比較し、
パス・query・fragment・userinfoを含めません。IPとportはoriginに直接記述します。
HTTPSの`*.example.com`は左端一階層だけに一致し、本体`example.com`は別指定です。
グループの値はDNSホスト名だけです。URL・port・IP・ワイルドカード・別変数を値に書けません。
IDNA・大小文字・末尾ドットを正規化し、重複を除きます。グループ名は`[a-z][a-z0-9_]{0,63}`です。
一つのorigin式の配列展開は一回までで、再帰展開はしません。

`app.yaml`の`site_plugins.order`は自動選択の明示順です。重複したoriginでも具体性で並べ替えません。
無効なIDは選択候補から除きます。最初の有効な一致IDが未配置・検証失敗・matches不一致なら停止し、次順位へ進みません。
自動選択候補がない場合だけ、既定で有効な汎用HTML fallbackを使います。
orderにないIDは自動選択しません。`--plugin`でもorigin等の制限を適用し、`--force-plugin`が省略するのはmatchesだけです。

## 認証なしの最小構成

次の二つのファイルだけを用意します。プラグイン自体は別途配置・承認してください。

```yaml
# minimal/app.yaml
config_version: 2
site_plugins:
  order: [com.example.gallery]
```

```yaml
# minimal/plugin-settings/com.example.gallery.yaml
enabled: true
selection:
  origins: [https://gallery.example.com]
```

`auth.yaml`は不要です。資格情報を登録しただけでは提供・新規ログインを許可しません。
認証方針を明示して全面的に禁止する場合は、次の例のallow/askをdeny/denyにします。

## 認証あり

```yaml
# authenticated/app.yaml
config_version: 2
site_plugins:
  order: [com.example.gallery]
```

```yaml
# authenticated/plugin-settings/com.example.gallery.yaml
selection:
  host_groups:
    input: [gallery.example.com]
  origins: ["https://${selection.host_groups.input}"]
```

```yaml
# authenticated/auth.yaml
plugins:
  com.example.gallery:
    auth_host_groups:
      account: [gallery.example.com]
    defaults:
      session: {persistence: persistent}
    bindings:
      personal:
        origins: ["https://${auth_host_groups.account}"]
        credential_access: allow
        login: ask
        credentials: {password: GALLERY_PASSWORD}
```

秘密値は`image-downloader credential plugin set com.example.gallery GALLERY_PASSWORD`で登録します。
設定・資格情報登録・実行のdata rootとprofileを一致させてください。bindingはorigin単位の認証共有範囲で、
同じbindingの全originに資格情報参照・許可を適用します。binding同士の範囲重複は禁止です。

## 別ログイン先・CDNあり

```yaml
# separate-hosts/app.yaml
config_version: 2
site_plugins:
  order: [com.example.gallery]
```

```yaml
# separate-hosts/plugin-settings/com.example.gallery.yaml
selection:
  host_groups:
    input: [gallery.example.com]
  origins: ["https://${selection.host_groups.input}"]
```

```yaml
# separate-hosts/auth.yaml
plugins:
  com.example.gallery:
    auth_host_groups:
      account: [gallery.example.com, login.example.com]
    bindings:
      personal:
        origins: ["https://${auth_host_groups.account}"]
        credential_access: allow
        login: ask
        credentials: {password: GALLERY_PASSWORD}
    connections:
      host_groups:
        identity: [login.example.com]
        assets: [cdn.example.net]
      endpoints:
        login: {origin: "https://${connections.host_groups.identity}", auth: session}
        assets: {origin: "https://${connections.host_groups.assets}", auth: none}
```

endpoint名・auth方式はプラグインの作者宣言に合わせます。この例では入力サイトだけを自動選択対象にし、
ログイン先だけを認証共有範囲へ追加し、CDNへ認証を送らない構成です。接続先を増やしても選択・認証範囲は広がりません。

## 管理コマンド

以下では`--config C:\Config\app.yaml`を省略しています。既定の設定場所以外では各コマンドに指定してください。

```powershell
image-downloader config plugin origins set com.example.gallery --origin https://gallery.example.com --scope common
image-downloader config routing add com.example.gallery --scope common
image-downloader config routing list
image-downloader config routing move com.example.gallery --before com.example.other --scope common --dry-run
image-downloader config routing remove com.example.gallery --scope common
image-downloader config routing clear --scope common
image-downloader config plugin enabled set com.example.gallery false --scope profile --profile work
image-downloader config plugin enabled unset com.example.gallery --scope profile --profile work
image-downloader config plugin origins unset com.example.gallery --scope profile --profile work
image-downloader config hosts set com.example.gallery input --purpose selection --host gallery.example.com --host gallery.example.net --scope common
image-downloader config hosts unset com.example.gallery input --purpose selection --scope profile --profile work
image-downloader config auth binding set com.example.gallery personal --origin https://gallery.example.com --credential-access allow --login ask --credential password=GALLERY_PASSWORD --scope common
image-downloader config auth binding show com.example.gallery personal
image-downloader config auth binding remove com.example.gallery personal --scope profile --profile work
```

`routing add`の前に実効originが必要です。登録済みIDへのaddは拒否し、moveを案内します。
`--before`と`--after`は排他で、addは省略時に末尾、moveではどちらかが必須です。
hostsの`--purpose connection|auth`で別の一覧を編集できます。`--origin`・`--host`・`--credential`は繰り返し指定します。
binding setは全置換し、origin・credential_access・loginが必須です。session persistenceは省略時に既定を継承します。
profileで継承bindingをremoveすると、そのprofileに`null`を保存します。

書込みには`--scope`が必須です。profileは`--profile`、siteは`--site global|HOST`を指定し、siteに`--profile`も
指定すればprofile内のsiteを編集します。認証用一覧・bindingはsiteで編集できません。
新しいprofileは先に既存の`config profile init NAME`で初期化してください。
unsetは編集レイヤーの記述だけを消し、表示されるafterで継承元の実効値を確認できます。
マッピングは名前ごとに合成し、同名グループの配列は置換します。配列を上書きすると親への将来の追加も継承しません。
空マッピングは親のグループを削除しません。
YAMLアンカーを別用途と共有していても、編集対象を切り離して更新します。
同じファイルの`<<`マージから直接継承している値のunsetは、マージ元の手動編集を案内して停止します。

一回のコマンドが更新するのは一ファイルだけです。全profile・siteの候補設定を事前検証し、コメント・改行を保持して
同じディレクトリの一時ファイルから原子的に置換します。管理コマンド同士は排他し、読み取ったファイル・一覧の
変更を検出したら停止します。複数コマンドをまたぐ全体の原子性は保証しません。
`--dry-run`は変更案だけを表示し、ファイルもロックも作成しません。外部プラグインコード・資格情報の読取り・
catalogの承認変更は行いません。不正・旧形式の設定を管理コマンドで段階的に修復することはできず、手動編集が必要です。

## 確認とPython APIとの違い

```powershell
image-downloader config validate --config C:\Config\app.yaml
image-downloader config explain --config C:\Config\app.yaml --url https://gallery.example.com/work --json
image-downloader doctor --config C:\Config\app.yaml --host https://gallery.example.com/work --json
```

explainは設定だけで候補・決定理由・fallbackを説明します。matchesは未実行で、配置・署名・実行の成功を保証しません。
既存の`--host`も利用できます。JSONの`file_configuration`は原文の式、用途、定義元、参照箇所、選択originの展開結果を
示します。接続先の展開結果は既存の`effective.plugin_settings.<id>.resolved_endpoints`に、認証originは
`effective.plugin_settings.<id>.auth_access.sites.<name>.resolved_origins`に表示します。
作者宣言を未調査の接続用変数は`usage_complete: false`で、未使用と断定しません。
doctorは作者宣言を静的に合成して確認します。実際のmatchesとネットワーク動作は利用するprofile・siteで別途確認します。

公開Pythonモデルの`PluginSettings.host_groups`・`PluginAuthAccess.host_groups`・`PluginSelection.origins`や
その入力形式は変更していません。Python API入力と作者YAMLの`${host_groups.*}`は従来の意味です。
ユーザーファイルの新名称・参照式は読込みアダプターが既存モデルへ変換し、選択用変数はレイヤー合成後に確定originへ
展開します。ファイル用の`selection.host_groups`等をPythonモデルへ直接渡さないでください。
