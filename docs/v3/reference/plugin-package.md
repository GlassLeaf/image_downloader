<a id="plugin-package-and-trust-reference"></a>

# プラグインパッケージと信頼検証リファレンス

<a id="plugin-package"></a>
<a id="plugin-layout"></a>

サイト用は`<plugin-root>/site_plugins/<unit>/`、画像処理用は`<plugin-root>/image_processor_plugins/<unit>/`に配置します。
カタログは`<plugin-root>/catalog.json`です。必要なファイルはmanifest、入口と相対importする補助ソース、
manifestの`config_file`が指す作者YAMLです。YAMLのファイル名は固定ではありません。
作者YAMLは必須の`config`と、任意の`authentication`・`endpoints`をルートに持ち、各値はmappingです。
作者設定から選択originや順序は取得しません。
利用者の選択・接続・認証の設定と管理コマンドは[設定ガイド](../how-to/plugin-configuration.md)、
既存ホスト変数の変更は[手動移行ガイド](../how-to/plugin-configuration-migration.md)を参照してください。
この設定移行ではパッケージ・署名・catalogを変更しません。

旧環境の移行は[手動移行ガイド](../how-to/plugin-security-migration.md)に従ってください。
設定・catalog・manifestの番号は維持しますが、新旧形式は構造上区別します。起動時変換はありません。

<a id="plugin-signer-metadata"></a>

## 署名ツールのmetadata

`plugin-metadata.json`は署名ツールの入力で、実行時には読みません。必須キーは
`id`、`publisher`、`version`、`kind`、`capabilities`、`entry`、`config_file`です。
旧入力の`match_priority`も受理しますが、捨てて新manifestを生成し、選択には使用しません。
新しいmetadataには指定しないでください。入力は未知のフィールドもフィールドの欠落も許さない厳密なオブジェクトです。

<a id="plugin-manifest"></a>
<a id="manifest-and-file-tree"></a>

## 新署名形式

### 耐量子署名

耐量子署名は任意です。配布者は署名方式を選び、利用者は対応する鍵セットを承認します。ローカルのソースから本体を導入するときは、`python -m pip install ".[pqc]"` でML-DSA対応の依存を選べます。署名と検証には、ML-DSA-65が使える暗号バックエンドが必要です。

| 署名プロファイル | 順序付きの必須署名 |
| --- | --- |
| `ml-dsa-65` | ML-DSA-65 |
| `ml-dsa-65-ed448` | ML-DSA-65、Ed448 |
| `ml-dsa-65-p384` | ML-DSA-65、ECDSA P-384/SHA-384 |

`jcs-detached-v2` の外側は `signature_format, profile, manifest, keys, signatures` で構成されます。内側の `schema_version` は整数の2で、プラグインの `api_version` は文字列の `"3"` です。各ファイルのダイジェストはSHA-512です。`file_tree_sha512` はツリーをRFC 8785で正規化したバイト列のSHA-512です。

`keys` は `algorithm, public_key` を持つオブジェクトの配列です。`signatures` は同じ順序の署名値の配列です。公開鍵と署名値はパディング付きBase64で格納します。ML-DSA-65の公開鍵は1,952バイト、署名は3,309バイトです。Ed448はそれぞれ57、114バイトです。P-384の公開鍵は97バイトの非圧縮SEC1点、署名はASN.1 DERです。アルゴリズム識別子は順に `ml-dsa-65`、`ed448`、`ecdsa-p384-sha384` です。

署名対象はASCIIの `image-downloader/plugin-manifest/jcs-detached-v2`、NULバイト、`signature_format, profile, manifest, keys` を含むオブジェクトのRFC 8785正規化バイト列を連結したものです。全成分がこのバイト列に署名します。`manifest_digest` はその署名対象全体のSHA-512です。鍵セット指紋は `image-downloader/plugin-key-set/v2`、NULバイト、`profile, keys` を含むオブジェクトの正規化バイト列を連結してSHA-512で計算し、小文字の16進表記に `sha512:` を付けます。

### Ed25519の分離署名

新しいwrapperは`signature_format: "jcs-detached"`、`manifest`、`signatures`だけを持ちます。
内側の厳密なmanifestは次の11フィールドです。

