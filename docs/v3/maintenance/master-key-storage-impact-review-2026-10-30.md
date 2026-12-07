# マスターキー方式への変更に関する影響範囲調査

調査日: 2026-10-30

対象方針は「OS資格情報ストアにはマスターキーのみを格納し、サイト資格情報とCookieはアプリ管理の暗号化ファイルに格納する」。本書は実装計画を作る前の影響調査であり、実装順序、工数、確定した保存形式を定めるものではない。現行実装は変更していない。

## 判断

方針は実装可能で、長いトークンをOSストアへ直接格納できない制限と、サイト資格情報／Cookie保存先の増加に比例してOSストア項目が増える問題の対策になる。既存のAES-GCM、アプリ管理ファイル、原子的書き込み、プロセス間ロックを利用できる。

変更の中心は資格情報基盤と依存関係の組み立てである。プラグインの `context.secrets.get(name)` は維持でき、取得する値と認証リクエストの契約を維持する限り、サイトプラグインのAPI更新や一括再署名は必要にならない。

Cookieは既にアプリ管理の暗号化ファイルに保存されているため、主な変更は鍵の参照・保護方法と保存形式・移行である。資格情報とCookieを一つのファイルへ統合することまでは、この方針から要求されない。現在のプロファイル別Cookieファイルと差分マージを保つ構成が可能。

一方、共有鍵の初期化、鍵欠損時の動作、暗号文の所属検証、旧データ移行、バックアップ復元、登録・削除操作を同時に扱う必要がある。単に既存のCookie鍵を共通鍵へ差し替える実装では不十分。

## 現行実装の接続関係

| 入口 | 現在の経路 | 変更時の影響 |
| --- | --- | --- |
| download／通常workflow／ライブラリ操作 | composer → CookieStore.load → gateway、site_operation → RuntimeSecrets | マスターキーと暗号化保管先を組み立て、選択した操作へ注入する必要がある |
| inspect／workflowの計画表示 | Cookieのコピーと一時gateway、同じsite operationから秘密値を取得 | 認証用の読み取りは必要だが、自動移行・保存・鍵更新を混入させない |
| cookie browser-import／import／export | CLIが独自にCookieStoreを生成 | downloadと同じ鍵管理・保管先解決を使用する必要がある |
| SMTP通知 | EmailNotificationSender → 環境変数またはload_secret → keyring | アプリ全体で「OSストアにはマスターキーのみ」を徹底するなら変更必須 |
| doctor／config explain／help／offline state・verify | registryや設定・状態ファイルを参照。通常の認証サービスを構築しない | 認証ストアの生成・移行を設定解決等へ置くと、これらまで影響するため避ける必要がある |
| feature lab／ブラウザー手動試験 | スクリプトからkeyringへ直接登録・削除 | 新しい登録・後片付け方法へ変更。共通の本番マスターキーを消さない試験分離が必要 |

主要根拠:

- `src/image_downloader/application/composer.py:94,115` — インフラ組み立てとCookie読み取り。
- `src/image_downloader/application/service.py:38,53,166` — 依存関係、site operationの生成、終了時のCookie差分永続化。
- `src/image_downloader/application/site_operation.py:93,174` — 現在はプラグインIDと参照名だけからRuntimeSecretsを生成。
- `src/image_downloader/application/inspection.py:24`、`application/workflow_plan.py:19` — 一時Cookieセッション。
- `src/image_downloader/commands/cookie.py:22` — CLI固有のCookieStore生成。
- `src/image_downloader/observability/notification_delivery.py:121,143` — SMTPの取得経路とsender生成。

上記と以下のソースパスは、特記のないものはリポジトリルートを基準とする。

## 直接変更が必要、または設計次第で影響する範囲

