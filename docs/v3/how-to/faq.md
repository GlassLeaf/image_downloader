# FAQ: CLI、ライブラリ、plugin 開発

<a id="faq"></a>

### workflowが取得を判断したURL全体と理由・結果を確認するには？

profileの`logs/workflow`でUTC開始日時・RUN_IDごとの`_run1.plan.json`と`.jsonl`／`.log`を参照する。
予定はその周回で選択したURL全体と理由を、逐次ログは取得結果・再試行・中断を記録する。
初回はrun1（API周回番号0）、追加周回はrun2以降で別の予定を残す。
`unfinished`は前回未完了であり、未取得とは限らない。専用記録には比較履歴の有無も記録するが、
既存state履歴表示は初回かどうかを推測しない。

予定保存失敗はその周回の取得を止める。逐次ログの片方が失敗しても取得と他方の記録は続く。
`--workflow-progress-log disabled`は逐次ログだけを止め、予定は残す。dry-runはどちらも作らない。
専用記録は原文URLを含む。`state workflow prune-logs` で手動整理できる。`state workflow prune` の整理対象は実行履歴台帳。
書込みのOS I/O停止、強制終了時の欠落などは[専用ログ](../reference/logging.md#workflow-execution-files)を参照する。

### workflowの画像とログは同じディレクトリに出力されるか？

画像・付属ファイルは通常downloadと同じ`<profile>/downloads`（`--output-dir`で変更可能）に保存する。
workflow専用の画像ディレクトリは作らない。専用記録は`<profile>/logs/workflow`で、
`--output-dir`を変更しても移動しない。画像のHTTP要求URLは伏字処理された`logs/debug.log`、
画像locatorと保存先は各章の`log.log`で確認する。対象ページの原文URLを残す専用記録とは範囲が異なる。
詳細は[保存先とURLの一覧](../reference/logging.md#workflow-output-locations)を参照する。

### workflow中のpluginエラーやキャンセルを確認するには？

更新一覧取得中の`PluginError`は全体停止、個別URLの`PluginError`は当該URLを失敗として次へ進む。
通常の`plugin_error`は既定で600秒待って追加1周を試みる。派生エラーの再試行可否と終了コードは
[エラー境界](../reference/runtime-behavior.md#workflow-error-boundaries)を参照する。

有効で書込み可能な逐次ログには、処理中URLの`url_interrupted`と実行全体の`run_finished`を残す。
終了記録の`cancelled`、`timed_out`、`stop_error`と、URL別状態・試行回数で原因と着手状況を確認する。
キャンセルの終了コードはCtrl+Cで130、Linux・macOSの通常workflow/downloadに届いたSIGTERMで143、SIGHUPで129。`--json`でも途中までの結果と中断情報を返す。
開始前の失敗・ログ無効化・書込み失敗・強制終了では記録がない場合がある。
具体的な項目とJSON例は[中断時の記録](../reference/logging.md#workflow-interruption-records)を参照する。

この FAQ は API v3 の利用時によくある判断を、CLI 利用者、Python ライブラリ利用者、plugin 開発者の観点から要約するものである。設定値、API signature、例外、hook の順序・回数・並行性はここで再定義しない。各回答からリンクする [Reference](../reference/configuration.md) と [実行ライフサイクル](../explanation/execution-lifecycle.md) が正本である。

提示された質問には Q6 が含まれていないため、本書にも Q6 の項目はない。

## 共通 Q&A

### Q1. plugin ID を指定して実行できるか？

できる。CLI は `--plugin ID`、library は `plugin_id="ID"` を指定する。これは enabled な non-builtin site plugin を一つに限定するが、通常の `matches(url, config, app_settings)` が URL を受理しなければ失敗する。matcher を明示的に bypass する必要がある運用・テストだけは `--force-plugin ID` または `force_plugin=True` を使う。fallback の明示 override と組み合わせることはできない。[plugin selection](../reference/plugin-hooks.md#plugin-selection) と [CLI options](../reference/cli.md#cli-options) を参照する。

### Q2. plugin 固有のユーザー設定を渡すには？

永続値は共通・プロファイル・サイトの`plugin-settings/<plugin-id>.yaml`の`config`へ置く。例えば host 固有の site layer では次のように書ける。

```yaml
# sites/example.test/plugin-settings/com.example.gallery.yaml
config:
  page_size: 50
```

一回だけの上書きには、repeatable な `--plugin-config ID=JSON` または JSON の `--plugin-config-file` を使う。

```powershell
image-downloader download https://example.test/gallery `
  --plugin-config 'com.example.gallery={"page_size":50}'
```

author default、永続設定、operation override の順に deep merge され、CLI override は YAML に保存されない。秘密値は`config`へ置かず、`auth.yaml`の`bindings.<name>.credentials`に保管庫参照を指定する。[plugin settings and secrets](../reference/configuration.md#config-plugin-settings) と [CLI options](../reference/cli.md#cli-options) を参照する。

### Q3. plugin 側はユーザー設定をどう受け取るか？

設定全体は、選択後の `validate_config(config, app_settings)` で検証する。`inspect`、`create_image_request`、`recover_image_request`、`auth_flow` では `PluginExecutionContext.config`、site `transform_image` では `TransformContext.config` を読む。選択 hook `matches(url, config, app_settings)` は設定検証より前に、設定を引数で直接受け取る。これらは読み取り専用 snapshot であり、plugin が変更してはならない。[capability contexts](../reference/plugin-hooks.md#plugin-contexts) を参照する。

### Q4. `inspect()` が遅いと画像ダウンロードの開始も遅れるか？

はい。`inspect()` は全章・全画像を含む有限で完全な `DownloadManifest` を返してから、画像 job が開始される。大量 pagination では初回画像の開始が遅くなり得るが、現行 API に manifest をストリーミングしながら画像を保存する方式はない。plugin は必要なら `inspect()` 内で安全にページ取得を並列化してよいが、返却時には完全な manifest でなければならない。[dynamic discovery](../explanation/execution-lifecycle.md#dynamic-discovery-and-recovery) を参照する。

### Q5. URL を `create_image_request()` で作るなら、`inspect()` で URL を決めなくてよいか？

短命の署名 URL や画像ごとの header は、画像 fetch の直前に `create_image_request()` で決めてよい。`inspect()` は完全な画像集合と順序を決め、各 `ImageResource.url` には request を組み立てるために十分な non-empty string locator を入れる。canonical URL、`image:42` のような ID、`/placeholder/42` のような placeholder を使える。locator、`image_id`、manifest metadata に token、cookie、署名 URL、鍵などの秘密値を置いてはならない。core は locator を送信せず、`create_image_request()` が返す absolute HTTP(S) `RequestSpec.url` だけを送る。失効した署名 URL を HTTP `status >=400` 後に一度だけ再発行する場所は `recover_image_request()` である。[動的URLの実装手順](dynamic-urls-and-auth.md) を参照する。

### Q7. `Chapter.images` の並び順どおりに URL へアクセスするには？

全 plugin に影響させず、選択された plugin だけを manifest 順に直列化するには `download_policy.preserve_image_start_order: true` を設定する。

```yaml
# plugin-settings/com.example.gallery.yaml
download_policy:
  preserve_image_start_order: true
```

これは chapter/image job をともに `1` とし、実際の image request hook の開始順を保持する。global に適用する場合は従来どおり `download.chapter_concurrency: 1` と `download.image_concurrency_per_chapter: 1` を使う。[concurrency](../explanation/execution-lifecycle.md#lifecycle-concurrency) を参照する。

### Q8. 画像 URL への並列アクセスを禁止するには？

選択 plugin の image job を直列にするには Q7 の `preserve_image_start_order` を使う。画像 URL 解決、認証、鍵取得、`inspect()` を含むその operation の全 HTTP transport も一件ずつにしたい場合は、同じ `download_policy` に `request_concurrency: 1` を置く。これは global `network.request_concurrency` を緩めず、selected operation だけをさらに制限する。

ただし `request_concurrency: 1` は HTTP transport の上限だけであり、`create_image_request()` の実行中には取得されない。複数 image job が並列なら、複数の署名 URL が発行された後に最終画像 request が待機し、短い TTL の URL が失効し得る。署名 URL の発行から画像取得までを画像ごとに直列化する保証が必要なら、`preserve_image_start_order: true`（または chapter/image concurrency をともに `1`）を使う。現行 API に、発行と最終取得を原子的に予約する機構はない。[設定スキーマ](../reference/configuration.md#config-schema) を参照する。

### Q9. 画像 URL の決定に鍵取得など別 URL へのアクセスが必要な場合は？

`create_image_request()` から `await context.requests.execute(RequestSpec(...))` を呼び、鍵、署名 URL、画像用 token を取得して最終 `RequestSpec` を返す。plugin は raw HTTP client を作らない。manifest locator は ID や placeholder に留め、取得した鍵・token・署名 URL を locator、`image_id`、image/manifest metadata へ保存してはならない。operation 内で共有する鍵を cache する場合、同 hook が並列に呼ばれるため lock または共有 `Future` で一回だけ取得する。`download_policy.request_concurrency: 1` は実 transport を直列にするが、hook 内の鍵取得を自己デッドロックさせない。一方、同設定だけでは署名 URL 発行と最終画像取得を不可分にはしない。URL の TTL が短い場合は `preserve_image_start_order: true` を併用し、画像 job 自体を直列化する。認証更新は `AuthFlow.refresh()`、失効済み署名 URL の HTTP failure 後の再発行は `recover_image_request()` を使う。[runtime transport](../reference/runtime-behavior.md#runtime-transport) を参照する。

### Q10. `auth_flow()` は何をするべきで、何をするべきでないか？

`auth_flow()` はoperationごとの同期factory。初回準備を `initialize()`、通信なしの資格情報付与を同期 `apply()`、三値分類を `classify_response()`、追加確認を `verify()`、更新を `refresh()` が担当する。追加ホストと確認頻度は共通設定で宣言する。[認証移行手順](authentication-migration.md)を参照する。

`auth_flow()` 自体で画像取得、manifest 生成、変換、raw HTTP、credential の永続書込みをしてはならない。ネットワークを伴う準備・確認・更新は `initialize()` / `verify()` / `refresh()` の引数の `auth_context.requests` を通して行う。通常の `PluginExecutionContext.requests` / `.auth` に再入すると `AuthReentryError` になる。[authentication hook](../reference/plugin-hooks.md#plugin-authentication) を参照する。

<a id="faq-authentication-settings"></a>

### `authentication` と `endpoints` は省略できるか？

どちらも省略できる。作者YAMLは `config: {}` だけでよい。フローがあればoperation開始URLのoriginを認証対象として補い、初回に `initialize()`、各認証対象要求に `apply()` を実行する。省略するのは方針による追加確認であり、認証自体や必要な更新ではない。フローがなければ `AUTO` は通常のHTTP処理になる。`context.endpoints["operation"]` は自動的に用意するが、`"api"` 等の名前は宣言が必要。[省略時の動作](../reference/configuration.md#config-authentication-defaults)を参照する。

フローがあるサイトの未宣言の追加originへ `AUTO` / `REQUIRED` で送信すると `AuthScopeError` になる。公開の通常要求なら `auth: none` の宣言か `AuthMode.NONE` を使える。認証フック専用の通信は常に宣言済みoriginだけに制限される。

### `verification.before_request` と `verify_before_request` は何が違うか？

同じ `AuthFlow.verify()` を呼び出すための方針で、適用範囲が異なる。`authentication.verify_before_request` は共通の既定値、`endpoints.api.verification.before_request` はapiのoriginだけの上書きである。省略すれば継承し、明示的な `false` は毎要求確認を止める。ただし継承した間隔確認は残るため、両方止めるには `before_request: false` と `interval_seconds: null` を指定する。開始時・明示的な確認・応答UNKNOWNによる確認は別途有効。[値と優先順位](../reference/configuration.md#config-endpoints)を参照する。

`verify_on_start` の開始はアプリ起動時ではなく、operationの初回認証準備時である。間隔確認は次の認証対象要求前に必要性を判定し、待機中に定期通信しない。確認時刻は接続先ごとではなくoperation内で共有する。設定から確認方法を生成することはなく、追加確認を有効にするプラグインは `verify()` を実装する。既定実装のUNKNOWNでは `AuthStateUnknownError` になる。

### 認証方針は通常のページ・API・画像通信にも適用されるか？

認証対象として解決される通常要求には適用する。`auth: session` のoriginへの `AUTO` 要求では、ページ・API・画像のどれでも認証準備・確認・apply・応答分類を行う。`auth: none` と `AuthMode.NONE` は認証フローを通さないが、Cookie jarや明示した資格情報を無効化・除去する設定ではない。

認証フック内の `AuthContext.requests` は再入防止のため自動認証・確認・更新を通さず、通常要求とCookie jar・transportを共有する。`endpoints` はこのoperationの認証範囲の宣言で、アプリ全体の通信先制限ではない。現行の毎要求確認は認証準備時の単位であり、低層transport再試行・redirect各hopでは呼び直さない。[適用範囲](../reference/configuration.md#config-authentication-scope)を参照する。

### `create_image_request()` でも `context.endpoints["api"].request(...)` を使えるか？

使える。`.request("/items")` は宣言済みoriginの `RequestSpec` を構築するだけで通信せず、その要求をフックから返すとコアが認証方針を解決して画像を取得する。未宣言の名前はKeyError。絶対URLで構築した場合も同じoriginの方針が適用され、既存URLを別ホストへ自動的に書き換えることはない。

返す要求の応答は画像本体である必要がある。`/items` がJSONの一覧・署名APIなら、フック内等で `await context.requests.execute(...)` に渡して解析し、画像本体の要求を返す。[要求構築の実装例](dynamic-urls-and-auth.md#endpoint-image-requests)を参照する。

### CSRFサンプルはPOST応答を保持せず、どうやってセッションを更新するのか？

`refresh()` の変数 `session` は `RequestResponse` であり、セッション管理オブジェクトではない。`session.status` でHTTPエラーを検出している。HTTPXは応答の `Set-Cookie` を共有Cookie jarへ自動反映し、後続要求へ適用可能なCookieを送るため、応答本文や応答オブジェクトをフローに保存する必要はない。既存Cookieに対応するサーバー側セッションだけが更新される方式もある。

`AuthLease()` はコアへ準備・更新成功と期限情報を伝え、Cookie保存は行わない。サンプルのHTTPステータス確認だけでは、200で返るログイン失敗等を検出できないので、実サイトでは本文・確認API等も使って成功を判定する。Bearer tokenを本文で返す方式なら解析・保持と `apply()` が必要。[Cookie更新の手順と状態の管理先](authentication-migration.md#cookie-session-refresh)を参照する。

### Q11. `transform_image()` は並列安全か？　他画像の結果に依存してよいか？

並列安全でなければならない。選択済み site plugin の同じ instance に対し、複数画像の request hook と site transform が並列に呼ばれ得る。他画像の完了順、変換結果、共有可変 state に依存してはならない。サイト・processor の同期変換は同一インスタンスへ別スレッドから並行して呼ばれるため、両方ともスレッド安全でなければならない。[実行ライフサイクル](../explanation/execution-lifecycle.md#lifecycle-concurrency) を参照する。

<a id="faq-transform-async-dependencies"></a>

#### 変換内部で非同期関数をawaitしたい場合は？

現行の `transform_image()` とprocessorの `transform()` は同期関数なので、内部に直接
`await func()` は書けない。`async def` は読み込み時、awaitableの返却は実行時に `PluginError` となる。
コア側で変換の完了をawaitできても、フック内部の非同期処理が自動実行されるわけではない。
別途の非同期変換APIの追加は判断保留であり、現在は `transform_image_async` 等も呼ばれない。

通信・認証は既存のinspect/request/authフックで済ませ、Q12の方法で必要な値を渡す。
非同期専用ライブラリを変換内で使うための `asyncio.run()` は、プラグイン側が管理するアダプターになる。
処理とリソースをその呼び出し内で完結させ、本体や以前の変換のループに属するTask/Future/client等を
共有しない。同期の `wait()` に包んでも、この制約は変わらない。

非同期待機中も変換ワーカーの枠を保持する。呼び出し側をキャンセルしてもワーカー内の処理は
自動キャンセルされず、コアは完了を回収してからcleanupするため、終了時刻の保証はない。
ループ管理・共有状態・再投入を含む注意点は[移行ガイド](../maintenance/synchronous-image-transforms.md#async-dependencies)、
契約の正本は[同期変換の制限](../reference/plugin-hooks.md#synchronous-image-transforms)を参照する。

### Q12. 変換時に、鍵ファイルなど画像取得時の別情報が必要なら？

`TransformContext` には network と secret capability がないが、`inspect()` 時点で確定した非秘密な画像補助情報は `ImageResource.metadata` に置き、`TransformContext.image_metadata` から読める。画像 request 時に取得した鍵・token・nonce など、transform だけに渡す値は `create_image_request()`／recovery が `ImageFetchRequest(request, plugin_data)` を返して渡す。成功後、site transform は `TransformContext.transport_metadata.plugin_data` と実際の response URL/header を読める。processor は利用者が processor/site の組を明示許可した場合だけ raw 値を読め、未許可なら redacted snapshot になる。`ImageArtifact.source_url` は manifest locator を保持し、結果 DTO には最終 response URL は出ない。鍵を header/cookie として使うだけなら、transform ではなく request hook または `AuthFlow` で完結させる。

複数画像の変換結果を集約する処理は現行 hook 契約の外であり、application 側に集約 hook を追加する設計が必要である。[capability contexts](../reference/plugin-hooks.md#plugin-contexts) を参照する。

### Q13. `ImageResource.metadata` と `ImageFetchRequest.plugin_data` はどう使い分けるか？

両者は immutable な `Mapping[str, str]` だが、決定時点と公開範囲が異なる。`ImageResource.metadata` は `inspect()` が manifest を作る時点で確定する**非秘密・安定した画像属性**であり、`DownloadResult.manifest` の画像にも含まれる。`ImageFetchRequest.plugin_data` は `create_image_request()` または `recover_image_request()` が画像 fetch 直前に得た**transform 専用の request-time data**であり、artifact、result、event、log、CLI JSON には自動コピーされない。

| 観点 | `ImageResource.metadata` | `ImageFetchRequest.plugin_data` |
| --- | --- | --- |
| 設定する hook | `inspect()` | `create_image_request()` / `recover_image_request()` |
| 適した値 | `variant`、page 番号、stable ID に付随する非秘密属性 | 復号用の一時値、nonce、request 時に取得した派生値 |
| secret | 入れてはならない | raw access は transform に限定されるが、必要最小限にし永続化・出力しない |
| recovery | manifest の値として不変 | bare `RequestSpec` を返すと前の data を継承し、`ImageFetchRequest` を返すと置換 |

したがって、「画像が何であるか」を表す情報は `metadata`、「今回の画像取得で得られ transform にだけ必要な情報」は `plugin_data` に置く。locator、`image_id`、manifest metadata に鍵・cookie・token・署名 URL を置く代替手段として `plugin_data` を使う。[value objects](../reference/library-api.md#value-objects-results-and-protocols) を参照する。

### Q14. `TransformContext.image_metadata` と `TransformContext.transport_metadata` の役割は？

`image_metadata` は `ImageResource.metadata` の読み取り専用 view であり、`inspect()` 時点の非秘密情報を site transform と configured processor に伝える。`transport_metadata` は成功した画像 fetch の実行時 snapshot であり、AuthFlow 適用後 initial request、redirect 後 final request、response URL/header、実際に送信された Cookie、`plugin_data` を持つ。cookie jar 全体は渡さず、同名 response header の複数値は tuple のまま保持する。

| 観点 | `image_metadata` | `transport_metadata` |
| --- | --- | --- |
| 情報源 | `inspect()` の `ImageResource.metadata` | 実画像 fetch と `ImageFetchRequest.plugin_data` |
| 値の性質 | 非秘密・安定 | request/response に依存する一時 snapshot |
| site transform | raw 値 | raw 値 |
| processor transform | raw 値（非秘密契約） | 明示許可時だけ raw、未許可時は `is_redacted=True` の同型 snapshot |
| public result への自動伝播 | manifest の画像 metadata として残る | 残らない |

processor へ raw transport data を渡す組は、`image_processors.transport_metadata_access` で永続設定する。processor が transport 情報を必要としないなら、この allow-list を追加せず site transform 内で処理を完結させる。[transport metadata access](../reference/configuration.md#config-plugin-settings) と [capability contexts](../reference/plugin-hooks.md#plugin-contexts) を参照する。

<a id="faq-image-save-format"></a>

### Q15. `transform_image()` がPNGを返したのに、JPEGで保存されるのはなぜか？

保存形式はCLIの`--image-format`が最優先で、未指定なら設定の`output.image_format`を使う。設定も`null`（既定）なら最終Artifactの実データ形式を維持する。設定の`ORIGINAL`は最終バイト列を維持し、CLIで形式を上書きしない限り品質指定と併用できない。サイト・プロセッサーの`image_save_options`は最低条件を返し、CLI品質がその条件より優先する。詳細は[保存条件](../reference/configuration.md#image-save-format)を参照。

### Q16. 保存形式を指定すれば、MIME不一致や画像として読めないデータも保存できるか？

既定ではできない。サイトの `transform_image()` が返したデータを、形式変換より先に検証する。
`content_type_mismatch: accept`（既定）は有効な画像の宣言MIMEと実体の不一致を許容するが、
`error`なら `ImageMimeMismatchError` になる。入力PNG・宣言`image/png`をJPEGへ変換する場合は、
入力MIMEの不一致ではない。既定の `input_validation: both` はHTML・JSON等の非画像MIMEも拒否する。

保存形式・MIMEが未指定で、bytesを画像としてデコードできなければ `ImageDecodeError` で保存しない。
形式不明時にJPEGへ自動変換する処理はない。明示的に `input_validation: content_type` と
`content_type_mismatch: accept` を使い、有効な保存形式が `ORIGINAL` なら、非空本文と空MIMEでも
そのbytesを保存し、他の拡張子の手掛かりもなければ `.bin` になる。
[入力検証](../reference/configuration.md#image-input-validation)と
[保存形式](../reference/configuration.md#image-save-format)を参照する。

### Q17. `ORIGINAL`ならダウンロード前の形式に戻るか？ 拡張子は実データから決まるか？

どちらも違う。`ORIGINAL` は、プラグインやプロセッサーが返した最終データをコアで
再エンコードしない指定であり、検証のためのデコードは行い得る。保存拡張子は有効な
`artifact.extension` → `artifact.content_type` に対応する拡張子 → `artifact.source_url`の拡張子 →
`.bin` の順で決まり、実データの検出結果では自動補正しない。

例えば実体PNG・宣言`image/jpeg`・`artifact.extension`未指定のままでは、既定の設定で
PNG bytesが`.jpeg`名で保存され得る。変換したプラグインでMIME・拡張子も実体に合わせる。
[ORIGINALの意味と拡張子決定](../reference/configuration.md#image-save-format)を参照する。

## CLI 利用者向け Q&A

### 1. 実際にどの plugin が選ばれるか確認するには？

`image-downloader doctor --host https://example.test/gallery --json` を使う。`selection` と `loaded_plugins` を確認し、URL に対する候補、設定、verification 状態を読む。これは registry-only の read-only 操作である。[doctor command](../reference/cli.md#cli-io) を参照する。

### 2. 一回だけ plugin 設定を変えるには？

`--plugin-config ID=JSON` を使う。複数指定と `--plugin-config-file` は deep merge される。一回限りの値は YAML を変更しないため、試験や automation に適する。対象 ID は選ばれた site plugin、または有効な processor でなければならない。[CLI options](../reference/cli.md#cli-options) を参照する。

### 3. profile や host ごとに設定を分けるには？

`config profile init NAME` で profile layer を作り、`sites/<host>.yaml` で host overlay を置く。適用順と最終値は `config explain --profile NAME --host HOST --json` で確認する。`storage`、`plugins`、`security` など site layer に置けない key もあるため、層の制限は [設定レイヤー](../reference/configuration.md#config-layers) を確認する。

### 4. サイトへ負荷をかけず順番に取得するには？

site overlay または main config の `plugin_settings.<id>.download_policy.preserve_image_start_order: true` を使う。鍵取得を含むその operation の HTTP transport も一件ずつにするなら `request_concurrency: 1` を追加する。全 plugin に適用したいときだけ global `download`／`network` concurrency を下げる。[設定スキーマ](../reference/configuration.md#config-schema) を参照する。

### 5. automation は成功・部分失敗をどう判定するか？

`--json` の stdout にある一つの JSON object と exit status を使う。通常の画像失敗は `failures` に入り、部分成功は exit code `5`、authentication/secret failure は `3`、plugin failure は `4` である。stderr は診断用として保存する。[JSON contract](../reference/cli.md#cli-json) と [終了コード](../reference/cli.md#cli-exit-status) を参照する。

### 6. login が必要なサイトの cookie や credential はどう扱うか？

ブラウザーCookieは`cookie browser-import DOMAIN`で再取込できます。旧版のパスフレーズ付きCookie exportも明示importできます。
サイト・SMTP資格情報は`credential plugin set`、`credential smtp set`でプロファイルごとに登録してください。
資格情報用環境変数・旧keyring項目・旧`cookies.enc`は使用せず、自動移行・削除もしません。
保管庫全体の暗号化バックアップは`vault backup`、空のデータルートへの復元は`vault restore`を使います。
[資格情報保管庫](../reference/credential-vault.md)と[secure operations](operate-securely.md)を参照してください。

### 7. plugin を安全に導入・診断するには？

`plugin install SOURCE --yes` は staged install、署名・tree・class の検証、catalog trust を行う。導入後は `plugin list` と `doctor --json` で確認する。`strict` verification を通常運用の既定とし、`warn` や bypass mode は復旧・開発用途だけにする。[plugin package and trust](../reference/plugin-package.md#plugin-catalog) を参照する。

### 8. `request_concurrency: 1` だけで短命の署名 URL を安全に扱えるか？

十分ではない。これは実 transport の同時数だけを制限し、`create_image_request()` の実行中には slot を保持しない。複数の image job が並列なら、複数の署名 URL が発行された後、最終画像 request が順番待ちになり TTL 切れになり得る。URL の発行から取得までを画像単位で順に進める必要がある場合は、`preserve_image_start_order: true`（または chapter/image concurrency をともに `1`）を使う。現行 API にこの二段階を原子的に予約する機構はない。[動的URLの実装手順](dynamic-urls-and-auth.md) を参照する。

### 9. 複数の CLI process を実行しても、サイトへの総並列数は抑えられるか？

抑えられない。`request_concurrency`、origin/domain concurrency、rate limit は一つの process 内の service/gateway ごとの制限であり、別 process 間で共有されない。複数 process を使う運用では、外部 job queue、process 数の制限、サイト側の rate-limit 応答を尊重する retry 設定で総量を制御する。単一 process 内での制限は [HTTP transport](../reference/runtime-behavior.md#http-transport) を参照する。

### 10. `--plugin`／`--force-plugin` を指定して、画像を保存せずに検証できるか？

できる。`image-downloader inspect URL --plugin ID` は通常 matcher が URL を受理することを確認したうえで、通常 download と同じ selection、plugin config、verification、AuthFlow 構築、cleanup を使う。`--force-plugin ID` は同じ検証をした後に matcher だけを bypass する。既定では manifest 順に `create_image_request()` も実行するが、`--manifest-only` を付ければ request hook を呼ばない。いずれも画像 body を fetch、transform、save しない。ただし site `inspect()` と request hook が補助 HTTP を行えばサーバー側のアクセス記録・token 発行などは起こり得るため、純粋な matcher 候補だけを読みたいときは `doctor --host URL --json` を使う。実行時の選択規則は [plugin selection](../reference/plugin-hooks.md#plugin-selection) を参照する。

### 11. image processor の `download_policy` は有効か？

有効ではない。core が scheduler と operation-local request cap に使うのは、選択された **site plugin** の `plugin_settings.<id>.download_policy` だけである。processor の private `config` に並列度に関する値を書いても core scheduler は変更されない。現行設定 parser は processor の `download_policy` を明示的に拒否しないため、設定を受理しても効果がない。この点は設定上の既知の制限であり、設定例では site plugin ID にだけ policy を置く。[plugin download policy](../reference/configuration.md#config-plugin-settings) を参照する。

### 12. 画像を取得せず、署名 URL を含む request の組立結果を確認できるか？

できる。`image-downloader inspect URL --json`（または `download URL --inspect-only --json`）は、manifest 順に `create_image_request()` の後で `AuthFlow.apply()` と HTTP request 組立てを行い、画像 body を送らず送信直前 URL を表示する。既定の `--inspection-data url` はその URL・位置・状態だけ、`--inspection-data http` は source `RequestSpec` と実 header/cookie/Base64 body、`--inspection-data all` はさらに locator、manifest/image metadata、`ImageFetchRequest.plugin_data` を raw で出す。表示レベルは stdout の投影だけで、`--manifest-only` 以外は 3 レベルとも同じ request hook／AuthFlow を実行する。`--manifest-only` は request hook を呼ばない。redirect 後 URL、response header、recovery 結果は response を必要とするため含まれない。署名 URL は表示した時点で失効し得るため後続 download に再利用しない。`url` でも署名 query は秘密値になり得、`http`／`all` は credential を含むので stdout/stderr を log、CI artifact、telemetry、共有端末、チケット、第三者サービスへ転送してはならない。大規模 manifest は全画像を直列解決し、preview body を保持する。解決数・body size の CLI 上限はないため、必要なければ `--manifest-only` を使う。[JSON contract](../reference/cli.md#cli-json) を参照する。

<a id="workflow-retry-faq"></a>

### 13. workflowは追加周回で全URL・全画像を取り直すか？

取り直さない。初回周回は`--candidate-scope all`なら全URL、既定の`updated`なら追加・変更・未完了のURLを
取得する。workflow専用履歴がない初回は両モードとも全URLを取得する。

追加周回では更新元の一覧を再取得し、再試行可能な失敗・未処理があるURLと、追加・変更された候補のURLを
処理する。成功済み・候補情報に変更がないURLのmanifestは再確認しない。候補は`content_id`優先
（なければURL）で識別し、候補URLまたは`revision`の変更を更新とする。同一URLは周回内で一度だけ処理する。
削除URLは取得せず、再登場時は新規として扱う。ローカルファイルは削除しない。

対象URLでも成功・skip済みで画像情報に変更がない画像は保持し、失敗・未処理・追加・変更画像だけを取得する。
cleanupのみ失敗した場合も、変更のない成功画像を保持したまま再処理する。
全成功後は終了し、更新監視のための周回は行わない。再試行対象外の失敗しか残っていない場合も終了する。
詳細な条件表は[実行時動作](../reference/runtime-behavior.md#workflow-retry-rounds)を参照する。

### workflowの取得対象をダウンロード前に確認できるか？

`image-downloader workflow URL --dry-run`で、通常実行の初回周回に選ばれるURLと選択理由、
非選択・削除候補を確認できる。`all`／`updated`に対応し、`--json`では一つの文書を返す。
各URLのmanifest・画像は取得しないため、画像数・保存名・保存衝突・取得成功は予測しない。
更新履歴・完了状態・Cookie・設定・ログファイルは保存せず、通知も送らない。
認証・更新確認の通信とplugin cleanupは実行し、ロックファイルと親ディレクトリは作成し得る。
plugin独自の外部操作まで無副作用と保証するものではない。
本実行では再確認するため、対象一覧が変わる場合がある。再試行オプションは検証するが周回は行わない。
詳細は[CLIリファレンス](../reference/cli.md#workflow)を参照する。

### 14. 同じimage_idで画像内容が同じでも、署名URLだけ変わると再取得するか？

`ImageResource.url`が変われば再取得する。例えば次のクエリ変更も変更扱いとなる。

```text
images/image.jpeg?ver=yymmdd&key-pair-id=aaaa
images/image.jpeg?ver=yymmddhhmmss&key-pair-id=bbbb
```

現行実装は画像本体を比較せず、`ImageResource`の全フィールド（`url`、`image_id`、`index`、`referer`、
`headers`、`metadata`、`original_filename`）を比較する。`referer`／`headers`、加工指定、
元ファイル名だけの変更でも再取得する。chapter／画像の識別子が重複し照合できない範囲も再取得する。
manifestの`revision`だけの変更では成功画像を取り直さない。

現在はこの比較条件を維持する。目的は画像本体の厳密な変更検知ではなく、部分失敗からの回復時に
変更のない成功・skip結果を保持し、不要な再取得・加工や保存衝突を抑えることである。
`metadata`や`headers`／`referer`などは取得・加工へ影響し得るため、単なる付帯情報として除外しない。
保存条件・名前の比較除外や、画像revision／hashが一致すればURL変更を無視する仕組みは未実装である。
内部の全体等価比較では`ImageResource`への比較対象フィールド追加も再取得条件に影響するため、
当面は挙動を変えず、条件と保持理由の明確化を優先する。
[保守上の方針](../maintenance/architecture.md#workflow-image-comparison-maintenance)を参照する。

一方、manifestのlocatorが安定し、`create_image_request()`でだけ署名URLを作る場合、要求URLだけの
変化は比較しない。保持された成功画像では同hookも呼ばない。pluginはlocatorに秘密値を入れず、
短命URLの組立をrequest hookで行う。[動的URLの実装手順](dynamic-urls-and-auth.md)と
[比較対象・対象外の情報](../reference/runtime-behavior.md#workflow-retry-rounds)を参照する。

### 15. workflowの再試行にはどのような制限があるか？

- 成功画像の保持は同じ実行中に限る。次回起動はURL単位の完了状態だけを使い、未完了URLの成功画像も通常処理する。
- 成功済み・変更なしのURLはmanifestを確認しないため、更新元候補が変更を伝えない画像更新は検出できない。
- 画像情報が同じまま画像本体が変わった場合も検出できない。保存済みファイルの破損・削除は検証しない。
- 再試行対象外の失敗は繰り返さない。通信・認証・plugin・画像加工の失敗は対象だが、恒久的4xx（401／403／408／429を除く）、秘密情報不足、未対応形式、制限違反、保存失敗・ファイル衝突などは対象外。
- 画像の再取得にも既存ファイル方針を適用する。`rename`では追加ファイル、`error`では衝突が起き得る。通常の`skip`は取得・加工後の保存省略だが、同一実行で保持したskip結果は再取得しない。
- 出力先・加工設定の変更は候補の更新判定に含めない。完了済みURLを別条件で取得する場合は`all`を指定する。
- 標準は追加1周回・待機600秒。待機中も同じprofile・plugin・更新元のprocess lockを保持するため、別workflowは待つ。
- 再試行期限は初回周回終了後から待機・チェック・取得を含む。cleanupと開始済み書込みは完了させるため、終了時刻が期限を超える場合がある。

<a id="faq-workflow-timeouts"></a>

#### 期限を指定しなければ、無限に待機する可能性があるか？

ある。`--workflow-retry-timeout`未指定なら追加周回全体の時間上限はなく、プラグインの更新確認・認証・加工処理やcleanupが終了しなければ待ち続ける可能性がある。周回数の上限は、1周回の所要時間の上限ではない。

通常のHTTP無応答やcoreのロック競合には個別タイムアウトがある。組込み既定ではHTTPの各待機は30秒、要求の試行は最大3回、coreのプロセス間ロック取得も30秒である。ただしHTTPの読み取り期限は次のデータを待つ時間なので、少量ずつ届く応答は長時間続き得る。保存先ファイルが他アプリにロックされている場合は通常エラーとなり、開けるまで無限に再試行するわけではない。

OSのI/O自体の停止はロック競合とは別で、ファイル操作の終了時刻を保証するタイムアウトはない。また期限を指定しても、同期処理によるイベントループの停止やキャンセルに応答しない処理を強制終了できるとは限らない。cleanupと開始済み書込みは待つため、期限到達後もそれらが停止すれば無期限に待機し得る。初回周回は意図的に全体期限の対象外である。

現在は外部watchdogによる強制終了を行わず、`--workflow-retry-timeout`だけでプロセスの終了時間を保証する設計ではない。詳しくは[期限と無期限待機の制限](../reference/runtime-behavior.md#workflow-timeout-boundaries)を参照する。

設定・ロック・状態異常、予期しない内部例外、更新チェック失敗では停止する。画像単位の継続は
`continue_on_image_error`に従う。オプション、終了コード、JSONの周回・試行履歴は
[CLIリファレンス](../reference/cli.md#workflow)、状態と判定の詳細は
[実行時動作](../reference/runtime-behavior.md#workflow-retry-rounds)を参照する。

## ライブラリ利用者向け Q&A

### 1. `DownloadService` の resource lifetime は誰が管理するか？

`RuntimeComposer.compose()` が作った service は caller が所有し、必ず `async with` または `await service.close()` で閉じる。HTTP client、worker resource、log、state の cleanup を service に任せる。

```python

from image_downloader import DownloadRequest
async with RuntimeComposer(
    config,
    config_root=config_root,
    plugin_root=plugin_root(config),
).compose() as service:
    result = await service.download(DownloadRequest(url="https://example.test/gallery"))
```

import と設定ロードを含む完全な例は [embedded download tutorial](../tutorials/embedded-download.md) を参照する。

`compose()`自体が失敗してserviceを返さなかった場合は、composerが作成済みの資源を解放し、
元の例外・中断を再送出する。callerが部分的なserviceを閉じる必要はない。
失敗時はcookie保存・通知送信を行わず、作成済みのlogやdirectoryは残す。
動作中のasyncio event loop内からでも同期APIを使えるが、失敗時はcleanupの完了を待つ。
詳細は[組立て時の所有権](../reference/runtime-behavior.md#runtime-construction)を参照する。

### 2. `DownloadResult` と例外はどう使い分けるか？

通常の fetch/process/save failure は、`continue_on_image_error=true` なら `ImageOutcome.failure` に入り、`DownloadResult` は返る。authentication、configuration、plugin、storage safety、lock、cancellation の失敗は部分 result を返さず例外になる。catch する例外と stable code/reason は [caller outcomes](../reference/library-api.md#api-call-outcomes) と [error catalog](../reference/library-api.md#api-errors) を参照する。

### 3. 一回だけ plugin 設定を上書きするには？

`DownloadRequest` の `plugin_overrides` に plugin ID から object への mapping を渡す。設定は selected candidate に対して検証され、YAML には保存されない。

```python

from image_downloader import DownloadRequest
await service.download(DownloadRequest(url="https://example.test/gallery", plugin_overrides={"com.example.gallery": {"page_size": 50}}))
```

[one-operation override](../tutorials/embedded-download.md#use-a-one-operation-plugin-override) を参照する。

### 4. 更新だけを確認して画像を保存しないには？

`await service.check_updates(UpdateCheckRequest(url=url))` を使う。選ばれた plugin が `UpdateProvider` を実装している必要があり、結果は完全な `UpdateResult` または例外である。CLI の対応操作は `download URL --refresh-update-snapshot` である。[update tutorial](../tutorials/embedded-download.md#check-a-complete-update-snapshot) を参照する。

### 5. 一つの service で複数 download を並列実行できるか？

できない。一つの `DownloadService` 内では `download()` と `check_updates()` は直列化される。独立した operation を並列化する必要があるなら、service を別に compose し、それぞれの resource lifetime を閉じる。画像と章の内部並列度は config で制御する。[実行ライフサイクル](../explanation/execution-lifecycle.md#lifecycle-concurrency) を参照する。

### 6. library API から plugin を強制選択できるか？

できる。`await service.download(DownloadRequest(url=url, plugin_id="com.example.gallery"))` は通常 matcher が URL を受理するときだけ選択する。テストや復旧で matcher を bypass する必要があるときだけ `force_plugin=True` を併用する。`plugin_download_policy_overrides={"com.example.gallery": {"request_concurrency": 1}}` は一 operation の core policy をさらに制限する。[runtime facade](../reference/library-api.md#api-configuration) と [plugin selection](../reference/plugin-hooks.md#plugin-selection) を参照する。

### 7. event や log を成功判定に使ってよいか？

使わない。成功・失敗の主な判定は `DownloadResult`、`ImageOutcome.failure`、公開例外で行う。event、notification、log は観測用であり、cleanup failure も主 operation の結果を置き換えない。[ログ・イベント・通知の解説](../explanation/observability.md) を参照する。

### 8. 複数の `DownloadService` で HTTP 上限・rate limit は共有されるか？

共有されない。HTTP pool、cookie jar、origin/domain limiter、rate limiter は service 単位で所有される。同じ service の `download()`／`check_updates()` は直列化されるため、並列 operation のために複数 service を compose すると、その service 間で request 上限は合算されない。アプリケーション全体の上限が必要なら、呼出側で semaphore／queue を置くか、一つの process に operation coordinator を設ける。[runtime facade](../reference/library-api.md#runtime-facade) を参照する。

### 9. cancellation 時に partial `DownloadResult` を受け取れるか？

受け取れない。`asyncio.CancelledError` は `DownloadResult` に変換されず再送出される。途中まで保存されたファイルがある可能性を結果 DTO から復元する契約もないため、呼出側は cancellation を例外として扱い、出力 directory や event/log を必要に応じて運用上確認する。完了済み結果が必要な job system では、operation を小さな独立 job に分割する。[caller outcomes, ownership, and cancellation](../reference/library-api.md#caller-outcomes-ownership-and-cancellation) を参照する。

### 10. `ImageArtifact` から最終 response URL や response header を読めるか？

`ImageArtifact`、`DownloadResult`、`--json` からは読めない。`source_url` は manifest の locator であり、HTTP response URL ではない。ただし plugin の site transform は `TransformContext.transport_metadata` から、実送信された initial/final request、最終 response URL/header を読める。image processor は `image_processors.transport_metadata_access` でその site plugin を明示許可されている場合だけ raw 値を読み、それ以外は redacted snapshot を受ける。raw 値を artifact、結果、log へコピーしてはならない。[value objects](../reference/library-api.md#value-objects-results-and-protocols) を参照する。

### 11. 大きな manifest を逐次処理または逐次通知できるか？

できない。`inspect()` の完全な `DownloadManifest` が返って初めて画像 job が始まり、public API に manifest item の stream や progress callback はない。大量の pagination を扱う plugin は `inspect()` 内で有限な集合へ収束させる必要がある。規模上これが成立しないサイトは、サイト側の page/chapter 単位 URL を別 operation として呼出側で分割する。[dynamic discovery](../explanation/execution-lifecycle.md#dynamic-discovery-and-recovery) を参照する。

### 12. `plugin_download_policy_overrides` は自動選択 plugin にどう指定するか？

候補ではなく、選択される site plugin の ID を key に渡す。自動選択で ID が事前に分からない場合は `PluginRuntime` の選択診断または CLI `doctor` で通常 matcher の結果を先に確認し、その ID を渡す。別 plugin の ID を含む override は設定エラーであり、候補すべての policy を同時に渡すことはできない。確実に対象を固定したい場合は `plugin_id`（必要なら `force_plugin=True`）を併用する。[runtime facade](../reference/library-api.md#runtime-facade) を参照する。

### 13. 保存せずに manifest と request 組立結果を取得するには？

`await service.inspect(InspectRequest(url=url))` は `ManifestInspectionResult` を返す。既定では manifest 順に `create_image_request()` を一回ずつ呼び、各成功は raw `RequestSpec`、`plugin_data`、bare `RequestSpec` か `ImageFetchRequest` かを持つ。ある画像の解決失敗は `ImageRequestResolution.failure` に入り、後続画像を続ける。一方、selection、manifest `inspect()`、AuthFlow 構築、cleanup、cancellation の失敗は result を返さず例外となる。`resolve_image_requests=False` なら image request hook を呼ばず空の resolution 一覧を返す。画像 body、recovery、transform、processor、save、event、notification、update state は実行しないが、plugin hook の補助 HTTP は起こり得る。結果の request material は credential を含み得るため、保存・log・外部公開をしない。CLI の `--inspection-data` と異なり library result は常に raw preview を持つ。画像数・request body size の上限や streaming result はないので、大規模な場合は source URL を page/chapter 単位に分けるか `resolve_image_requests=False` を使う。[caller outcomes](../reference/library-api.md#api-call-outcomes) を参照する。

## plugin 開発者向け Q&A

### 1. config によって URL matcher を変えられるか？

`matches(url, config, app_settings)` を実装する。URL・固有config・秘密情報を除去したapp_settingsに依存できる。同期・副作用なしで、network、secret取得、filesystemを使ってはならない。判定に必要な不正設定は安全にFalseとし、完全な設定検証は選択後の `validate_config()` で行う。不一致なら汎用fallbackへ進む場合があるため、設定不正はdoctorの設定診断も確認する。[selection contract](../reference/plugin-hooks.md#plugin-selection) と [移行手順](../maintenance/configured-matching.md)を参照する。

### 2. `inspect()` はどこまで仕事をするべきか？

URL を検査して一つの完全・有限・deterministic な `DownloadManifest` を返す。cursor/page API の反復、停止条件、重複排除、上限はここで完結させる。JavaScript、browser automation、infinite scroll の後追いは core が行わない。`context.requests` で HTTP を実行する。[dynamic discovery](../explanation/execution-lifecycle.md#dynamic-discovery-and-recovery) を参照する。

### 3. 署名 URL と失効後の再発行はどの hook に置くか？

manifest には解決可能な locator と必要なら識別子を置く。canonical URL、stable ID、placeholder を使えるが、秘密値を置いてはならない。画像 fetch 直前の短命 URL 発行は `create_image_request()` が locator を解釈して actual absolute HTTP(S) `RequestSpec.url` を返す。auth refresh 後も HTTP `status >=400` が残る場合の一回限りの再発行は `recover_image_request()` で行う。transport failure に recovery hook は呼ばれない。[動的URLの実装手順](dynamic-urls-and-auth.md) を参照する。

### 4. 認証はどのように実装するか？

認証endpointへの通信は `AuthContext.requests` を使う。認証へ再入せずHTTPエラー応答の本文も確認できる。認証フックで通常の `context.requests` を使うと `AuthReentryError` となる。[契約](../reference/plugin-hooks.md#plugin-hooks)を参照する。

### 5. plugin が利用できる network と secret の境界は？

`PluginExecutionContext` だけが `requests` と `secrets` を持つ。`inspect`、image request/recovery、`auth_flow` とその flow でのみ、`RequestSpec` を通じて通信し、secret を logical name で読む。site transform と processor transform が受ける `TransformContext` には network/secret capability がない。raw client、YAML の raw credential、secret の永続書込みは許可されない。[capability contexts](../reference/plugin-hooks.md#plugin-contexts) を参照する。

### 6. `create_image_request()` と `transform_image()` の共有 state はどう設計するか？

選択された site instance は同 operation 内の auth、inspection、request、transform hook で共有され、画像 hook は並列に呼ばれる。inspection 時に確定した画像単位の非秘密情報は `ImageResource.metadata`／`TransformContext.image_metadata` を優先する。遅延取得する共有値は lock/Future で coalesce し、画像ごとの値は `image_id` を key に分離する。unselected temporary instance の state に依存せず、他画像の完了順にも依存しない。[concurrency](../explanation/execution-lifecycle.md#lifecycle-concurrency) を参照する。

### 7. 鍵を使う変換と package 配布で注意する点は？

変換に必要な鍵や response 由来の値を request-capable hook で取得したら、画像単位の request-time data は `ImageFetchRequest.plugin_data` で site transform に渡せる。これは transform-only で artifact や log、例外、manifest、YAML には自動コピーされない。processor に raw 値を渡すには利用者が processor/site の組を明示許可する必要があるため、processor が本当に必要としない限り site transform 内で完結させる。複数画像で共有する遅延取得値は operation 内で lock/Future により並列安全に管理する。secret は外部 reference とし、長期保存しない。配布時は author-default YAML、entry source、helper を含む source tree を署名し、変更後は file-tree hash と signature を再生成する。`manifest.json` を手編集しない。[plugin settings and secrets](../reference/configuration.md#config-plugin-settings) と [signing workflow](../reference/plugin-package.md#plugin-signing-workflow) を参照する。

### 8. `create_image_request()` の補助 API 呼出と画像取得を一連で直列化するには？

`context.requests.execute()` で補助 API を呼び、返した `RequestSpec` を core に画像取得させる。`request_concurrency: 1` は補助 API と画像取得という各 transport を直列にするが、hook の実行から最終取得まで同じ lock を保持しない。短命 URL で画像ごとの発行・取得順まで保証するには利用者に `preserve_image_start_order: true` を設定してもらう。hook 側で core の semaphore を再実装したり raw client を使ったりしてはならない。現在は atomic な request reservation API がない。[lifecycle concurrency](../explanation/execution-lifecycle.md#lifecycle-concurrency) を参照する。

### 9. response header や最終 URL が transform に必要な場合は？

site `transform_image()` は `context.transport_metadata` から成功した最後の physical response の URL/header、AuthFlow 後 initial request、redirect 後 final request を読む。`ImageArtifact.source_url` は locator のままである。processor の raw access は default deny であり、利用者が `image_processors.transport_metadata_access` に processor ID と selected site ID の組を明示した場合だけ許可される。未許可 processor は query、header/cookie 値、plugin data が mask された同型 DTO を受ける。raw URL/header を artifact、manifest、result、event、log にコピーしてはならない。[capability contexts](../reference/plugin-hooks.md#capability-contexts) を参照する。

### 10. `metadata` に構造化データや秘密値を置けるか？

`ImageResource.metadata` には置けない。これは `inspect()` 時点で確定する immutable `Mapping[str, str]` の**非秘密**情報だけである。構造化データは stable ID と小さな文字列属性に正規化する。request 時にだけ transform へ渡す必要がある値は `create_image_request()` / recovery が `ImageFetchRequest(request, plugin_data)` を返して渡せる。`plugin_data` は transform-only で raw access は site と明示許可 processor に限られ、artifact、result、event、log へ自動コピーされない。それでも無制限の payload や長期保存先ではない。token、cookie、鍵、署名 URL、raw response header を `ImageResource.metadata`、manifest metadata、artifact に置かない。[capability contexts](../reference/plugin-hooks.md#capability-contexts) を参照する。

### 11. plugin の runtime 利用ごとの cache／resource はいつ破棄されるか？

selected site plugin instance は一回の `download()` または `check_updates()` の hook 群で共有され、configured image processor instance は一回の download で共有される。いずれも runtime が使い終えたとき、任意の `cleanup_after_use()` を一回だけ呼ぶ。通常の `def` と `async def` のどちらでも実装でき、async の戻り値は await される。完了後、runtime は同じ instance の plugin hook を再び呼ばないが、object の破棄や外部コードからの利用禁止を意味しない。success、inspect/auth/image failure、cancellation、update check のいずれでも対象で、processor cleanup が先、site cleanup が後である。temporary matcher instance には cleanup は呼ばれない。`aclose()`、`close()`、`aclose_operation()`、`close_operation()` は cleanup hook として呼ばれないため、既存 plugin は移行する。正常終了時の cleanup failure は `PluginError`、すでに失敗/cancellation があるなら主原因を維持して diagnostic に残る。[plugin hooks](../reference/plugin-hooks.md#cleanup-after-runtime-use) を参照する。

### 12. plugin 自身が scheduler や origin ごとの rate limit を指定できるか？

できない。plugin private `config` は plugin の動作を設定するもので、core scheduler を変更しない。選択 site plugin の `download_policy` は request/chapter/image の上限を global/host 設定以下へ下げられるが、origin/domain concurrency、rate limit、retry、timeout は application の `network` policy が一元管理する。plugin が raw HTTP client や独自 limiter でこれを迂回してはならない。[設定スキーマ](../reference/configuration.md#config-schema) と [HTTP transport](../reference/runtime-behavior.md#http-transport) を参照する。

### 13. display-only inspection で `create_image_request()` はどう呼ばれるか？

`service.inspect(InspectRequest(url=url, resolve_image_requests=True))` と CLI `inspect` は、manifest の chapter/images 配列順に一画像ずつ `create_image_request()` を呼び、`auth=AuthMode.AUTO` の request には `AuthFlow.apply()` も適用して送信直前 `EffectiveRequestPreview` を組み立てる。core は request を画像 transport に送らず、redirect、response 判定、画像応答によるrefresh、recovery、transform、save を実行しない。source request は得られても auth／組立てが失敗した画像は `partially_resolved` となり、後続画像の inspection は続く。`create_image_request()` の補助通信や認証準備・検証・更新が `AuthContext.requests` を使えば token 発行などのサーバー側副作用は起こり得る。plugin は画像 URL を raw client で直接 fetch して inspection を迂回してはならない。CLI の公開範囲は `--inspection-data` で選び、library result 自体は完全な raw diagnostic data を保持する。[動的URLの実装手順](dynamic-urls-and-auth.md) を参照する。
## workflowの結果や未完了状態をあとから確認したい

### 変更がない2回目の実行で`success=0`になるのはなぜか？

`URL results`は取得対象URLの結果集計であり、workflowの実行回数ではない。`updated`で前回完了済みの候補に変更がなければ対象0件となり、`workflow (updated): success`でもURL別の全件数は0になる。その正常終了した実行自体は、履歴保存に成功すれば履歴1件として保存される。

通常workflowとstateのlist/show/history/runには、初回周回の候補数・選択URL数と理由を表示する。「候補はあるが変更なし・前回完了済み」と「プラグインが候補を返さなかった」を区別し、削除は別に説明する。追加・変更・未完了・全件指定も表示する。ここでの変更なしはプラグイン返却一覧の比較であり、画像内容を確認した保証ではない。

初回実行かどうかは記録されていないため、追加候補だけを根拠に初回とは表示しない。更新確認・対象選択前の停止は未確定、初回周回情報がない履歴は未記録と表示する。再試行で混ざった理由から初回の理由を推測しない。詳しくは[CLIのworkflow出力](../reference/cli.md)を参照。

listはfeedの概要、showは候補と最新結果の詳細、historyは実行の概要、runはURL別試行・周回・停止原因を表示する。`current state: not available`は現在状態が未作成であることを示し、保存済みの空一覧とは異なる。JSONでは`state_available`で判別する。通常workflowの`outcome`は正常終了・未完了・全体停止・期限終了・キャンセルを区別し、URL別失敗0件だけでは正常終了と判断しない。過去の汎用`plugin_error`の原因は推測して変更しない。

`state workflow show URL`で現在の候補・完了状態と最新の保存結果、`state workflow history URL`で複数回の履歴、`state workflow run RUN_ID`でURL別結果と周回集計を確認できる。オフラインで表示し、実行中かどうかやローカル成果物の正しさは推測しない。「未完了」は失敗・未処理・実行中を区別する記録ではない。

`state workflow list`の実行結果は各feedの最新1件のみ。過去の履歴が削除されたわけではなく、同じURLを複数回実行してもlistの表示は最新のRUN_IDに切り替わる。過去の保存履歴は`py -m image_downloader state workflow history URL`で確認する（URL省略で全feed、既定20件、`--limit N`で件数変更）。listの通常出力にもこの案内を表示する。

通常workflowは履歴を自動記録するが、dry-run、API開始前の設定エラー、導入前の実行は記録しない。強制終了時には記録が残らないことがある。履歴保存に失敗しても元のworkflow結果・終了コードは維持し、JSON/APIの`history_saved`と警告で確認できる。

<a id="workflow-state-recovery"></a>

### ワークフロー状態・履歴が破損したときの復旧

状態と履歴はプロファイル単位で独立したファイルに保存する。

| ファイル | 内容 | 正常なバックアップなしで再作成した場合 |
|---|---|---|
| `workflow.json` | 全フィードの候補・revision・完了状態 | 完了・未完了などの状態を失い、次の通常workflowで候補が初回確認として選択される |
| `workflow-history.json` | 全フィードの実行履歴・RUN_ID・成果物照合記録 | 以前の実行履歴を参照できなくなり、次回の履歴保存から蓄積を再開する |

不正な形式や読取りエラーがあるファイルは自動修復・上書きしない。状態が破損した場合はworkflowが停止し、
履歴が破損した場合は履歴表示・整理が失敗し、workflowの履歴保存時にも警告する。
未知のスキーマや旧版の`completed`形式が原因の場合は、先に対応するアプリのバージョンを確認する。
読取り権限、空き容量、ストレージの障害も確認し、ファイル自体が正常なら原因を解消してから再試行する。

1. 対象プロファイルのCLI・ライブラリ呼出し・定期実行をすべて停止し、復旧中は再開しない。
   実際に使用している`--profile`と`--data-root`、`--config`を確認する。
   `config explain --profile NAME`で有効な`storage.data_root`を確認でき、`null`の場合は
   `config path`の`default_data_root`を使う。設定やデータルートを明示して実行している場合はその指定も反映する。
   対象ファイルは`<data-root>/profiles/<profile>/state/`にある。
2. 安全な別ディレクトリに両ファイルの存在するものをコピーして保全する。復元前の原本も後述の手順で退避する。
   保存済みURLを含むため、アクセス権が管理された場所に置く。正常なファイル、既存バックアップ、ロックファイル、
   `updates.json`、Cookie、資格情報、画像、ログには変更を加えない。
3. 正常と思われるバックアップがあれば、元のデータルートと異なる空の絶対パスに検証用ディレクトリを用意する。
   例えば`C:\Recovery\image-data-check`を作り、その配下の`profiles\comics\state`へ検証対象のコピーを
   元のファイル名で配置する。片方だけ復元する場合は、そのファイルのみ配置して検証できる。
   実際のプロファイル名に置き換え、通常使用している`--config`があれば以下のコマンドにも指定する。

   ```powershell
   image-downloader state workflow targets --profile comics --data-root "C:\Recovery\image-data-check" --json
   image-downloader state workflow history --limit 1 --profile comics --data-root "C:\Recovery\image-data-check" --json
   image-downloader state workflow list --profile comics --data-root "C:\Recovery\image-data-check" --json
   ```

   `targets`は状態、`history`は履歴を読み、`list`は両方を読み込む。終了コード0であることと、
   期待した候補や履歴が存在することを確認する。`--limit 1`は表示件数だけを制限し、履歴全体が読み込まれる。
   これらは通信やプラグイン実行を行わず、ロックとその親ディレクトリを除いて状態ファイルを変更しない。
4. 実際の`state`ディレクトリで、破損したファイルだけを未使用の名前（例`workflow.json.corrupt-20261218-120000`）
   に変更して原本を退避する。既存の退避ファイルは上書きしない。検証済みバックアップがある場合は、
   バックアップを同じ`state`ディレクトリ内の別名の一時ファイルへコピーし、コピー完了後に元のファイル名へ変更する。
   元のファイル名が既に存在する場合は作業を中止し、再び実行中の処理がないか確認する。
   正常なバックアップがない場合は退避したままにする。ファイルの不在は空の状態・履歴として扱われる。
5. 手順3のコマンドを実際のデータルートとプロファイルで再実行し、状態と履歴の表示を確認してから定期実行を再開する。
   元の状態を再作成する場合は、まず`image-downloader workflow URL --profile comics --dry-run`で
   通常の設定を使った候補選択を確認する。dry-runでも配信元への通信は発生する。
   取得済みファイルの再取得が起こり得るため、通常実行前に`--existing-file`の方針も確認する。

古いバックアップを復元すると、そのバックアップ作成後の更新が失われる可能性がある。状態と履歴の保存時点も異なり得る。
破損時のデータを残したまま手作業でレコードを抜き出して結合する機能はない。
履歴を再作成した場合、失われたRUN_IDに対する`verify workflow`は判定不能になる。
既存の画像やログは引き続き利用でき、`verify logs`で残ったログを検査できるが、そこから完了状態や照合記録は自動復元しない。
復旧と再開を確認した後も、元の破損ファイルとバックアップは必要な期間保管する。

## generic HTMLでworkflowを使うと何を更新確認するか？

<a id="generic-html-encoding"></a>

### HTMLの文字コードと修正による影響

コアの`core.generic-html`は、BOM（UTF-8／UTF-16LE／UTF-16BE）、非ASCIIバイトを含む正常なUTF-8、
HTTPのcharset、先頭1,024バイト内の最初の有効なmeta宣言、UTF-8の順に復号方法を選ぶ。
metaはcharset属性とhttp-equiv="Content-Type"に対応する。Shift_JIS系はCP932拡張文字も扱う。
ASCIIだけで構成されるISO-2022-JPは宣言を参照する。未知の宣言は飛ばし、復号エラーは置換する。
metaのUTF-16はUTF-8、x-user-definedはWindows-1252として扱う。統計的な自動推測は行わない。
UTF-8の既存結果を保つ優先順位であり、ブラウザの宣言優先方式とは一部異なる。

この処理はコア提供のクラス本体だけに適用する。独自プラグインとGenericHtmlPluginを継承した別クラスは
従来の復号方法を維持し、HTTP層の本文bytes・headersやプラグイン選択は変更しない。
download・inspect・workflowと、`--query-targets-from-workflow-url`を指定した
`state workflow targets/set/reset`は、`core.generic-html`を選択した場合にこの復号処理を使う。
独自プラグインを選択した場合は適用しない。stateの問い合わせでは画像取得を行わず、
保存条件は[対象URLの状態管理](../reference/cli.md)を参照する。
問い合わせ指定のないstate workflowと、doctor・config・plugin・cookie・verify・helpはHTMLを復号しない。
webencodingsの必須依存追加は全利用者のインストール環境に関係する。

旧文字コードを正しく読めるようになると、作品名・保存先名、画像URL・IDが変わり得る。
旧フォルダーやworkflow状態は自動移行しない。新しい保存先に既存ファイルがあればexisting_file設定に従う。
URL・IDの修正はrevisionを変えるが、タイトルだけの修正はrevisionを変えないため、完了済みupdatedでは再取得しない。
修正後の結果を確認するには以下を使い、必要に応じて通常downloadかallで再取得する。

```text
image-downloader inspect URL --manifest-only --json
image-downloader download URL
image-downloader workflow URL --candidate-scope all
```

### 相対URLと更新対象

画像の相対URLはリダイレクト後の最終レスポンスURLを基準に解決する。最初の`base href`が
有効なHTTP(S) URLなら、その値（相対指定も可）を基準にする。空のhrefは最終レスポンスURLを使い、
不正なURLやHTTP(S)以外のbaseは無視して最終レスポンスURLへ戻る。後続のbaseは採用しない。
画像の自動RefererはbaseのURLではなく最終レスポンスURLを参照元とする。
コア提供の`GenericHtmlPlugin`クラス本体では、userinfo・fragmentを常に除去し、
同一オリジンにはパス・クエリを保持したURL、別オリジンには`scheme://host[:port]/`だけを使う。
HTTPSからHTTPへの画像要求では自動Refererを省略する。サブドメイン・異なるportも別オリジンである。
manifest／RequestSpecの`referer`がoriginや`None`に変わるため、完全なページURLを要求するCDNは403等になり得る。
403やHTMLの宣言を理由に完全URLへ戻す処理はない。必要なサイトでは独自プラグインがRefererを明示する。

独自プラグイン・継承クラスと、プラグインや設定で明示したRefererは従来の扱いを維持する。
自動値が`None`でも、`network.headers`の明示Refererがあれば送信される。
同一オリジンのクエリと明示Refererの秘密部分は保持される。[自動値の保証範囲](../reference/runtime-behavior.md#組込み汎用htmlの自動referer)を参照する。

`core.generic-html`は指定ページ自身を1件の候補として返し、リンク先を巡回しない。初回・未完了・`all`ではページを取得し、完了済みの`updated`では画像一覧が変わったときだけ取得する。revisionはURL・index・image_idの返却順の一覧（重複を含む）を固定JSONにしてSHA-256を計算する。本文・タイトル・保存設定の変更は対象外。画像追加・削除・順序・ID・署名クエリを含むURLの変更は対象になる。

これは画像データのハッシュではないため、URLが同じまま画像内容だけが変わる場合は検出できない。更新確認と選択後のmanifest取得でHTMLを別々に取得するため、両者の間にページが変わることもある。追加周回の成功画像保持・再取得条件は従来どおり。画像0件でもgenericは1章を返すため、通常取得とworkflowはいずれも成功する。空manifest許可設定が制御するのは章0件である。

Referer制限は画像URL・index・image_idとrevisionの計算方式を変えず、既存の完了状態を移行しない。
完了済みの`updated`を一律に再取得させる変更ではない。追加周回では`ImageResource`全体の比較を維持するため、
別オリジン画像の自動Refererが同じoriginに留まれば、ページのクエリ変更だけでは成功画像を再取得しなくなる。
同一オリジン画像ではページのクエリを保持するので、その変化は従来どおり再取得条件になる。

`--dry-run`はHTMLによる一覧確認だけを行い、対象manifest・画像を取得せず履歴も保存しない。別のプラグインが更新確認に非対応なら、安全な固定エラー`update_check_unsupported`（終了コード4）で停止する。古い履歴の`plugin_error`は書き換えない。詳しくは[CLI](../reference/cli.md)と[API](../reference/library-api.md)を参照。

通常 workflow は実行履歴を保存し、期限が過ぎた記録も手動で整理するまで表示する。実行履歴台帳と専用ログを別々に判定し、既定では90日以上経過した実行があるか容量が100 MiBを超えたときに整理を案内する。台帳は `state workflow prune --dry-run`、取得予定 JSON・逐次 JSONL・逐次 `.log` は `state workflow prune-logs --run-id RUN_ID --dry-run` で確認できる。手動の履歴整理は期間内の最後の1件を残すため、整理後も容量が上限を超える場合がある。