| フィールド | 条件 |
| --- | --- |
| `schema_version` | 整数`1` |
| `id` | 逆DNS形式のID |
| `publisher` | 逆DNS形式の発行者。`id`は`publisher + "."`で始まる |
| `version` | PEP 440形式の文字列 |
| `api_version` | 文字列`"3"` |
| `kind` | `site_plugin`または`image_processor_plugin` |
| `capabilities` | 情報表示用の文字列リスト。権限を付与しない |
| `entry` | 相対パス`file`と空でない`class` |
| `config_file` | 作者YAMLの相対パス（`.yaml`） |
| `file_tree` | 相対パスからSHA-256へのmapping |
| `file_tree_sha256` | RFC 8785正規化したtreeのSHA-256 |

`signatures`は署名付きなら一件、未署名なら空配列です。署名要素は
`algorithm`、`key_id`、`public_key`、`signature`だけを持ち、現在のalgorithmは`ed25519`のみです。
公開鍵はraw 32 bytesのBase64、`key_id`はraw公開鍵のSHA-256（小文字hex）、署名は64 bytesのBase64です。
鍵の比較・承認にはalgorithmとkey_idの組を使います。

署名対象はASCII prefix `image-downloader/plugin-manifest/jcs-detached\0`（末尾はNUL byte）に、
以下のオブジェクトをRFC 8785で正規化したbytesを連結したものです。

```json
{
  "signature_format": "jcs-detached",
  "manifest": "<内側のmanifestオブジェクト>",
  "signer": {"algorithm": "ed25519", "key_id": "<鍵ID>", "public_key": "<公開鍵>"}
}
```

`manifest_digest`は内側manifestのRFC 8785 bytesのSHA-256です。
アルゴリズム等の署名者情報は署名対象に含まれ、署名付きcatalog pinでも照合します。
新形式の検証失敗から旧形式へ再解釈しません。未知形式・未知アルゴリズム・重複JSONキー・新旧wrapperの混在は拒否します。
同じ版で署名形式や内容を変更すると再承認できません。新形式へ再署名して配布する場合はpackage versionを進めてください。

### 旧署名形式の検証

旧wrapperは厳密な`{manifest, signature}`です。内側は上記11フィールドに
`match_priority`、`public_key`、`key_id`を加えた14フィールドからなる厳密なオブジェクトです。
従来のUTF-8・コードポイント順JSON正規化、digest、Ed25519署名対象を維持します。
旧`match_priority`は署名対象として保持しますが、ルーティングには使用しません。既存パッケージの一括再署名は不要です。

<a id="relaxed-manifest-used-by-bypass-modes"></a>

旧緩和wrapperは`bypass-all`・`bypass-signature`で使用できます。`signature`は省略可能で、
内側の必須項目は`id, kind, entry`です。従来のcontent pin用digestを保つため、
欠落した`match_priority`を`0`で補完します。API・schema番号を指定した場合は対応番号に限ります。
新wrapperを緩和wrapperとして解釈することはありません。

<a id="source-loading-and-relative-imports"></a>

## 内容と読み込み

treeは`manifest.json`と`__pycache__/*.pyc`を除く全通常ファイルを含みます。
入口、作者YAML、metadata、補助モジュールも対象です。リンク、再解析ポイント、ハードリンク、通常ファイル以外を拒否します。
絶対パス、drive、親参照、曖昧なパス表現を拒否します。

入口とプラグイン名前空間内の相対importは、受理したtreeのhashと照合した同じソースbytesからコンパイルします。
作者YAMLも、検証した同じbytesをparseします。`bypass-signature`のcontent pinは実測treeを固定します。
`bypass-all`はhash照合を省略しますが、パス安全性と実行契約を省略しません。
すべてのモードでプラグイン内のpycを読み書きせず、ソースなしpycとnative extensionを拒否します。
通常の外部ライブラリimportは標準の仕組みを使います。

通常の起動準備・list・doctor・install・trustはプラグインをimport・生成しません。
選択されたサイトと必要な画像処理チェーンだけを実行時に生成し、設定検証して使用します。
生成済みインスタンスは失敗時もcleanupし、成功した操作のimport名前空間はruntimeのcloseまでキャッシュし、失敗した取得では最後の使用が終わった時点で解放します。
同じruntimeで承認状態が変わった場合は再作成を要求します。実行中のPythonコードを即時停止する仕組みではありません。
PythonコードのOS上の隔離は提供しません。
明示的な開発ツールの編集可能ソースは別の実行経路です。署名・tree・承認・失効の検証を省略し、
診断の`editable_sources`と`development_skipped`、各ソースの警告へ記録します。
strict設定でも、この開発用ソースを署名検証成功として表示しません。

<a id="catalog-and-verification"></a>
<a id="plugin-catalog"></a>

## カタログと検証