| 範囲 | 現行ファイル・契約 | 影響内容 |
| --- | --- | --- |
| OSキー管理 | `credentials/keyring.py`、`storage/cookies.py:_key` | 個別の秘密値／Cookie鍵を直接取得する経路を整理し、マスターキーの生成・取得・識別・更新・障害処理を共通化する |
| サイト秘密値 | `credentials/plugin_secrets.py:RuntimeSecrets` | 環境変数→keyringの取得を新しいファイル参照へ接続。保管庫、プロファイル、アカウントの境界を受け取る方法が必要 |
| Cookie暗号化 | `storage/cookies.py` | 旧パスハッシュ鍵から新しい鍵管理へ移行。鍵ID、形式、所属確認、既存CookieJar・差分マージを扱う |
| 新しい資格情報ファイル | 現在、対応する汎用ストアなし | 名前空間、暗号化、検証、読み取り、登録・更新・削除、サイズ制限、ロック、破損時処理が新たな責任になる |
| パスと設定 | `configuration/paths.py`、`configuration/models.py`、`app.yaml`、`config-template.yaml` | data-root内の置き場所と共有単位。設定追加の有無は保存先の選び方次第。YAMLは参照情報だけを持たせる |
| サービス依存関係 | `application/composer.py`、`dependencies.py`、`service.py`、`site_operation.py` | 一つの操作で整合した保管庫参照を使用。既存の構築失敗時cleanup・キャンセル処理にも影響 |
| SMTP | `observability/notification_delivery.py`、Email設定 | 現在のservice/username指定の移行、保管庫参照の注入、通知時の遅延取得。未使用の通知でストアを初期化しない |
| 登録・管理CLI | `commands/parser.py`、`options.py`、`prepared.py`、`validation.py`、`argument_rules.py`、`dispatch.py`、`outcome.py`等 | 現在は通常の資格情報CRUDコマンドがない。外部keyring登録を置き換える本体の管理入口が必要。具体的なコマンド名は未確定 |
| 診断・例外 | `exceptions.py`、`diagnostics.py`、`commands/reporting.py`、`commands/doctor.py`、privacy／observability各所 | 未登録、鍵欠損、アクセス不能、破損、未知形式、移行未完了等を値を出さずに区別する。新しい例外ならエラーカタログとJSON契約も影響 |
| 公開API | `ports.py:SecretProvider`、`runtime.py:RuntimeSecrets`、CookieStoreの構築 | プラグインのgetは維持可能。公開facadeから直接使うRuntimeSecretsのコンストラクター互換性は別途検討が必要 |
| サンプルと手動試験 | `examples/plugin-v3-feature-lab/lab.py`、同README、`manual-tests/browser-cookies/local_check.py`、同README | サイト値の直接keyring登録、旧Cookie鍵の直接削除、使い終わった試験領域の片付けを修正 |
| ドキュメント | reference/configuration、runtime-behavior、cli、library-api、api-signatures、api-contract-inventory、how-to/operate-securely、faq、maintenance/migration等 | 保存先、入力方法、共有単位、移行・復元、鍵の扱い、環境変数、契約一覧を更新 |
| 回帰テスト | credentials、storage_output、application、cli、observability、distribution | OSストアを触らないfixture、形式、パス、取得元、公開API、CLI JSON、既存データ互換性の期待値に影響 |

## 方針を具体化する前に確定が必要な境界

### マスターキーの共有単位

「マスターキーのみをOSに置く」は、アプリ全体で永久に1本、data-rootごとに1本、保管庫ごとに1本のいずれとも解釈できる。ここはまだ確定していない。

現在のアプリは複数のdata-root、設定ルート、プロファイル、複数プロセスを扱える。固定のOSサービス名1個を全data-rootで使う場合、ある領域の初期化・鍵更新・削除が別の領域に影響する。保管庫ごとの鍵にする場合は、保管庫数に応じてOS項目が増えるが、プラグイン数やCookie数には比例させずに済む。

移動可能な保管庫IDと鍵IDを持つ構成が候補になる。IDを絶対パスから作ると現在と同じ移動問題が残り、保管庫をコピーした場合の「同じ保管庫のバックアップ」か「独立した新保管庫」かも区別が必要。コピー後の同期や鍵更新を無条件に安全とは扱えない。

### 資格情報の共有単位

現在はプラグインID＋参照名で共有し、プロファイルとdata-rootを見ない。Cookieはプロファイル別。ファイル化で資格情報もプロファイル別へ変更すると、現在共有できていたアカウントが見つからなくなる可能性がある。

逆に、同じID／参照名を別アカウントのつもりで使っていた問題は、ファイル化だけでは解消しない。プラグイン、サイト、アカウント、プロファイル、共有参照のどれで識別するかを定め、旧共有モデルの移行時の意味を保つ必要がある。

また保管庫をdata-root配下に置くと、現在はCookie保存先だけを切り替えていた `--data-root` が、サイト資格情報の取得先も切り替える可能性がある。これは利用者に見える動作変更。

### 環境変数とSMTP

現在の環境変数優先を残すことは、永続データをkeyringへ直接置かない方針とは両立する。ただし「全資格情報は必ずアプリ管理ファイルを経由する」という方針なら環境変数経路も変更対象になる。設定値を無断でファイルへ取り込むことは避け、取得元と優先順位を明示する必要がある。

