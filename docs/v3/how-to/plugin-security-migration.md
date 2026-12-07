# プラグイン選択・信頼設定の手動移行

<a id="pqc-signature-migration"></a>

## 現行Ed25519から耐量子署名へ移行する

1. 同じプラグインルートを参照する本体を先にすべて更新します。対応本体は従来のスキーマ1と、耐量子承認を保存するスキーマ2を読みます。旧本体を使い続ける端末には、スキーマ1のルートを用意します。切替前にカタログと配置済みファイルを整合する状態で保管します。
2. 作者は `plugin-metadata.json` の版を最高承認版より新しくし、プラグインのソースツリー外に鍵を用意して署名します。例えば、ML-DSA-65＋Ed448の初回は次のように実行します。以降、同じ鍵で署名する場合は `--create-key` を省略できます。

~~~powershell
image-downloader-dev sign C:/build/gallery --signature-profile ml-dsa-65-ed448 --key C:/keys/gallery-ml.pem --component-key C:/keys/gallery-ed448.pem --create-key
~~~

ML-DSA-65単独は `--signature-profile ml-dsa-65` を指定します。P-384併用は `--signature-profile ml-dsa-65-p384` を選び、2本目にP-384鍵を指定します。非対話の `--passphrase-stdin` では、暗号化済みまたは新規作成する各鍵に対して、主鍵から順に1行ずつ入力します。プラグインID・方式・出力された鍵セット指紋は、配布ファイルから独立した信頼できる経路で利用者に案内します。

3. 利用者は鍵セット指紋を確認し、新版をインストールします。既存の承認を切り替える例です。以下の指紋は配布者から別経路で確認した値に置き換えます。

~~~powershell
image-downloader plugin install C:/build/gallery --allow-key-change --expected-key-id "sha512:<確認した鍵セット指紋>"
image-downloader doctor --json
~~~

4. `doctor --json` でプラグインの `signature_profile`、検証結果、鍵セット指紋を確認します。同じ鍵セットでの次回更新は通常の `plugin install` で行えます。初回の耐量子形式の承認でカタログをスキーマ2に移行します。

鍵を失効させた後に別の耐量子プロファイルに切り替えるときは、旧鍵の署名だけに依存せず新しい鍵セットを確認します。最高承認版より新しい配布版に `--restore-trust`、`--allow-key-change`、`--expected-key-id` を指定します。切替済みのコードを戻す場合は、承認済みの方式で正常だったソースを新しい版として再署名できます。カタログとファイルの両方を巻き戻す場合は承認履歴も戻るため、別経路で確認した信頼情報から再承認します。

## 旧選択設定と旧カタログの移行

この節は、`catalog_format: "trust-pins"` 導入前の選択設定とカタログを対象とします。移行はユーザーが手動で行います。変換コマンド、起動時変換、信頼の自動再登録はありません。
既存の`config migrate`は以前の設定形式を対象とするもので、この手順の代わりにはなりません。既存コマンドの旧v2出力を使う場合も、今回の選択設定とモードの手動確認が別途必要です。

この手順で移行するEd25519環境では、`config_version: 2`、カタログとmanifestの`schema_version: 1`、`api_version: "3"`を使用します。移行先のカタログには`catalog_format: "trust-pins"`を指定します。
形式識別子の導入前のカタログは、通常の検証・管理操作で拒否します。旧署名付きパッケージは引き続き検証でき、移行のための再署名は不要です。

## 1. 旧環境を停止して保存する