rootは `schema_version`、`catalog_format: "trust-pins"`、`plugins` で構成します。スキーマ1と2を読み、最初の耐量子形式の承認を記録するときに2へ移行します。スキーマ2には既存のEd25519 pinも格納できます。IDの重複と未知フィールドを拒否します。`catalog_format` 導入前のカタログには従来の手動移行が必要です。

共通フィールドは`id, kind, manifest_digest, revoked, approval_type, manifest_format, canonicalization`です。

- signed pinは`publisher, version, public_key, key_id, file_tree_sha256, signature_algorithm, highest_approved_version`を追加します。
- 耐量子形式のsigned pinでは `public_key, file_tree_sha256, signature_algorithm` の代わりに `keys, file_tree_sha512, signature_profile` を記録します。
- content pinは`content_digest, signed_history`を追加します。署名付き承認履歴がなければ`signed_history: null`、あれば直前のsigned entry全体を保持します。
- Ed25519のmanifest形式はsignedで `legacy|jcs-detached`、contentで `legacy-relaxed|jcs-detached` です。耐量子形式のsignedとcontentは `jcs-detached-v2` です。
- 正規化方式は旧形式が`legacy-json-v1`、新形式が`rfc8785`です。
- content digestは実測treeを該当形式で正規化してハッシュした値です。Ed25519形式はSHA-256、耐量子形式はSHA-512を使います。最高承認版は許可したdowngradeでも下げません。

| モード | 必須検証 | 失効 |
| --- | --- | --- |
| `strict` | 完全なmanifest・署名・tree・signed pin | 既知の失効を拒否 |
| `bypass-catalog` | 完全なmanifest・署名・tree。既知の耐量子承認があればそのプロファイルを要求 | 既知の失効を拒否。不正catalogは停止 |
| `bypass-signature` | 承認済みmanifestと実測内容の一致。signed/content pinを許可 | 既知の失効を拒否 |
| `bypass-all` | 最小metadata・パス安全性・実行契約 | 無視を許可 |

四モードは共通・profileの`security.plugin_verification`へ保存でき、一時指定が優先します。
`warn`・`off`は受理しません。診断はモード、設定元、省略項目、失効確認の可否を示します。
省略した検証を成功扱いにしません。catalogが存在しない場合、失効は未確認です。

<a id="plugin-signing"></a>
<a id="plugin-signing-workflow"></a>
<a id="management-policy"></a>

## 管理操作と秘密鍵

署名付きinstall・trustの初回承認は、別の信頼できる経路で得た指紋を `--expected-key-id` に指定します。Ed25519では従来のSHA-256指紋、耐量子署名では `sha512:<hex>` の鍵セット指紋を使います。
鍵変更は`--allow-key-change`と新fingerprint、downgradeは`--allow-downgrade`、
失効解除は`--restore-trust`を要求します。同じ版の内容変更は拒否し、発行者・種別も変更できません。
`--yes`は対話確認を省略するだけです。実行時bypass指定から承認を作成しません。

`install --allow-unsigned`はファイルを配置し、既存の承認・失効・版履歴を維持します。
content承認は `trust --content-digest` に正規化した実測ツリーのダイジェストを指定して別に行います。利用できるモードは `bypass-signature` です。
uninstallは実体を削除しても履歴を残します。`--forget-trust`を明示した場合だけ履歴を削除します。
`revoke`は実体を残して失効状態を記録します。

新規鍵は暗号化PKCS#8で保存します。対話端末または`--passphrase-stdin`からパスフレーズを読み、
コマンド引数やログへ書きません。POSIXは0600、Windowsは現在ユーザー・SYSTEM・管理者に限定したDACLを設定します。
既存の暗号化されていない鍵は読み取り可能で、自動置換しません。秘密鍵はプラグインのtree外に置き、
リポジトリ・配布物に含めないでください。