SMTPも本体の資格情報なので、全体方針の対象に含めるなら `IMAGE_DOWNLOADER_SMTP_PASSWORD` と `notification.email.credential_service` の互換性・移行を決める。site pluginだけを変えると、SMTPがOSストアの直接資格情報として残る。

## 問題となる可能性と必要な保証

### 1. 鍵喪失・アクセス障害が広範囲に影響する

同じマスターキーが保護する領域全体について、鍵を失うと資格情報とCookieが復号できなくなる。漏えい時の影響もその領域全体に及ぶ。保管庫ファイルだけのバックアップでは、OS／アカウント変更後に復元できる保証はない。

「初回でまだ鍵がない」と「既存暗号文があるのに鍵を読めない」を区別し、後者で新しい鍵を作って上書きしないことが必要。誤った新規生成は、単なる一時アクセス障害を恒久的なデータ喪失へ変え得る。

OSバックエンドの安全性検査が現在ない問題は、マスターキー方式でも残る。同じユーザーで動く信頼済みPythonプラグインから秘密を隔離するsandboxにもならない。

### 2. 初回生成・鍵更新・複数ファイル更新は単純な保存では済まない

既存CookieロックはCookieファイルごとのもの。異なるプロファイルが同時に初回保存すると、それぞれのロックを取得したまま同じマスターキーの新規生成を試み得る。keyringにはアプリが使用している範囲でcompare-and-swap処理がないため、保管庫共有単位に対応した初期化の排他が必要。

OSキー作成とファイル書き込みを一つの原子的操作にはできない。中断後の再実行で、鍵だけ存在する／メタデータだけ存在する／複数ファイルの形式が混在する状態から回復できる必要がある。

鍵更新もCookieと資格情報の全ファイルに影響し得る。起動済みプロセスが旧鍵を保持する場合と、バックアップが旧鍵を必要とする場合がある。旧鍵・新鍵を一時保持する必要性と、「OS項目は常時1件固定」という要件は別の設計問題。

使用中のWinVaultKeyringは更新時に旧値を複合ターゲットへコピーするため、マスターキー更新でも旧鍵が別OSレコードに残る可能性がある。以前の調査で確認した挙動を、鍵更新・削除仕様にも織り込む必要がある。

### 3. 共通鍵だけではデータの所属を検証できない

現在のCookie `_encrypt` / `_decrypt` はAES-GCMの追加認証データに `None` を渡している。現行は保存パスごとに異なる鍵を使うが、そのまま共通鍵へ差し替えると、別プロファイルの正しい暗号文をコピーした場合に暗号の検証が成功し得る。

資格情報／Cookieという用途、保管庫ID、プロファイルやレコードの安定したID、形式・鍵ID等を、暗号的に区別・検証する設計が必要。ファイル内の自己申告の所属だけでなく、呼出元が期待する所属との照合が必要になる。用途別鍵の導出、またはマスターキーで個別データ鍵を保護する方法と、追加認証データによる所属検証が候補になる。プロファイル別鍵も同じマスターから導くなら、マスター漏えいからの独立した保護にはならない。

同じ鍵でnonceを再利用してはいけないため、複数ファイル・プロセス・バックアップ復元を含む利用範囲を考慮する。既存のAESGCMとHKDFは既存依存で利用可能だが、本調査では具体的な暗号形式を確定していない。