同じplugin rootを使うCLI、組込みアプリ、開発ツールをすべて停止します。
未解決の`publishing`／`recovery_required`がある場合は、先に[installの手動復旧](../reference/plugin-package.md#install-recovery)を完了してください。
トランザクションの記録を名前だけで判断して削除してはいけません。

旧バイナリ、設定ディレクトリ全体、plugin root全体を一組として保存します。
`catalog.json`には実体がないIDの承認・失効情報もあるため、配置済みディレクトリの一覧だけで保存対象を決めないでください。
旧版の停止中にコピーし、移行が完了するまで旧環境への書込みを再開しません。

## 2. 別の配置先へコピーする

例では旧設定を`D:\image-downloader-old\conf`、旧plugin rootを`D:\image-plugins-old`とします。
新しい配置先が存在しないことを確認してから、エクスプローラー等でそれぞれをコピーします。
PowerShellを使用する場合のコピー例は以下です。

```powershell
Copy-Item -LiteralPath 'D:\image-downloader-old\conf' -Destination 'D:\image-downloader-new\conf' -Recurse
Copy-Item -LiteralPath 'D:\image-plugins-old' -Destination 'D:\image-plugins-new' -Recurse
```

コピー先のメイン`app.yaml`で`plugins.root`を`D:/image-plugins-new`に変更します。
旧パッケージの`manifest.json`、入口・補助ソース、作者YAML、署名対象のmetadataは変更しません。
既存の保存データと認証情報の扱いは従来の設定に従います。並行して実行確認する場合は、
`storage.data_root`や出力先も分離し、本番データと競合しないようにします。

## 3. 選択設定を編集する

メイン設定には`site_plugins.order`を必ず明記します。自動選択する外部サイトプラグインのIDを、希望する順に並べます。
空配列は「外部プラグインを自動選択しない」という明示的な設定です。

```yaml
config_version: 2
plugins:
  root: D:/image-plugins-new
site_plugins:
  order:
    - com.example.gallery
    - com.example.other
security:
  plugin_verification: strict
fallback:
  generic_html:
    enabled: true
```

各IDの`plugin-settings/<id>.yaml`に、ユーザーが許可する選択範囲を書きます。

```yaml
selection:
  origins:
    - https://example.com
    - https://*.example.com
enabled: true
config: {}
```

scheme、正規化host、実効portを比較します。`https://example.com`と`:443`は同じoriginです。
`*.example.com`は`a.example.com`だけに一致し、`example.com`や`a.b.example.com`には一致しません。
複数候補が一致しても具体性では順位を付けず、orderの先頭を選びます。登録IDにoriginがなければ設定エラーです。

選択用host groupは`plugin-settings/<id>.yaml`の`selection.host_groups`へ定義します。
以前の接続用グループを参照する設定からは[用途別ホスト変数の手動移行](plugin-configuration-migration.md)が必要です。

```yaml
selection:
  host_groups:
    input: [example.com, example.net]
  origins: ['https://${selection.host_groups.input}']
```

認証binding用host groupとは別の名前空間です。未定義・空のgroupは拒否します。
`${config.*}`や`${operation.*}`は使用できません。CDNや認証先を入力サイトの許可範囲へ自動追加しません。

全profileとsite配下も点検します。設定は共通→profile→siteの順で合成され、配列は置換されます。
`security.plugin_verification`は共通・profileにのみ記載できます。
旧`match_priority`・`selection_priority`は新しい選択順を決めません。旧値を参考にする場合も、順序と対象originはユーザーが決定します。
旧値を表示するだけのPowerShell例です。出力から新しいorderやcatalogを生成する処理はありません。

```powershell
(Get-Content -LiteralPath 'D:\image-plugins-old\catalog.json' -Raw | ConvertFrom-Json).plugins |
    Select-Object id, selection_priority, revoked
(Get-Content -LiteralPath 'D:\image-plugins-old\site_plugins\gallery\manifest.json' -Raw | ConvertFrom-Json).manifest |
    Select-Object id, match_priority
```


旧`warn`・`off`はそのまま使えません。四モードの境界は[検証仕様](../reference/plugin-package.md#catalog-and-verification)で確認し、明示的に選び直します。
`strict`では未署名・content pinを利用できません。`bypass-signature`でも内容pinと失効確認は必要です。
失効まで無視できるのは`bypass-all`だけです。旧`off`から機械的に移し替える手順は提供しません。

選択されたIDが未配置、種別不一致、検証失敗、設定検証失敗、`matches=False`の場合は停止します。
次順位や汎用HTMLへは進みません。汎用HTMLは自動選択の対象がない場合だけ利用します。
リスト外のIDも`--plugin`で指定できますが、enabled・origin・検証・matchesは必要です。
`--force-plugin`が省略するのはmatchesだけです。

Pythonから`PluginRuntime`を直接使う組込みコードでは、旧`resolve`・`processor`・`validate_all`を、
純粋な`plan_selection`、非同期の`acquire_site`・`acquire_processor`、静的な`doctor_validate`へ変更してください。
取得に成功したインスタンスは、呼出側がfinallyでcleanupし、`release(record)`を呼びます。
通常の`DownloadService`操作ではこの所有権を内部で管理します。[ライブラリAPI](../reference/library-api.md#security-facade)を参照してください。
据え置く`api_version: "3"`はプラグインフックの契約であり、これらのホスト側Python APIの旧呼出し形式を保証するものではありません。


## 4. コピー先catalogを編集する

UTF-8（BOMなし）のJSONとして保存します。重複キー・未知フィールド・新旧形式の混在は拒否します。
旧カタログの全IDを転記し、失効済み・実体削除済みのエントリーも残してください。

転記時に必要な操作の一覧です。失効や承認履歴を消して読み込めるようにする手順ではありません。

| 対象 | 手動操作 |
| --- | --- |
| ルート | `schema_version: 1`を維持し、`catalog_format: "trust-pins"`を追加 |
| 全entry | ID・kind・revokedを維持し、`selection_priority`を削除 |
| 署名付きpin | 発行者・版・公開鍵・鍵ID・両digestをそのまま転記し、以下の形式情報を追加 |
| content pin | 両digestをそのまま転記し、content承認・旧緩和形式・旧正規化方式を指定。署名付き承認へ昇格させない |
| 失効済み・実体削除済みID | ファイルがなくてもentryを残す |

署名付き旧entryでは、次のフィールドを**値を変えず**転記します。
`id, kind, publisher, version, public_key, key_id, manifest_digest, file_tree_sha256, revoked`。
`selection_priority`を削除し、以下を追加します。

| 追加フィールド | 値 |
| --- | --- |
| `approval_type` | `"signed"` |
| `manifest_format` | `"legacy"` |
| `canonicalization` | `"legacy-json-v1"` |
| `signature_algorithm` | `"ed25519"` |
| `highest_approved_version` | 旧entryの`version`と同じ文字列 |

content pinでは`id, kind, manifest_digest, content_digest, revoked`をそのまま転記します。
`selection_priority`を削除し、`approval_type: "content"`、`manifest_format: "legacy-relaxed"`、
`canonicalization: "legacy-json-v1"`、`signed_history: null`を追加します。
署名付きpinへ昇格させたり、公開鍵や版を推測して補充したりしません。

以下は完成形の構造例です。`<旧…>`の箇所を旧entryの実値へ置換します。ID・版・失効状態も元の値を維持してください。

```json
{
  "schema_version": 1,
  "catalog_format": "trust-pins",
  "plugins": [
    {
      "id": "com.example.gallery",
      "kind": "site_plugin",
      "publisher": "com.example",
      "version": "1.0",
      "public_key": "<旧public_key>",
      "key_id": "<旧key_id>",
      "manifest_digest": "<旧manifest_digest>",
      "file_tree_sha256": "<旧file_tree_sha256>",
      "revoked": false,
      "approval_type": "signed",
      "manifest_format": "legacy",
      "canonicalization": "legacy-json-v1",
      "signature_algorithm": "ed25519",
      "highest_approved_version": "1.0"
    },
    {
      "id": "com.example.local",
      "kind": "site_plugin",
      "manifest_digest": "<旧manifest_digest>",
      "content_digest": "<旧content_digest>",
      "revoked": true,
      "approval_type": "content",
      "manifest_format": "legacy-relaxed",
      "canonicalization": "legacy-json-v1",
      "signed_history": null
    }
  ]
}
```

カタログのJSON整形・キー順からdigestを再計算してはいけません。旧署名と旧digestには従来の正規化方式を使います。
旧content pinで行っていた`match_priority: 0`の補完も検証実装が維持します。
旧catalogには過去の最高承認版の履歴がないため、それ以前の履歴は復元できません。現在記録された署名付き版が移行時の基準です。

以後の通常操作で署名付きpinをcontent pinへ変更した場合は、元の署名付きentry全体を`signed_history`に保持します。
手動移行時に署名履歴のない旧content pinへ、この履歴を作り足す必要はありません。

## 5. 照合と静的検証、実行確認

まず旧新catalogを目視で照合します。

- 全IDの集合、kind、失効状態が一致している。
- 署名付きpinの発行者・版・公開鍵・鍵ID・両digestを変更していない。
- content pinの両digestを変更していない。
- 最高承認版は、対応する旧署名付きentryの版になっている。
- すべてのprofile・siteで選択順と対象originを確認した。

通常の検証コマンドを新バイナリで実行します。

```powershell
image-downloader config validate --config 'D:\image-downloader-new\conf\app.yaml'
image-downloader doctor --config 'D:\image-downloader-new\conf\app.yaml' --host 'https://example.com/' --json
image-downloader plugin list --config 'D:\image-downloader-new\conf\app.yaml' --json
```

doctorは署名・内容・コア設定を静的検証します。import、生成、validate_config、matchesは実行しません。
選択結果の`matches: "not-executed"`は成功を意味しません。各profile・siteについて静的検証後、
安全な出力先で通常のinspect／download、または明示的な開発用checkを実行してください。
静的検証は、転記前catalogのエントリーが新catalogから抜けたことまでは検出できません。

新規承認・鍵変更には信頼できる別経路で得た鍵fingerprintが必要です。
既存承認の転記だけなら、すべてのプラグインをinstall／trustし直す必要はありません。
既存カタログ自体の信頼性に疑義がある場合は、単なる転記を新たな発行者確認の代わりにしないでください。

## 6. 切替と切戻し

検証完了後に通常の起動設定を新バイナリ・新設定・新rootへ切り替えます。
失敗した場合は新環境の全プロセスを停止し、保存した旧バイナリ・旧設定・旧rootの組合せへ戻します。
新catalogだけを旧rootへ戻してはいけません。旧環境は動作確認完了まで保持します。

選択範囲・署名検証は、信頼したPythonコードをOS上で隔離するものではありません。
プラグインは同じプロセスの権限で動作します。今回、OS sandboxとPQC署名の導入は行いません。
