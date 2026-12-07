# サイト別認証情報の読み取り・保存調査（2026-10-30）

現在の `src/image_downloader` と配布用 `plugin-sources` を対象に、認証情報の取得、永続化、保存先、暗号化、診断出力を確認した。旧版のサンプルとテストは現行機能に数えていない。実際のユーザー名・パスワード、環境変数の値、資格情報ストアの登録内容は取得していない。本調査では実装を変更していない。

サイト別のユーザー名・パスワードを**読み取る機能は存在する**。通常のアプリCLI／公開 `SecretProvider` には、これらを登録・更新・削除する機能はない。永続保存する場合は利用者が外部のkeyringツール等で登録する。アプリが自動保存するのは主にログイン後のCookieであり、こちらは独自に暗号化している。

## 取得・登録の流れ

設定には実際の認証情報ではなく、プラグインが要求する論理名と外部参照名の対応を書く。

```yaml
plugin_settings:
  local.image-downloader.csrf-login-gallery:
    secrets:
      username: USERNAME
      password: PASSWORD
```

`SiteOperationFactory.build()` は選択されたプラグインのIDと上記対応から `RuntimeSecrets` を作り、`PluginExecutionContext.secrets` に渡す。CSRFログインの配布サンプルは `context.secrets.get("username")` と `get("password")` を呼び、CSRFトークンとともに `/session` へPOSTする。

`RuntimeSecrets.get()` の取得順序は次のとおり。

1. `IMAGE_DOWNLOADER_PLUGIN_<ID_HEX>_<REFERENCE_HEX>` という環境変数を読む。それぞれの文字列をUTF-8で符号化し、大文字の16進表現にしたものを名前に使う。16進化するのは**変数名**であり、秘密値の暗号化ではない。
2. 環境変数が未設定または空なら、`keyring.get_password("image-downloader.plugin.<plugin-id>", "<REFERENCE>")` を呼ぶ。
3. 参照が未設定、またはkeyringで取得できなければ固定文言の `SecretNotFoundError` になる。keyringの例外も取得不能として扱う。

各 `get()` で再取得し、プロバイダー内には秘密値をキャッシュしない。ただし取得後の文字列はプラグインやHTTPリクエストのメモリーに存在し、OAuthサンプルはアクセストークンをインスタンス変数に保持する。

外部から登録する場合の例は次のとおり。**調査では実行していない**。keyringのコマンドは対話入力を使うため、値をコマンド引数に書く必要はない。

```powershell
python -m keyring set "image-downloader.plugin.local.image-downloader.csrf-login-gallery" USERNAME
python -m keyring set "image-downloader.plugin.local.image-downloader.csrf-login-gallery" PASSWORD
```

この `USERNAME` / `PASSWORD` はkeyringレコードの参照名であり、サイトの実際のログイン名ではない。サイトのログイン名もkeyring上では秘密値として保存する。登録時とアプリ実行時で同じPython環境／keyringバックエンドを使用する必要がある。

根拠:

- `src/image_downloader/credentials/plugin_secrets.py:13` — 取得順序、変数名、サービス名。
- `src/image_downloader/credentials/keyring.py:6` — keyringの読み取りと例外処理。
- `src/image_downloader/application/site_operation.py:174` — プラグインへの接続。
- `src/image_downloader/ports.py:35` — `SecretProvider` は `get()` のみ。
- `plugin-sources/csrf-login-gallery/csrf_login_gallery.py:34` — ログインPOST。
- `plugin-sources/oauth-media-api/oauth_media_api.py:40` — メモリー内のトークン更新。更新値をkeyringへ書き戻す処理はない。

例外として `examples/plugin-v3-feature-lab/lab.py:92` にkeyringへの登録・削除補助がある。ただしローカル検証用の固定ダミートークンだけを扱い、通常の資格情報管理機能ではない。現行本体の `keyring.set_password()` はCookie暗号鍵の保存に限られる。

## 保存先と暗号化

