# 用途別ホスト変数への手動移行

config_versionは2、APIは3、manifest/catalogのschema_versionは1のまま、ユーザー設定の受理項目を変更しました。
新旧の別名対応はありません。旧名称・旧参照式を通常読み込みで検出すると停止します。
この移行の専用コマンド・変換スクリプト・起動時書換えはありません。
既存の`config migrate`は未版付けの旧設定を対象とする従来の処理であり、この変更には使用しません。
その出力にも以下の手動確認が必要です。

## 1. 保存して別環境へコピー

同じrootを使うプロセスを停止し、旧バイナリと設定一式を対応づけて保存します。
未解決のプラグインinstallトランザクションがあれば、先に[復旧手順](plugin-security-migration.md)で処理します。
別の設定ディレクトリへコピーして編集し、元の設定を保存してください。例えば未使用のコピー先に対して:

```powershell
Copy-Item -LiteralPath C:\Config -Destination C:\Config-new -Recurse
```

この例は設定だけのコピーです。データ・プラグイン配置先を分離する場合はそれぞれも保存し、コピー先の
`storage.data_root`・`plugins.root`を変更します。旧・新プロセスを同じデータrootで並行実行しません。
プラグインのmanifest・ソース・作者YAML・署名・catalog・承認pinは編集しません。再署名・再承認は不要です。

## 2. 認証用の名前を変更

全profileのauth.yamlを点検し、プラグイン直下の`host_groups`だけを`auth_host_groups`へ変更します。
binding内の参照は`${auth_host_groups.<name>}`へ変更します。

```yaml
# 旧auth.yamlの抜粋（通常読み込みでは拒否）
plugins:
  com.example.gallery:
    host_groups: {account: [gallery.example.com]}
    bindings:
      personal:
        origins: ["https://${host_groups.account}"]
        credential_access: allow
        login: ask
        credentials: {password: GALLERY_PASSWORD}
```

```yaml
# 新auth.yamlの完成例
plugins:
  com.example.gallery:
    auth_host_groups: {account: [gallery.example.com]}
    bindings:
      personal:
        origins: ["https://${auth_host_groups.account}"]
        credential_access: allow
        login: ask
        credentials: {password: GALLERY_PASSWORD}
    connections:
      host_groups: {services: [gallery.example.com]}
      endpoints:
        api: {origin: "https://api.${connections.host_groups.services}", auth: none}
```

## 3. 接続用と選択用を分けて転記

ユーザーauth.yamlの`connections.host_groups`の定義は維持し、endpointの式だけを
`${connections.host_groups.<name>}`へ変更します。`${config.*}`・`${operation.*}`はそのままです。
**作者YAMLの`${host_groups.*}`は変更しません。** 固有config内の文字列も機械的に置換しません。

従来selectionが参照していた接続用グループを、各plugin-settingsの`selection.host_groups`へコピーし、式を変更します。
endpointでも使う一覧は接続用にも残します。機械的に移動するとendpointの参照が壊れます。
共通だけでなくprofile・site・profile内siteの上書きも対応させてください。

```yaml
# 新app.yamlの完成例
config_version: 2
site_plugins:
  order: [com.example.gallery]
```

```yaml
# 新plugin-settings/com.example.gallery.yamlの完成例
selection:
  host_groups:
    input: [gallery.example.com]
  origins: ["https://${selection.host_groups.input}"]
```

直接記述したoriginや、既存の明示順序・enabledは維持できます。転記後は三用途の同名グループが独立するため、
以後同じサイトを追加するときも、どの範囲を増やすか用途ごとに判断してください。
配列は上位レイヤーで全置換です。同名bindingも全置換し、必要なorigins・credential_access・loginを揃えます。

## 4. 照合・検証して切り替える

旧新の全ID・順序・enabled・各用途のグループ・展開origin・binding・credential参照名・session方針を手動照合します。
設定検証だけでは、構文上正しい転記漏れや意図した許可範囲までは判定できません。

```powershell
image-downloader config validate --config C:\Config-new\app.yaml
image-downloader config explain --config C:\Config-new\app.yaml --profile work --url https://gallery.example.com/work --json
image-downloader doctor --config C:\Config-new\app.yaml --profile work --host https://gallery.example.com/work --json
```

利用するprofile・siteごとに表示を確認し、静的検証の後に実際のURLで明示的な実行確認を行います。
doctorは外部コードを実行せず、matchesや通信・ログインの成功は保証しません。
問題がなければ起動設定を新バイナリとコピー先設定へ切り替えます。
失敗時はプロセスを停止して、保存した旧バイナリと旧設定の組合せへ戻します。
データ・プラグインrootも分離した場合は、それぞれ対応する旧rootへ戻してください。
新しい設定ファイルだけを旧環境へ戻さないでください。

移行後の通常操作は[設定・管理コマンドの手順](plugin-configuration.md)を参照してください。
