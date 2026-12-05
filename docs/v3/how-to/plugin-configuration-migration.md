# auth-targets設定への手動移行

config_versionは2、APIは3、manifest/catalogのschema_versionは1、catalog_formatはtrust-pinsを維持します。
メインに`config_format: auth-targets`を追加する受理形式の変更です。旧形式・混在・未知形式は通常CLIで停止します。
移行専用コマンド・変換スクリプト・起動時書換えはありません。既存config migrateも今回の用途には拡張しません。
[現行設定と完全な例](plugin-configuration.md)を参照し、ユーザー自身で編集・照合してください。

## 1. 旧環境を停止・保存

同じrootを使う全プロセスを停止します。未解決のinstallトランザクションは先に[復旧](plugin-security-migration.md)します。
旧バイナリ・設定一式・plugin root・data rootを対で保存し、既存`vault backup`で保管庫バックアップも保存します。
旧環境のバックアップコマンドは旧バイナリで実行します。パスフレーズを引数・ログへ残しません。

## 2. 独立した移入先を作る

別の設定・plugin root・data rootを用意します。未使用のコピー先への通常操作例:

```powershell
Copy-Item -LiteralPath C:\Config -Destination C:\Config-new -Recurse
Copy-Item -LiteralPath C:\Plugins -Destination C:\Plugins-new -Recurse
```

新data rootは空で作り、保管庫を移すなら既存backup/restoreで独立した保管庫を作ります。
OSに紐づいた鍵の保存領域をファイルコピーだけで移さず、旧新環境で同じ保管庫を並行使用しません。
移入先の`storage.data_root`・`plugins.root`を新しい絶対パスへ変更します。
manifest・作者YAML・ソース・署名・catalog・承認pinは編集しません。再署名・再承認は不要です。

## 3. プラグイン設定へ転記

全profile・siteも確認します。メインapp.yamlへ`config_format: auth-targets`を追加し、site_plugins.orderを維持します。

| 旧ユーザー設定 | 新ユーザー設定 |
| --- | --- |
| auth.yaml `plugins.<id>.connections` | plugin-settings/id.yaml `connections` |
| 同 `bindings.<name>.credentials` の対応表 | 同ファイル `credentials.<set-name>` |
| 同 `bindings.<name>.credential_access/login` | 同ファイル `auth.bindings.<name>.access` |
| 同 `defaults.session` | 同ファイル `auth.defaults.session` |
| bindingの`session` | 新bindingの`session` |

bindingにはcredentialsのセット名と、accessの三権限すべてを記載します。既存Cookieの利用を続ける意図なら`auth_use: allow`、利用禁止ならdenyを明示します。
資格情報・ログイン許可からauth_useを推測しません。セットはbindingごとでも構いません。同名セット・bindingはprofileで全置換です。
selection.host_groupsと選択式は維持します。接続用は`${connections.host_groups.name}`、認証用は`${auth_host_groups.name}`です。
さらに前の`${host_groups.*}`を使うユーザー設定なら用途を確認して書き直します。作者YAML・固有configの文字列は変更しません。
siteに認証項目を転記できません。接続はsiteのplugin-settingsへ、認証方針は共通/profileへ整理します。

## 4. 認証originを直接指定するか共有する

共有しないoriginはauth.bindings.name.originsへ直接書きます。共有する場合だけauth.yamlのtargetsへ転記し、bindingからtarget名を参照します。
auth_host_groupsはauth.yamlのトップレベルへ集約します。異なるプラグインの同名変数が異なる値なら明示的に別名を選びます。自動共通化はしません。
bindingはtargetかoriginsの一方だけです。旧auth.yamlのpluginsは転記後に削除します。smtp・executionはそのままです。

以下は移行後の完成例です。

```yaml
# migrated/app.yaml
config_version: 2
config_format: auth-targets
site_plugins: {order: [com.example.gallery]}
```

```yaml
# migrated/auth.yaml
auth_host_groups: {gallery: [gallery.example.com]}
targets:
  gallery: {origins: ["https://${auth_host_groups.gallery}"]}
```

```yaml
# migrated/plugin-settings/com.example.gallery.yaml
selection: {origins: [https://gallery.example.com]}
connections:
  host_groups: {identity: [login.example.com]}
credentials:
  personal: {password: GALLERY_PASSWORD}
auth:
  bindings:
    main:
      target: gallery
      credentials: personal
      access: {credential_access: allow, login: ask, auth_use: allow}
```

## 5. 照合・検証・再ログイン

旧新の全ID・順序・enabled・origin・変数・資格情報参照・三権限・保存方針を手動照合します。静的検証では意図した転記漏れまでは判定できません。

```powershell
image-downloader config validate --config C:\Config-new\app.yaml
image-downloader config explain --config C:\Config-new\app.yaml --profile work --url https://gallery.example.com/work --json
image-downloader doctor --config C:\Config-new\app.yaml --profile work --host https://gallery.example.com/work --json
```

静的検証後、利用するprofile・siteごとに実行を確認して再ログインします。doctorは外部コード・matches・通信・ログインを実行しません。
新形式は旧profile共通Cookieを読み込みません。必要な場合だけ旧環境からexportし、移入先を明示して通常importします。

```powershell
image-downloader cookie import C:\Backup\gallery.enc --config C:\Config-new\app.yaml --plugin com.example.gallery --binding main
```

永続bindingのみ対象です。対象外Cookieを含む入力は全体を拒否し、自動割当て・一括移行を行いません。不要な他サイトCookieを移さず再ログインを選べます。
新Cookieコンテナも保管庫の暗号化・サイズ制限・鍵更新・復旧・backup/restore対象です。任意トークンの汎用永続化は追加しません。

## 6. 切替・切戻し

確認後、起動設定を新バイナリ・新設定・新plugin root・新data root・独立保管庫へ切り替えます。
失敗時は全プロセスを停止し、保存した旧バイナリ・旧設定・各旧root・旧保管庫の組合せへ戻します。
新設定・新カタログ・新Cookieファイルだけを旧環境へ戻しません。新旧の保存領域は自動同期されません。