| 対象 | 保存・取得先 | 保護と範囲 |
| --- | --- | --- |
| サイトのユーザー名・パスワード・APIトークン | プラグインIDごとの環境変数、またはOS keyringの `image-downloader.plugin.<plugin-id>` | 環境変数の値はアプリでは暗号化しない。keyringの暗号化は選択されたバックエンドに依存する |
| 秘密情報の参照名 | main／profile／site YAMLの `plugin_settings.<id>.secrets` | 平文だが、正しく使えば秘密値そのものは含まない |
| ログイン後のCookie | `<data-root>/profiles/<profile>/cookie/cookies.enc` | AES-256-GCM。32バイトの乱数鍵、保存ごとに12バイトの乱数nonce。復号時に認証タグを検証する |
| Cookie暗号鍵 | keyringサービス `image-downloader.cookie-key`、参照名はCookieファイルの絶対パスのSHA-256 | Cookieファイルから分離。鍵自体の保護はkeyringバックエンドに依存する。Base64は格納用の符号化 |
| Cookieエクスポート | 利用者が指定するファイル | AES-256-GCM。パスフレーズからscryptで導出した鍵と16バイトの乱数saltを使用。`n=2**14, r=8, p=1` |
| ブラウザーから取り込むCookie | 既存ブラウザーのCookieストア → アプリのCookie保存先 | ブラウザーのユーザー名・パスワード保存庫を読む機能ではない。明示Chrome方式では検証済みCookie DB／Local Stateの一時コピーを作り、処理後に削除する |
| SMTP通知の資格情報 | 別のSMTP設定・環境変数・keyringサービス | サイト認証とは別用途。`username` は設定内の平文、パスワードは環境変数かkeyringから読む |

今回 `.runtime/quality-venv/Scripts/python.exe` でメタデータだけを確認したところ、keyringは **25.7.0 / `keyring.backends.Windows.WinVaultKeyring`** だった。インストール済みバックエンドの実装は、暗号化保存を行うWindows資格情報マネージャーを使用すると明記し、`CredRead` / `CredWrite` を呼んでいる。この実行環境ではOSの保護された保存先を使う構成である。

Windowsバックエンドは同一サービス内の複数参照名を、サービス名そのもののターゲットと `<REFERENCE>@<service>` の複合ターゲットで管理する。資格情報マネージャー上で複数レコードに見える場合があるが、アプリが別々の任意ファイルに資格情報を書いているわけではない。

この環境の既定パスは次のとおり。`--config` / `storage.data_root` / プロファイル指定で変わるため、実際に使用中の設定・保存先を列挙した結果ではない。

```text
設定: C:\Users\pc01\AppData\Local\image-downloader\conf\app.yaml
データ: C:\Users\pc01\AppData\Local\image-downloader
既定プロファイルのCookie:
  C:\Users\pc01\AppData\Local\image-downloader\profiles\default\cookie\cookies.enc
```

根拠: `storage/cookies.py:32,77,191,225,273`、`configuration/paths.py:15,36`、`storage/browser_cookies.py:73`、`observability/notification_delivery.py:129`（いずれも `src/image_downloader` 配下）。

## 注意点と改善候補

### 1. 暗号化バックエンドを強制していない

`credentials/keyring.py` と `storage/cookies.py` はkeyringの標準APIを呼ぶだけで、バックエンドの種類や安全性を検査しない。今回のWindowsバックエンドが適切でも、別の実行環境やバックエンド設定まで同じ保証はできない。Cookie本体が暗号化されていても、その鍵が保護されないバックエンドなら保存全体の安全性は下がる。

改善候補は、対応する安全なバックエンドの検査と、秘密値を含めずに利用中バックエンドと利用可否を表示する診断機能。keyringアクセス障害と未登録が同じ取得不能になる点も、秘密値を出さずに区別できると運用しやすい。

### 2. 保存先は用途別に整理されているが、秘密値の管理は一元化されていない

本体にサイトパスワードを任意ファイルへ自動保存する処理は見つからなかった。一方で、環境変数とkeyringの二経路があり、同時に設定された場合は環境変数が優先される。keyringだけを更新しても、古い環境変数が残れば使用値は切り替わらない。環境変数を永続化する場所は利用者のシェル設定や外部ランナー次第で、アプリは追跡・暗号化・削除しない。

参照名を持つYAMLも、main、`profiles/<name>/app.yaml`、`sites/global.yaml`、`sites/<host>.yaml`、`profiles/<name>/sites/...` に置ける。これは設定のレイヤー構造であり、それだけで秘密値の重複保存を意味しない。外部保存先との対応や、現在どちらの取得経路が使われるかを示す資格情報専用の一覧はない。

通常運用ではkeyringへ集約し、環境変数は必要な実行に限定するのが管理しやすい。アプリ内の登録・削除・値を見せない参照状況表示を追加する余地がある。

### 3. サイト資格情報はプラグインIDと参照名で共有される

keyringの識別子と環境変数名にプロファイル名・ホスト名・設定ルートは含まれない。同じプラグインIDと参照名なら、別プロファイル、別設定ルート、同じプラグインが扱う別ホストでも同じ資格情報を取得する。Cookieはプロファイル別パス／鍵で分離されるので、両者の分離単位が異なる。