根拠: [cryptography: AESGCM](https://cryptography.io/en/latest/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM)、[cryptography: HKDF](https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/#cryptography.hazmat.primitives.kdf.hkdf.HKDF)。

暗号文の改変検出と古い正当なバックアップへの巻き戻し検出は別である。ファイル全体の古いコピーを戻すと、削除済み／更新前の資格情報が復活する可能性があり、暗号化だけでは防げない。

### 4. Cookie importの現在の復旧処理をそのまま流用できない

`CookieStore.import_file()` はローカルCookieのロードで `AuthenticationError` が起きると空のjarから復旧し、import結果を保存する。この動作は現在の破損Cookie復旧テストに明示されている。

共通保管庫では、ファイル破損、マスターキー未取得、保管庫の不一致、未知形式を同じ例外として処理すると、復旧操作が意図せず既存データを置き換えたり、新しい鍵の作成を促したりする。ファイル単位で復旧してよい範囲と、鍵基盤の障害で停止すべき範囲を分ける必要がある。

### 5. 保存形式とexport形式が結び付いている

現在の `storage/cookies.py` は `_FORMAT = 1` と `_encrypt` / `_decrypt` をローカルCookieとパスフレーズ付きexport/importで共有している。ローカル用にformatを上げるだけの変更では、旧exportも読めなくなる可能性がある。

新しいローカル形式、既存Cookie形式、持ち運び用export形式を別契約として扱う必要がある。持ち運び用exportをマスターキー依存に変えると、別PCへの移行用途を失う。資格情報本体にもバックアップ・復元を用意する場合は、Cookieとは別に参照名、アカウント所属、共有関係を復元する責任が増える。

### 6. 旧データ移行と旧項目削除の対象を完全には自動発見できない

移行元には、現在のkeyringのプラグインサービス／参照名、SMTPの任意サービス、パスハッシュ由来のCookie鍵、旧Cookie暗号文がある。通常のkeyringインターフェースにアプリ用レコードを完全列挙する共通APIはなく、他の設定ルート、外部ディスク、未選択プロファイル、削除済み設定を現在の設定だけから把握できない。

移行済みファイルの復号・内容確認が終わるまで旧項目を消すべきではない。複数プロファイル／旧版プロセスが同じ旧資格情報を参照することもある。新ファイルの破損時に旧keyringへ無条件fallbackすると、古いパスワードを再利用する問題が残る。

移行は再実行可能で、中断時に進捗が分かり、旧版が同時に書き戻すケースを扱う必要がある。新形式で書いた後に旧版へ戻しても、そのまま読めるとは限らない。旧データを残す互換期間中は「OSストアはマスターキーのみ」という最終状態にはまだ到達しない。

### 7. 一つの巨大ファイルへの集約は必須ではなく、競合と破損範囲を広げ得る

Cookieは頻繁に変化し、現在はプロファイルごとにロックを持ち、baselineとの差分だけを最新jarへマージする。資格情報と全Cookieを一つのファイルへ入れると、独立プロファイルでも共通書き込みロックが必要になり、古いスナップショットの丸ごと上書きで別変更を失う危険が増える。

共通マスターキーを使いながら、資格情報ファイルとプロファイル別Cookieファイルを分けることは方針と両立する。ファイル分割時も鍵更新や削除のロック順序を統一し、ネットワーク通信中は保存ロックを保持しないことが必要。

`storage/filesystem.py` の原子的書き込み、`interprocess_lock.py` のパス検証付きロック、`transactions.py` の開始済み処理の完了待機を再利用できる。ただしWindowsのファイルI/O停止や外部アプリ／NASの変更まで保証するものではない。

### 8. 平文ファイル・ログ・メモリーへの露出は別途管理が必要

暗号化前のJSONや秘密値を一時ファイルへ書かず、暗号文だけを原子的に保存する必要がある。索引やヘッダーにサイトの実ユーザー名等を平文で載せるかどうかも保護範囲に関係する。保管ファイルと親ディレクトリのアクセス権、サイズ上限、symlink／reparse point対策も対象。現在のFileSystemは暗号化ストア専用のWindows ACL設定機能を持たない。

プロバイダーの各getで保管庫全体を復号する方式は、同期APIが呼ばれる頻度によってI/O・待ち時間が増え得る。全値を長時間キャッシュする方式では、必要以上の秘密値をメモリーに保持し、別プロセスの更新を見逃す。選択した資格情報だけを提供するAPIと、キャッシュの有効範囲を定める必要がある。

`inspect --inspection-data http|all` のraw出力、プラグインによる不適切なログ出力、同一ユーザーのプロセスからのアクセスは、保管方式変更だけでは防がない。秘密値を診断、一覧、例外、監査ログへ出さない規約を維持する。

### 9. 読み取り操作や無関係な処理を新ストアに依存させない

現在、Cookieファイルがなければloadは空jarを返してkeyringに触れず、未構成secretも外部参照前にエラーになる。新基盤の導入で、公開ページの取得に不要な資格情報の破損が全操作を妨げたり、helpやdoctorが鍵を生成したりしないようにする必要がある。

inspectとworkflow計画表示は認証を実行し得るが、Cookie変更を保持しない契約がある。get中に自動移行や資格情報の書き戻しを行うと、この境界を変えてしまう。通常ダウンロードの読み取りと、明示した移行／管理操作を区別できることが必要。

### 10. 保管方式の変更だけでは資格情報管理・OAuth更新保存は完成しない

現在の通常CLIに資格情報登録・削除がなく、外部keyringツールが事実上の登録入口である。新方式ではアプリが暗号化形式を管理するので、安全な対話入力、更新、値を出さない一覧、削除、移行の入口をアプリ側に用意する必要がある。

一方、プラグインへ汎用的な書き込みAPIを渡す必要があるとは限らない。現在の `SecretProvider` はgetのみで、OAuthサンプルの更新値はメモリーに保持される。更新トークンの自動永続化まで対象にする場合は、今回の保管先変更に追加して、書き込み権限とタイミング、競合、inspect時の扱いを別途定める必要がある。

## 影響を限定できる範囲

- プラグインの `context.secrets.get()`、AuthFlow、HTTPリクエストの値の契約は維持可能。
- ブラウザーのCookieを読み取る処理とOS／ブラウザー側の暗号方式は、アプリ保存側の鍵変更によって変更する必要はない。
- 画像取得・変換・出力形式・追加ファイル、update／workflowの状態JSONの内容は、保存機構の変更だけなら直接変更不要。ただしサービスの構築失敗・終了時保存エラーは間接影響する。
- プラグイン署名、カタログ、信頼判定、プラグイン配布形式は、読み取りAPIを維持するなら直接変更不要。
- 全Cookieを一つのファイルへ統合したり、HTTP層へ鍵管理を持ち込んだりする必要はない。
- 既存のkeyringとcryptography依存を使える。新しい大規模な外部保管サービスは必須ではない。

## 回帰確認・追加検証の対象

| 区分 | 既存の確認対象 | 新方式で不足する保証 |
| --- | --- | --- |
| credentials | `tests/v3/credentials/test_plugin_secrets.py` | 新ストアのCRUD、スコープ、未登録と鍵障害の区別、長いトークン、環境変数の扱い |
| Cookie | `storage_output/test_cookies.py`、`test_cookie_data_validation.py` | 旧形式移行、用途／所属不一致、鍵欠損時の非上書き、export互換 |
| ブラウザー取込 | `test_scoped_browser_import.py`、`test_local_browser_runner.py` | 保存側の新キー接続、手動試験用のマスターキー分離とcleanup |
| サービス | `application/test_dependency_injection.py`、`test_composition_cleanup.py`、`test_fatal_settlement.py` | 保管庫の注入、途中失敗、鍵生成中のキャンセル、不要な初期化をしないこと |
| 読み取り操作 | `test_inspection.py`、`test_workflow_plan.py`、CLIの固定root／state／helpテスト | 読み取り中の自動移行・資格情報書き戻し禁止、vault不使用時の独立性 |
| 並行処理 | Cookieの既存複数プロセステスト、ロック／原子書き込みテスト | 異なるプロファイルの同時初回起動、資格情報更新同士、鍵更新と通常保存、複数root |
| 通知 | `observability/test_notifications_v3.py`、`test_smtp_refusal.py`、Mailpit連携 | SMTP移行、未使用senderの非初期化、キー障害中の通知失敗と再帰防止 |
| 契約 | `distribution/test_public_api_and_docs.py`、`test_module_boundaries.py`、CLI JSON／例外テスト | 公開コンストラクター、依存グラフ、設定項目、診断とドキュメント整合 |
| 移行・復元 | 現在は汎用credential vaultのテストなし | 再実行、部分完了、旧版同時実行、バックアップ、鍵更新中断、旧項目の誤削除防止 |

共通fixtureの `tests/v3/conftest.py` は実ブラウザー／実keyringを禁止し、人工Cookieパスも検査する。新しいストアの読み取りと鍵操作もこの隔離対象にする必要がある。旧APIだけをモックして新APIがホストへ到達する状態を作ってはいけない。

## 今回実施した検証

既存の関連9ファイルを実行し、**343 passed, 1 skipped in 29.38s**。スキップ対象はsymlink作成権限を必要とするブラウザー取込テスト。これは現行実装の基準結果であり、新方式を実装・検証した結果ではない。

```powershell
.\.runtime\quality-venv\Scripts\python.exe -m pytest tests/v3/credentials/test_plugin_secrets.py tests/v3/storage_output/test_cookies.py tests/v3/storage_output/test_cookie_data_validation.py tests/v3/application/test_dependency_injection.py tests/v3/application/test_composition_cleanup.py tests/v3/application/test_inspection.py tests/v3/application/test_workflow_plan.py tests/v3/distribution/test_public_api_and_docs.py tests/v3/storage_output/test_scoped_browser_import.py -q
```

追加で、現在のCookie暗号ヘルパーをダミーの共通鍵・データだけでメモリー内実行し、別文脈の暗号文も同じ鍵なら `_decrypt` が受け入れることを確認した。現行の鍵分離下での脆弱性を示す試験ではなく、鍵だけを共通化する変更では所属検証が不足することの確認である。

実際のユーザー名・パスワード、環境変数の秘密値、OS資格情報ストア、既存Cookieファイルは取得・変更していない。ソースと実装計画は変更せず、本調査文書のみを追加した。