Ed25519を署名ツールの既定とします。耐量子形式への移行や鍵セット変更には、最高承認版より新しい版が必要です。通常更新では承認済みプロファイルに必須だった方式を取り除けません。別の耐量子プロファイルへの緊急切替は、失効後に独立した経路で新しい指紋を確認し、`--restore-trust`、`--allow-key-change`、`--expected-key-id` で再承認します。内容固定への切替はこの承認履歴を保持します。手順は [耐量子署名への移行](../how-to/plugin-security-migration.md#pqc-signature-migration) を参照してください。

installのステージと旧版退避先は、最終保存先と同じ種類別ディレクトリ内の
`.id-install-transactions/<transaction-id>/`へ置きます。種類別ディレクトリが別マウントでも、
配置・退避のrenameは同じファイルシステム内で完結します。`owner.json`で所有を確認したこの予約領域だけを
探索・保存先検索・uninstall検索から除外します。他の隠しディレクトリは除外しません。
リンク・再解析ポイント、所有者不明の内容、予約名を使うプラグインは拒否し、自動削除しません。

公開前に版付き内部記録`transaction.json`、旧カタログ`catalog.before.json`（存在した場合）、
期待する新版カタログ`catalog.expected.json`を保存します。記録にはplugin ID、保存先名、新旧の内容ダイジェスト、
旧カタログの有無、処理段階を含めます。公開失敗時は重大例外でも旧版とカタログの復元を試みます。
復元失敗は元の例外を置き換えず、関連データを残して固定文言で警告します。
カタログ置換後に例外が出ても、保存先とカタログが期待する新版と一致すれば確定結果を保持します。
確定後の通常の後始末失敗は警告に留め、重大例外は伝播します。
`publishing`または`recovery_required`が残るrootへの後続の変更操作は拒否します。

<a id="install-recovery"></a>

### installの強制終了・復元失敗後の手動復旧

強制終了後の自動復旧は行いません。作業中は旧版・新版・カタログの退避情報を保持してください。

1. 同じplugin rootを使う関連プロセスをすべて停止します。
2. 予約領域の所有者マーカーと内部形式の版（現在は1）、transaction ID、plugin ID、保存先名を確認します。
   `candidate`が新版候補、`.previous`が旧版退避先です。名前だけで削除対象を決めず、manifestと
   記録の内容ダイジェストを実データと照合します。新旧カタログの内容も照合します。
3. 保存先と実カタログが期待する新版に一致するなら確定済みとして確認します。
   未確定なら検証できた旧版と旧カタログを対として復元します。初回導入では旧版・旧カタログが
   存在しなかったことも確認します。自分の新版と確認できない保存先や、別途変更されたカタログを上書きしません。
4. 署名・ファイルツリー・カタログの整合を再検証し、`doctor --json`で確認します。
   実状態の確認後にのみ記録を`committed`または`rolled_back`として扱い、所有を確認できた一時データを整理します。
   確認できなければデータを残し、変更操作を再開しません。

install・trust・revoke・uninstallには確認が必要です。非対話では`--yes`と、各変更に必要な承認オプションを指定します。
秘密鍵の新規生成は、署名ツールで`--create-key`を明示した場合に限ります。

<a id="plugin-signing-workflow"></a>

<a id="reproducible-bundled-signer-workflow"></a>

### 付属の署名ツールで再現可能な手順を実行する

付属の署名ツールは、ローカルで管理する鍵を使いやすくするための補助ツールであり、実行時の依存ではありません。`plugin-metadata.json`も、実行時に読む2つ目のmanifestではありません。入口のモジュール、補助モジュール、作者既定値のYAML、8フィールドを過不足なく持つ`plugin-metadata.json`を用意してから、次を実行します。

```powershell
# 利用者が管理する保護されたパスに、Ed25519秘密鍵を一度だけ作成する。
python tools/sign_local_site_plugin.py --key C:\secure\image-downloader-plugin.pem --create-key .\my-plugin

# ソース・既定値・補助ファイルを変更したら、file_tree・ダイジェスト・署名を再生成する。
python tools/sign_local_site_plugin.py --key C:\secure\image-downloader-plugin.pem .\my-plugin

# 生成したmanifestを検証してコピー・pin登録し、検査する。
image-downloader plugin install .\my-plugin --yes
image-downloader doctor --json
```

署名ツールは`plugin-metadata.json`だけを入力として読み、`manifest.json`を生成します。`file_tree`には`manifest.json`を除く全通常ソースファイルを含めます。署名後のmanifestは手動で編集しないでください。メタデータ、作者既定値のYAML、ソースを先に変更し、署名ツールを再実行します。`plugin install`は既定でソース・ツリー・署名・クラスを厳密に検証し、対応するpinをカタログに作成します。`image-downloader plugin trust SOURCE --yes`は、すでに配置したソースをpinで固定する場合だけに使ってください。テンプレートには手動で同じ操作をする手順と`sample_plugin.yaml`の対応関係、ソースの例には署名済みのサイト用・画像プロセッサー用プラグインがあります。

作者YAMLのトップレベルは必須の `config` と任意の `authentication`・`endpoints`。共通設定はコアが検証し、`validate_config()` には `config` だけを渡す。[認証API移行手順](../how-to/authentication-migration.md)を参照する。