異なるアカウントを使う場合、現状はプロファイルごとに `ACCOUNT_A_PASSWORD` / `ACCOUNT_B_PASSWORD` のような異なる参照名を設定する必要がある。プロファイルを切り替えるだけでは分離されない。ダミー値を用いた確認でも、同じ参照名の2プロファイルが同じkeyring識別子を要求することを確認した。

本体にkeyring資格情報の削除処理はなく、プラグイン削除時も資格情報は消えない。Cookieの保存ルートを変えると絶対パス由来の鍵参照名が変わるため、`cookies.enc` のコピーだけでは新しい場所で復号できない。移行には暗号化export/importを使い、旧保存先と旧資格情報の整理も別途必要になる。

### 4. 設定や出力への誤った格納・転記は防ぎ切れない

`PluginSettings.config` は任意のJSON互換値を受け付けるため、認証情報を誤ってここに直接書くことをモデル検証だけでは拒否できない。YAML自体の暗号化機能はない。個別プラグインの `validate_config()` が拒否することはあるが、全プラグイン共通の保証ではない。

通常のログ・診断にはパスワード、トークン、Cookie、URL内の資格情報などを隠す処理があり、認証プラグインの統合テストでもダミー秘密値がログに残らないことを検証している。ただし秘匿処理はフィールド名や文字列パターンに依存し、取得済みの秘密値そのものを全出力から検出する仕組みではない。ダミー値の確認では、汎用config内の `username` は診断用秘匿処理を通過し、ラベルを伴わない秘密文字列もログマスクを通過した。

さらに `inspect --inspection-data http|all` は仕様上、生のリクエストヘッダー、Cookie、form/JSON、Base64化されたbody等を標準出力に含める。該当リクエストに認証値があれば露出する。既定の `url` でも署名クエリを含み得る。標準出力をファイルやCI成果物へ保存すると、暗号化ストア外に平文のコピーを作り得る。Base64は暗号化ではない。

根拠: `configuration/models.py:226`、`privacy/sensitive_values.py:9,43`、`privacy/log_safety.py:41`、`commands/inspect.py:66,81,166`、`docs/v3/how-to/dynamic-urls-and-auth.md`。

### 5. 保護の境界

保存時の暗号化は、取得した秘密値を扱うプラグイン自身から値を隠す機能ではない。プラグインは同一プロセスのPythonコードとして動き、署名検証はsandboxを提供しない。信頼したコードだけを導入する前提がある。

またCSRFログイン／OAuthの配布サンプルはHTTPとHTTPSの両方に一致し、認証エンドポイントも入力URLのschemeから作る。実サービス向けに流用するならHTTPSを要求する必要がある。coreには認証付きリダイレクトのHTTPS→HTTP降格や許可外originを拒否する仕組みがあるが、最初からHTTPで送る認証情報の暗号化を保証するものではない。

## 確認結果

関連する既存テストは **239 passed in 26.96s**。実行コマンド:

```powershell
.\.runtime\quality-venv\Scripts\python.exe -m pytest tests/v3/credentials/test_plugin_secrets.py tests/v3/storage_output/test_cookies.py tests/v3/storage_output/test_cookie_data_validation.py tests/v3/observability/test_sensitive_values.py tests/v3/observability/test_plugin_logging.py tests/v3/plugins/test_site_operation_transport_metadata.py tests/v3/transport/test_redirect_safety.py -q
```

確認対象は環境変数の優先順位と名前衝突の防止、keyring参照、実際の署名付き認証プラグインへの接続、ログへのダミー秘密値混入防止、Cookieの暗号化往復・破損検出・export/import・競合更新、processor向けメタデータ制限、リダイレクト保護である。keyringはテスト内でモック化されるため、OS資格情報ストアへの実保存やOS内部の暗号強度を実測した結果ではない。

追加のダミー値／モックによる確認では、以下を確認した。実際の資格情報ストアへの読み書きは行っていない。

| 確認 | 結果 |
| --- | --- |
| 同じプラグインと参照名を持つ別プロファイルが同じkeyring識別子を使う | 確認 |
| `get_password` だけを持つ仮のkeyring実装が安全性検査なしに利用される | 確認 |
| 汎用plugin configにダミーusername/passwordを格納できる | 確認 |
| そのpasswordは診断時に秘匿されるがusernameは残る | 確認 |
| ラベルを伴わないダミー秘密文字列はログマスクを通過する | 確認 |
| Cookieのパスと鍵参照名は別プロファイルで異なる | 確認 |

今回確認したのは現行実装とテスト用Python環境のバックエンドである。利用者が外部に保存した実際の値、既存環境変数の永続化元、OS資格情報ストアの残存レコード、保存済み出力の秘密値混入は列挙・検査していない。
