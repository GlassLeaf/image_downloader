<a id="plugin-hook-reference"></a>

# プラグインフックリファレンス

<a id="plugin-hooks"></a>

この文書はプラグインフックの入出力、権限、例外の正本です。呼出し順・回数・並行性は[実行ライフサイクル](../explanation/execution-lifecycle.md)を参照してください。

<a id="plugin-selection"></a>

選択処理では、ユーザーの`site_plugins.order`と`selection.origins`だけでIDを確定し、そのプラグインだけを検証・生成します。validate_configの後に`matches(url, config, app_settings)`を一回評価します。失敗・不一致の場合は停止し、次順位やfallbackへ進みません。旧match_priority・selection_priorityは使用しません。`--force-plugin`が省略するのはmatchesだけです。[手動移行ガイド](../how-to/plugin-security-migration.md)を参照してください。

| フック | シグネチャ | 契約 |
| --- | --- | --- |
| 検証 | `validate_config(self, config: Mapping[str, object], app_settings: Mapping[str, object]) -> None` | 同期処理で副作用なし。不正なプラグイン固有設定は `ValueError`。 |
| 選択 | `matches(self, url: str, config: Mapping[str, object], app_settings: Mapping[str, object]) -> bool` | 同期・副作用なし。`validate_config()`が成功した後に呼ばれる。URLの非対応は `False` とする。設定は読み取り専用で、状態を後続処理へ保存しない。予期しない例外とbool以外の戻り値は `PluginError`。 |
| 検査 | `async inspect(self, url: str, context: PluginExecutionContext) -> DownloadManifest` | operation ごとに一回、有限で完全な manifest。pagination はここで完結し、JS/DOM/browser execution はない。画像の論理的な元名が分かる site plugin は `ImageResource.original_filename` に非秘密な単一ファイル名を設定できる。 |
| 画像要求 | `async create_image_request(self, image: ImageResource, context: PluginExecutionContext) -> RequestSpec | ImageFetchRequest` | image fetch 直前に一回。`image.url` の locator（canonical URL、ID、placeholder のいずれでもよい）と `image_id` から header/referer/直前 API 解決を行い、実際に送信する absolute HTTP(S) `RequestSpec.url` を返す。request-time の transform data が必要なら `ImageFetchRequest(request, plugin_data)` を返せる。locator 自体は transport に送られない。 |
| 回復 | `async recover_image_request(self, image: ImageResource, failed: RequestSpec, response: RequestResponse, context: PluginExecutionContext) -> RequestSpec | ImageFetchRequest | None` | AuthFlow refresh 後にも HTTP `status >=400` が残るときだけ最大一回。transport failure には呼ばれない。short-lived URL を再発行するか `None`。bare `RequestSpec` は直前の `plugin_data` を維持し、`ImageFetchRequest` はそれを置換する。 |
| 認証 | `auth_flow(self, context: PluginExecutionContext) -> AuthFlow | None` | async `initialize(auth_context: AuthContext) -> AuthLease | None`、async `login(auth_context: AuthContext) -> AuthLease`、同期 `apply(request: RequestSpec) -> RequestSpec`、同期 `classify_response(request: RequestSpec, response: RequestResponse) -> AuthDecision`、async `verify(auth_context: AuthContext) -> AuthVerification`、async `refresh(auth_context: AuthContext) -> AuthLease`。`BaseAuthFlow` が既定実装を提供する。 |
| サイト側の画像変換 | `transform_image(self, artifact: ImageArtifact, context: TransformContext) -> ImageArtifact` | 通信・秘密情報へのアクセス権限なし。 |
| 更新確認 | `async check_updates(self, url: str, context: PluginExecutionContext) -> UpdateSnapshot` | 任意。部分的な差分ではなく、完全なスナップショットを返す。 |
| プロセッサーの画像変換 | `transform(self, artifact: ImageArtifact, context: TransformContext) -> ImageArtifact` | 設定済みの処理チェーンの順に実行する。 |
| 任意の保存条件 | `image_save_options(self, artifact: ImageArtifact, context: TransformContext) -> ImageSaveOptions | None` | サイト・プロセッサー共通の同期フック。全変換後の同じArtifactを受け取り、保存の最低条件を返す。 |
| 任意の出力書式値 | `output_format_values(self, context: PluginFormatContext) -> Mapping[str, str]` | selected site plugin と enabled processor に任意で実装できる同期 hook。operation 構成後に一度だけ呼ばれ、同一 operation 内では時点によらず同じ、大文字スネークケース key の非秘密 string mapping を返す。未実装は空 mapping。 |
| 実行時利用後の任意の後始末 | `cleanup_after_use() -> Awaitable[None] | None` | selected site instance と configured processor instance に任意で実装する。runtime がその instance の利用を終えると一回だけ呼び、awaitable は await する。最終戻り値は `None`。 |

更新確認hookがない場合は`UpdateCheckUnsupportedError(PluginError)`を返す。
codeは`update_check_unsupported`、安全な固定reasonは`selected plugin does not support update checks`。
hook内の通常の失敗や不正な返却値は引き続き`PluginError`として区別する。

## 作品・章情報とログへの明示出力

作品情報は `DownloadManifest`、章情報は `Chapter` で提供します。作品タイトル・作者は
`DownloadManifest.title` / `author`、章タイトル・サブタイトルは `Chapter.title` / `subtitle` です。
`Chapter.page_url` は任意のkeyword引数です。章の閲覧ページが分かる場合は、ページを取得したURLなどを基準に
相対リンクを解決し、絶対HTTP(S) URLを渡します。章ログには伏字処理した値を `chapter_url` として記録します。

両DTOに keyword-only の `published_at: str | None`、`publication_date: str | None`、
`log_fields: Mapping[str, str]` を指定できます。既定値はそれぞれ `None`、`None`、空mappingです。
日時はサイトの表記を保持し、日付解析やタイムゾーン変換を行いません。
新フィールドは既存の `repr()` を維持するため文字列表現には含めませんが、等値比較と
`dataclasses.replace()` では保持されます。ログ・inspection JSON・開発支援ツールには明示的に渡されます。

`log_fields` はログへ記録する非秘密の独自項目です。キーは `[a-z][a-z0-9]*(?:_[a-z0-9]+)*`、
値は文字列に限り、コピーして不変化します。不正な型・キーはconstructorでTypeError/ValueError、
hook内の構築失敗や契約違反は `PluginError` になります。既存の `metadata` は自動出力しません。
ログでは `content.<key>` と `chapter.<key>` を区別します。詳しくは
[ログヘッダー](logging.md#chapter-publication-header)を参照してください。

```python
from image_downloader import Chapter, DownloadManifest


def example_manifest() -> DownloadManifest:
    return DownloadManifest(
        title="作品A",
        author="作者名",
        publication_date="2026年11月",
        log_fields={"publisher": "出版社名"},
        chapters=(
            Chapter(
                number=1,
                title="第1話",
                subtitle="出会い",
                page_url="https://example.com/viewer/chapter-1/",
                published_at="2026-11-01 09:00 JST",
                log_fields={"edition": "改訂版"},
                images=(),
            ),
        ),
    )
```

`inspect()` が返した情報からコアが各章の `log.log` を生成します。追加の必須hookはありません。
既存の位置引数とAPI version 3は維持しますが、新フィールドを渡すには対応する本体版が必要です。
旧本体ではTypeErrorになるため、constructor signatureで対応を確認するか対応配布版を指定してください。
新しい `log_fields` は `inspect --inspection-data all` と開発支援ツールでも確認できます。

## 空の結果の許可

<a id="empty-result-permissions"></a>

プラグインは、返す`DownloadManifest`にkeyword-onlyの`allow_empty_chapters`、各`Chapter`に
keyword-onlyの`allow_empty_images`を任意に指定できる。両方ともboolまたはNone（既定値）のみ。
constructorでの不正型は値を含まない固定文言のTypeError、hook内の構築失敗や不正返却値は
既存のPluginError経路で扱う。metadataによる指定と必須hookの追加はない。

| 対象 | 許可・拒否 |
| --- | --- |
| 章一覧0件 | 設定`allow_empty_chapter_manifest=False`なら常に拒否。設定Trueの場合はmanifestのNone/Trueを許可、Falseを拒否 |
| ある章の画像0件 | そのChapterのNone/Trueを許可、Falseを拒否。禁止された空章が一つでもあればmanifest全体を拒否 |
| 画像のある章 | `allow_empty_images=False`でも通常処理を継続 |

作品全体の画像合計では判定せず、章一覧0件にはChapterの画像許可指定を適用しない。
例えば公開前の章だけ空を許可し、通常の章には画像を要求できる。

```python
manifest = DownloadManifest(
    "Book",
    (
        Chapter(1, "Published", images=published_images, allow_empty_images=False),
        Chapter(2, "Coming soon", images=(), allow_empty_images=True),
    ),
    allow_empty_chapters=False,
)
```

新フィールドはreprに出さず、比較には含める。既存位置引数・位置パターンを維持するが、
DTOのfields・signature・slotsは拡張される。新フィールドを渡すプラグインはこの拡張に対応する
本体版が必要で、旧本体ではTypeErrorになる。版番号を変更していないため、番号だけで対応を
判別しない。使用前にconstructor signatureの対応を確認するか、対応する配布版を運用で指定する。
変更したプラグインは通常どおり再署名・再インストールする。未変更プラグインの再署名は不要で、
署名manifest形式・API version 3は維持する。

inspectは空でも結果を返し、詳細JSON（all）は非Noneの許可指定だけを表示する。
許可された空結果のdownload/workflow成功は画像の取得を保証せず、verify workflowでは
no_images / not_acquiredになる。未指定の旧プラグイン・組込み汎用HTMLの空画像成功は残る。
既存の完了状態を自動解除しない。

<a id="optional-additional-files"></a>

## ダウンロードフックの共通宣言

サイトプラグインは試行ごとに1回、同期メソッド `download_hooks(context)` で購読する段階と用途を指定します。
`notify=True` で通知、`additional_files=True` で追加ファイルを有効にします。
両方を選んだ場合も同じ段階のコールバックは用途ごとに1回です。

```python
from image_downloader import (
    AdditionalFileSpec, DownloadEvent, DownloadHook, DownloadHookPoint, PluginExecutionContext,
)


class ProgressObserver:
    def download_hooks(self, context: PluginExecutionContext) -> tuple[DownloadHook, ...]:
        return (
            DownloadHook(DownloadHookPoint.IMAGE_FETCH_SUCCEEDED, notify=True),
            DownloadHook(DownloadHookPoint.IMAGE_FAILED, notify=True, additional_files=True),
        )

    async def on_download_event(self, event: DownloadEvent, context: PluginExecutionContext) -> None:
        print(event.chapter_number, event.image_index, event.point)

    async def additional_files(self, hook, context):
        event = hook.event
        name = f"errors/{event.image_index}-{event.attempt_number}.txt"
        return (AdditionalFileSpec("failure", name, data=event.failure_stage.value.encode()),)
```

本体は宣言を試行ごとに固定します。併用する場合は `DownloadHook(point, notify=True, additional_files=True)` と書きます。
同じ段階の `on_download_event(event, context)` と `additional_files(hook, context)` は同じ読み取り専用の `DownloadEvent` を共有します。
`BEFORE_MANIFEST` では `event.chapter_number` は `None`、章の通知では `event.image_index` は `None` です。
空のタプルは購読なしです。重複した宣言は用途をまとめます。不備のある用途だけを無効にします。
宣言が例外を送出するかタプル以外を返すと、その試行の購読を無効にします。
通知の通常例外は診断ログに記録し、追加ファイルの失敗は追加ファイル結果に記録します。
後続の用途と次の画像も実行します。キャンセルは本体へ伝播します。

| DownloadHookPoint | 発火条件 | 併用時の順序 |
| --- | --- | --- |
| `BEFORE_MANIFEST` | 一覧取得前に試行ごとに1回。章番号・章IDは None | 追加ファイルの受信・一時保管 → 通知 |
| `CHAPTER_READY` | 一覧取得後、章ごと | 追加ファイル → 通知 |
| `BEFORE_IMAGE_FETCH` | create_image_request の前 | 追加ファイル → 通知 |
| `IMAGE_FETCH_SUCCEEDED` | 復旧を含む本文取得成功後、変換前 | 通知 → 追加ファイル |
| `BEFORE_IMAGE_SAVE` | 変換後、保存先決定前 | 追加ファイル → 通知 |
| `AFTER_IMAGE_SAVE` | 保存・スキップ確定後 | 通知 → 追加ファイル |
| `IMAGE_FAILED` | 画像の失敗結果確定時 | 通知 → 追加ファイル（data のみ） |
| `CHAPTER_RESULT_READY` | 全章の通常処理完了後、章ごとに saved、skipped、failed を集計 | 通知 → 追加ファイル |

### 旧 API からの移行

旧 DownloadEventPoint と AdditionalFileHookPoint を DownloadHookPoint に統合しました。
download_event_points と additional_file_hook_points を download_hooks にまとめ、列挙値を DownloadHook で包みます。
旧 after_manifest、before_image_request、after_image_request、after_download は順に
chapter_ready、before_image_fetch、image_fetch_succeeded、chapter_result_ready に変わります。
追加ファイル用設定の additional_points、保存名や JSON にも新しい値を使います。
旧出力は自動改名されず、再取得すると新旧ファイルが併存することがあります。
署名付きプラグインを変更した場合は再署名してからインストールしてください。

### 画像の識別子と通信 URL

`DownloadEvent` は次の3項目を持ちます。章の通知ではすべて `None` です。

| 項目 | 意味 |
| --- | --- |
| `image_url` | 画像イベントで渡す `ImageResource.url`。HTTP URL のほか、`image:123` などの識別子も使えます。 |
| `request_url` | 取得に成功した試行で最初に送信した URL。認証復旧で再発行した場合は復旧後の URL です。 |
| `response_url` | リダイレクトを経て画像本文を返した最終 URL です。 |

`BEFORE_IMAGE_FETCH` と取得失敗時の `IMAGE_FAILED` では通信 URL は両方とも `None` です。
`IMAGE_FETCH_SUCCEEDED` 以降は保存スキップ、変換失敗、保存失敗でも両方を参照できます。
途中の HTTP 応答や再試行ごとの URL は含みません。署名やトークンを含む可能性があるため、
3項目は `repr(event)` から除外します。辞書への変換や個別のログ出力では値がそのまま残ります。

たとえば画像の参照先が別 URL へ転送されたかを確認するには、次のようにします。

```python
def download_hooks(self, context):
    return (DownloadHook(DownloadHookPoint.IMAGE_FETCH_SUCCEEDED, notify=True),)


async def on_download_event(self, event, context):
    if event.request_url != event.response_url:
        print(event.chapter_number, event.image_index, "転送先から取得しました")
```

各通知は完了を待ちます。異なる画像は並行して進むことがあります。通常の例外や None 以外の戻り値は
診断ログに記録して続行します。キャンセルは本体に伝わります。未到達の段階は呼びません。
operation_id、attempt_number、chapter_number、chapter_id、image_index で対象を識別します。
前の試行の確定結果を再利用するとき、画像イベントの再発行は省きます。章の件数には再利用分も含みます。
デスクトップ・メール通知の設定に関係なく実行され、通知先への配信結果や操作全体の最終集計は対象外です。

## 任意の追加ファイル

選択されたsite pluginは任意に `AdditionalFileProvider` を実装できる。
追加ファイルを提供する段階は `additional_files=True` で指定し、受信後・保存後のコールバックは個別に省略できます。

| メソッド | シグネチャ・戻り値 |
| --- | --- |
| 宣言 | `download_hooks(self, context: PluginExecutionContext) -> tuple[DownloadHook, ...]` |
| 提供処理 | `async additional_files(self, hook: AdditionalFileHookContext, context: PluginExecutionContext) -> tuple[AdditionalFileSpec, ...]` |
| 受信後のコールバック | `async additional_file_received(self, result: AdditionalFileReceiveResult, context: PluginExecutionContext) -> None` |
| 保存後のコールバック | `async additional_file_saved(self, result: AdditionalFileSaveResult, context: PluginExecutionContext) -> None` |


`hook.event` で通知と同じ DownloadEvent を参照できます。追加ファイルの宣言は処理段階の順に実行します。


| 段階 | 呼出し時点・利用可能なコンテキスト |
| --- | --- |
| `BEFORE_MANIFEST` | inspect前に一回。manifest/chapter/imageはNone |
| `CHAPTER_READY` | manifest検証・章保存先決定後、章ごと。manifest/chapterあり |
| `BEFORE_IMAGE_FETCH` | create_image_request前、対象画像ごと。imageもあり |
| `IMAGE_FETCH_SUCCEEDED` | auth/recoveryを含む画像取得の最終成功後、変換前。responseもあり |
| `BEFORE_IMAGE_SAVE` | 変換後、画像保存先割り当て前。artifactもあり |
| `AFTER_IMAGE_SAVE` | 保存またはスキップ後。image_outcomeに確定パス・状態あり |
| `IMAGE_FAILED` | image_outcome と event.failure_stage を参照可能。data のみを許可し、request は送信前に失敗として記録します |
| `CHAPTER_RESULT_READY` | 画像処理通常完了後、章ごと。chapter_resultあり。plugin cleanupより前 |

主処理失敗・キャンセルで未到達の段階は呼ばない。画像失敗を結果として返す通常完了では
CHAPTER_RESULT_READYを呼ぶが、後続cleanupで全体が失敗し得る。inspection・plan/dry-run・更新確認だけでは
宣言も追加処理も実行しない。

仕様は `AdditionalFileSpec(file_id, relative_path, request=...)` または `data=bytes`。
IDは `[A-Za-z0-9_.-]{1,128}` の非秘密識別子。relative_pathは章別画像フォルダ基準で、例えば
`metadata/source.json` をその章内に保存する。絶対パス・drive/UNC・親参照・dot/空成分・Windows不正名/ADS・
symlink/reparse pointを拒否する。既存画像を含む衝突は `output.existing_file` に従う。

返却順に取得→received callback→保存/スキップ→saved callbackをawaitしてから次へ進む。
通信は既存gatewayの認証origin・concurrency・size制限を使う。bytesと既存ファイル読み込みにも
`network.max_response_bytes` を適用する。通信・callback中は保存先ロックを保持しない。
原子的書き込みはファイル単位で、画像と追加ファイルの一括transactionはない。

received callbackは取得成功・失敗で一回。bytesも成功として扱いresponse=None。
失敗時はdata=Noneで保存せず、saved callbackも呼ばない。成功時は生bytesとAPIのresponseを渡す。
saved callbackはsaved/skipped/failedで一回。savedは書いた内容、skippedは**既存ファイルの内容**を渡す。
読み込み失敗・サイズ超過時は保存状態を維持し、data=Noneとread_errorを渡す。
callbackの例外・不正な戻り値は別の失敗として記録し、保存取り消し・主処理失敗にはしない。
received callback失敗でも保存を続ける。成功戻り値はNone。CancelledErrorは伝播する。

BEFORE_MANIFESTの取得・received callbackはinspect前に実行する。内容は専用一時領域に保持し、
manifest確定後、同じ内容を各章へ保存する。saved callbackには元pointと対象manifest/chapterを渡す。
章0件はsave/no_targetを記録する。一時領域は成功・失敗・キャンセルで後始末する。

生データは選択site専用で、公開結果・event・log・CLI JSON・historyへコピーしない。
callbackのpathは実保存先、公開pathは相対・秘匿済み。保存内容自体を自動redactionはしないため、
秘密情報を保存するかはpluginが明示的に判断する。必須データはpluginが保持し、後続画像hookで不足を
明示的に失敗させる。画像request/transformへの受け渡しには既存 `ImageFetchRequest.plugin_data` を使える。

並行callbackはoperation_id/attempt_number/invocation_idとchapter/imageで区別する。
保持画像には画像hook/callbackを再実行せず、対応結果を保持する。新試行は必要なデータを再取得する。
追加ファイルだけのretryはない。外部副作用の冪等性はplugin側で扱う。
`DownloadResult.additional_files` はreceive/save/read/callbackの安全な結果を別々に記録し、画像の
saved_files/failures・CLI終了コード・retry判定を変更しない。CLI/workflow履歴にも別項目で投影し、
旧履歴の欠落項目は空として読む。
例は [additional-files sample](../../../examples/plugin-v3-additional-files/README.md) を参照する。

<a id="manifest-numbering"></a>

## manifest内の採番

`inspect()` を実装する site plugin は、manifest の採番にも責任を持つ。複数の
`Chapter` を含む `DownloadManifest` では、各 `Chapter.number` を manifest 内で
重複しない値にし、1 始まりの連番を使用することが推奨される。各
`Chapter.images` でも `ImageResource.index` を重複しない値にし、1 始まりの連番を
使用することが推奨される。

core は plugin が返した number/index を再採番、正規化、重複修正しない。出力
template は `%CHAPTER_NUMBER%` と `%IMAGE_INDEX%` にその値を四桁ゼロ埋めで展開する。
番号を重複させてテンプレートが同じ出力名を作る場合、最終的な扱いは
`output.existing_file` の collision policy に従う。採番の詳細は
[設定リファレンス](configuration.md#config-storage-layout) を参照する。

<a id="plugin-contexts"></a>

<a id="capability-contexts"></a>

## 権限を持つコンテキスト

次の表に示すマッピングは、すべて読取り専用で変更できないスナップショットです。プラグインはコンテキストを変更せず、新しいDTOを返してください。

| コンテキストのプロパティ | 型 | 利用可能な値・権限 |
| --- | --- | --- |
| `PluginExecutionContext.config` | `Mapping[str, object]` | 選択したサイトプラグインの実効的な固有設定 |
| `.app_settings` | `Mapping[str, object]` | 秘密情報を除いたアプリ設定。通信ヘッダー・プロキシ、セキュリティポリシー、通知、資格情報、他のプラグイン設定は含みません。 |
| `.manifest` | `Mapping[str, object]` | 選択したプラグインのmanifestのスナップショット |
| `.plugin_manifest` | `Mapping[str, object]` | 既存`.manifest`と同じパッケージ情報の別名 |
| `.plugin_data` | `PluginDataView` | 対象作品・章・画像の構造化データ。下記の階層別ビューを参照 |
| `.catalog` | `Mapping[str, object] | None` | 選択したプラグインのカタログのpin。pinなし・組込みの場合は`None`。 |
| `AuthContext.credentials`（認証フック専用） | `SecretProvider` | `get(name: str) -> str`。参照の未構成・未登録は`SecretNotFoundError`、鍵欠損・破損などの保管庫障害は`VaultError`。読取り専用。[登録方法](credential-vault.md#登録一覧削除)。 |
| `.requests` | `RequestPort` | `await execute(RequestSpec) -> RequestResponse`。提供する通信権限はこれだけです。 |
| `.auth` | `AuthPort` | `await ensure_ready(check=False)` で必要な初期化・更新、`check=True` で追加確認も要求する。`invalidate(response)` は同一operationの現在世代だけを無効化する。同期の`snapshot()`は通信せず現在の認証結果を返す。 |
| `.endpoints` | `Mapping[str, Endpoint]` | 宣言済み接続先の読取り専用mapping。`.request(path, **kwargs)` で `RequestSpec` を構築する。`operation` は自動的に用意する。 |
| `.get_cookies(*, domain=None, path=None)` | `dict` | 共有Cookie jarの現在値を同期取得する。domain/pathは保存属性との完全一致。返却階層は下記を参照。 |
| `PluginFormatContext.plugin_id`, `.plugin_kind`, `.operation_url` | `str` | 出力書式値を提供しているプラグインの識別情報と操作URL。マッピングは画像・章・成果物ではなく、操作中に変わらないこのコンテキストだけに依存します。 |
| `.config`, `.app_settings`, `.manifest`, `.catalog` | 上記と同じマッピング型 | 出力書式値の提供元プラグインの設定、秘密情報を除いたアプリ設定、manifest・カタログのスナップショット。要求・秘密情報・ファイルシステムの権限はありません。 |
| `TransformContext.image_id` | `str | None` | 元の`ImageResource.image_id` |
| `.index` | `int` | 元の画像のindex |
| `.image_metadata` | `Mapping[str, str]` | 元の`ImageResource.metadata`にある、不変かつ非秘密の検査時メタデータ |
| `.plugin_data` | `PluginDataView` | サイト変換・プロセッサー共通の作品・章・画像の不変データ。追加許可なしで共有 |
| `.transport_metadata` | `ImageTransportMetadata | None` | 画像取得成功時の、変換専用のスナップショット。サイト側の変換には生の値を渡します。プロセッサーには、`image_processors.transport_metadata_access`で選択サイトのIDを明示的に許可した場合だけ生の値を渡し、それ以外は`is_redacted=True`の同じ型のスナップショットを渡します。 |
| `.config`, `.app_settings`, `.plugin_manifest`, `.catalog` | 上記と同じマッピング型 | 現在のプラグインの、プロセッサー・サイト変換用メタデータ |
| `.site_manifest`, `.site_catalog` | `Mapping[str, object] | None` | 選択したサイトのメタデータ。別途サイトのメタデータがない場合はnullを許可します。 |
| `.manifest` | `DownloadManifest` | 検査済みの操作manifest |
| `.chapter` | `Chapter` | 対象画像を含む章 |

`TransformContext`には、要求の送信機能も秘密情報の提供元もありません。通信や資格情報を必要とする処理は、プロセッサーの契約の範囲外です。サイト側の要求段階で実装してください。`transport_metadata`は通信権限ではなく、画像取得成功時の限定的なスナップショットです。生のURLクエリ、ヘッダー・Cookieの値、`ImageFetchRequest.plugin_data`を、成果物・結果・イベント・ログ・CLIのJSONへ自動的にコピーすることはありません。プロセッサーに生の値を渡す場合は、利用者がプロセッサーとサイトの組合せを永続設定で明示的に許可します。

`output_format_values()`は任意の同期フックです。本体は、選択したサイトと有効なプロセッサーチェーンを構成した後で一度だけ呼びます。返されたマッピングを不変にし、その操作中のすべての出力名に使います。`PluginFormatContext`と、それが公開するすべてのマッピングも不変です。フックはI/Oを行わず、変化する時刻、画像、成果物、`DownloadManifest`、章の状態に依存しないでください。例えば`com.example.grayscale`が`{"FILTER_NAME": "_grayscale"}`を返すと、本体は`%PLUGIN[com.example.grayscale:FILTER_NAME]%`という名前空間付きのトークンとして扱います。値は秘密情報を含まない出力用テキストです。フック・選択プラグイン・キーの欠落はエラーではありません。対応するトークンは文字列のまま残し、その後にパス構成要素の安全化を適用します。例外、マッピング以外の戻り値、文字列以外の値、`[A-Z][A-Z0-9_]{0,63}`に合わないキーは`PluginError`です。将来のプラグイン種別では、その操作の構成処理が出力書式値の提供元として明示的に登録した場合だけ、この仕組みに参加できます。

<a id="plugin-authentication"></a>

### 認証フローと通信権限

認証セッションはoperationごとに一つ。最初の認証対象要求前に `initialize()` を実行し、資格情報は同期・通信なしの `apply()` で付与する。接続先・確認方針はコアが解決し、通常のページ・API・画像要求にも適用する。`authentication` / `endpoints` は省略でき、フローがあればoperation開始URLのoriginを認証対象として補う。追加ホストと確認頻度は[共通設定](configuration.md#config-plugin-connections)で宣言する。検査でも認証準備は実行され得るが画像本体は送信しない。

| `AuthFlow` のメソッド | 責務と既定実装 |
| --- | --- |
| `async initialize(auth_context) -> AuthLease | None` | 通信なしの既存状態の準備。既定はNone。 |
| `apply(request) -> RequestSpec` | 準備済み資格情報を同期で付与する。通信不可。既定は要求をそのまま返す。origin・authモードは変更不可。 |
| `classify_response(request, response) -> AuthDecision` | 通信なしで応答を分類する。既定は401がAUTH_FAILURE、403がUNKNOWN、その他はNOT_AUTH_FAILURE。 |
| `async verify(auth_context) -> AuthVerification` | 必要なら追加通信で状態確認する。既定はUNKNOWN。設定で確認を有効にするサイトは実装が必要。 |
| `async refresh(auth_context) -> AuthLease` | 再ログイン・token更新を行う。要求ではなくleaseを返す。既定は更新未対応の `AuthenticationError`。 |

`AuthContext` は固有の `config`、`credentials`、`endpoints`、認証用の `requests` を持つ。認証通信は引数の `auth_context.requests` を使い、通常の `PluginExecutionContext.requests` / `.auth` へ再入すると、ロック待ちの前に `AuthReentryError` となる。専用の入口は共有のHTTPクライアント・Cookie jar・プール・タイムアウト・通信制限・transport再試行を使うが、自動apply・応答分類・認証確認・認証更新は行わない。HTTPエラー応答も本文付きで返すため、フロー側で必要な成功判定を行う。

認証用通信の送信先はoperationの既定originを含む宣言済みoriginに限り、リダイレクト先も制限する。`AuthMode.NONE` でもこの制限は外れない。cross-origin redirectでは通常の非認証経路と同じヘッダー除去・本文転送制限を使う。Bearer等が必要なら認証フック側で明示し、Cookieは共有jarから通常どおり送信する。[Cookieログインの更新経路](../how-to/authentication-migration.md#cookie-session-refresh)を参照する。

`AuthLease` の期限はコアが単調時計で管理し、期限不明なら `expires_in_seconds=None` とする。`verify()` がVALIDでleaseを省略した場合は既存期限を維持する。keyword-onlyの`public_data: Mapping[str, object] | None = None`には非秘密の認証結果を返せる。構造化データと同じ検証・不変化を行う。確認時刻と資格情報の世代は接続先ごとに分けず、operationで共有する。`verify_before_request` は要求の認証準備時に作用し、低層transport内部の再試行・redirect各hopでは追加実行しない。

<a id="auth-snapshot"></a>

### 認証スナップショット

`AuthPort.snapshot() -> AuthSnapshot`は同期・通信なしの状態参照であり、初期化・検証・更新を実行しない。
`PluginExecutionContext.auth`だけで利用でき、`TransformContext`には公開しない。
現在のサーバー状態を確認するには先に`await context.auth.ensure_ready(check=True)`を呼ぶ。

| フィールド | 意味 |
| --- | --- |
| `flow_configured` | 認証フローが設定されているか |
| `credentials_ready` | 初期化済みで、無効化・期限更新が必要な状態・失敗・終了により利用不能でないか。認証不要の場合はFalse |
| `last_verified_status` | 現在世代で最後に`verify()`が返した`AuthStatus`。未確認・再認証後はUNKNOWN |
| `generation` | コア管理の認証世代。初期化前は0、初期化・再認証成功ごとに進む |
| `remaining_seconds` | 単調時計から計算した残り秒数。期限不明はNone、超過は0。更新猶予内は正の残り時間でもreadyはFalse |
| `public_data` | 利用可能な認証結果の読取り専用mapping。利用不能時は空 |

初期化・再認証成功では期限と公開情報をまとめて更新し、`public_data=None`なら空にする。
初期化成功は追加検証の成功を意味しない。VALIDな検証がleaseを返さなければ期限・公開情報を維持する。
leaseがあると期限を更新し、公開情報はNoneなら維持、mappingなら全置換、空mappingなら消去する。
無効化・期限更新が必要な状態・失敗・終了では公開ビューを空にする。古い世代の応答による無効化は無視する。
返したスナップショットは後から変化せず、認証情報は操作をまたいで永続化しない。
公開情報も非秘密データとし、変換で必要なら要求時の既存の受け渡し経路に明示的に載せる。
[モック認証サンプル](../../../examples/plugin-v3-auth-snapshot/README.md)を参照する。

HTTP 401と403の扱いはプラグインが上書きできる。応答分類は `AUTH_FAILURE`、`NOT_AUTH_FAILURE`、`UNKNOWN`。既定の401は認証失敗、403はUNKNOWN、その他は認証更新対象外で、プラグインが上書きできる。UNKNOWNでは `verify()` により追加確認し、INVALIDなら更新、VALIDなら通常処理、不明なら `AuthStateUnknownError`。要求は認証準備、apply、通信、分類、必要なら更新・再試行、その後HTTP status `>=400`なら最大一回の `recover_image_request` の順。認証再試行は `network.auth_refresh_attempts` 回まで。非冪等要求の再送には `retry_non_idempotent=True` が必要。フローがなければ401/403も通常のHTTPエラーとなる。

NOT_AUTH_FAILUREは認証済みの証明ではなく、その応答を認証更新の根拠にしないという分類である。UNKNOWNでは間隔キャッシュだけを理由に確認を省略しない。明示確認には `await context.auth.ensure_ready(check=True)` を使う。後段の解析で認証切れが分かった場合は `context.auth.invalidate(response)` を呼び、次の認証対象要求前に更新させる。古い世代の無効化は無視し、別operation・receiptなしの応答は `AuthScopeError` とする。

### 接続先からの要求構築

`context.endpoints["api"].request("/items", **kwargs)` は `Endpoint.origin` とパスから `RequestSpec` を構築する同期処理で、通信は行わない。パスは単一の `/` で始め、絶対URL・別host指定・バックスラッシュを拒否する。未宣言の名前はKeyErrorになる。`inspect()`、`create_image_request()`、`recover_image_request()` で利用でき、認証フックにも `AuthContext.endpoints` として同じ接続先を渡す。

要求を返す画像フックでは画像本体のURLを構築する。JSON一覧・署名APIの要求なら `context.requests.execute()` に渡して解析し、画像本体の要求を返す。絶対URLで直接構築した要求も同じoriginの認証方針を通し、接続先の名前による別セッションやURLの自動書換えはない。[実装例](../how-to/dynamic-urls-and-auth.md#endpoint-image-requests)を参照する。

invoker は manifest、chapter/image index、plugin-returned `ImageResource.url` と `ImageArtifact.source_url` の **空でない文字列のlocator**、`ImageResource.original_filename` の非空・path separator なし string、`ImageResource.metadata` と `ImageFetchRequest.plugin_data` の string mapping、`RequestSpec.url` と referer の absolute HTTP(S) **構文**、hook return class、nested DTO、cleanup return を検証する。`ImageResource` constructor 自体は URL を検査しない。locator は plugin が `create_image_request` で実 request を組み立てるのに十分に安定していなければならない。`image_id`、image metadata、manifest metadata、`original_filename` は inspection-time の非秘密値だけにし、token、cookie、署名 URL、鍵などを含めてはならない。`ImageFetchRequest.plugin_data` は request-time の transform 専用値であり、必要最小限にして artifact/result/event/log へ自分でコピーしてはならない。plugin は任意の同期`image_save_options`フックから保存時の最低条件を返せる。core は locator の意味を解釈せず、`RequestSpec(url=image.url)` が HTTP(S) でなければ fetch 前に失敗する。予期しない hook exception と contract violation は plugin ID と hook 名を持つ `PluginError` に変換し、`asyncio.CancelledError` は再送出する。core fetch/process/save failure を plugin 内で握りつぶしてはならない。

```python
async def create_image_request(self, image, context):
    signed = await context.requests.execute(RequestSpec(f"https://api.example.test/sign/{image.image_id}"))
    return ImageFetchRequest(
        RequestSpec(signed.headers["x-image-url"]),
        {"variant": image.metadata["variant"]},
    )
```

### 変換後の画像と保存形式

`ImageResource`と`ImageArtifact`は保存オプションを持たない。`ImageArtifact.content_type`は含まれる実データの形式を宣言する。CLIの`--image-format`があれば最優先し、なければ設定の`output.image_format`を使う。設定も`null`なら最終Artifactの形式を維持する。設定の`ORIGINAL`も最終バイト列を維持する指定となる。コアのエンコードは全プロセッサーの後、必要な場合だけ最大一度行う。

サイト・画像プロセッサーとも、次の任意フックを実装できる。

```python
def image_save_options(self, artifact: ImageArtifact, context: TransformContext) -> ImageSaveOptions | None:
    return ImageSaveOptions(min_width=1920, min_height=1080, quality=90, lossless=True)
```

全フックに同じ最終Artifactを渡し、同期変換と同じExecutorで実行する。各Contextの設定・metadata許可は当該プラグインのものを使用する。フックは通信を行わず、同一操作中は安定した条件を返す。成功画像の再試行時再利用では再実行しない。検査操作では呼び出さない。

寸法・品質は最大の下限、ロスレスはTrue優先で集約する。その他の明示設定はサイト→プロセッサー順で項目ごとに後勝ちとし、空の指定は最低条件を解除しない。CLI品質はこの下限を下げ、ロスレスも解除できる。未達はログへ記録して保存を続ける。型・範囲不正、async実装、awaitable返却は契約違反となる。

[保存条件の詳細](configuration.md#image-save-format)、[移行手順](../maintenance/image-save-options-migration.md)を参照する。

### Cookieの同期取得

新形式では、`auth_use: deny`またはask拒否時に`get_cookies()`は空辞書を返す。これはjarへの参照制御であり、受信応答の`set_cookies()`・`set_cookie_headers`・`headers`からSet-Cookieを読む経路は維持する。Cookieの自動送信・AuthFlowによる認証付与もauth_useで制御する。[権限とCookieの境界](../how-to/plugin-configuration.md#cookie参照の境界)を参照する。

`PluginExecutionContext.get_cookies(*, domain: str | None = None, path: str | None = None)` は、
指定なしでは `{domain: {path: {name: value}}}`、domainのみでは `{path: {name: value}}`、
pathのみでは `{domain: {name: value}}`、両方では `{name: value}` を返す。overloadで各返却型を定義する。
一致条件は保存文字列との完全一致で、`example.com` と `.example.com`、`/` と `/images` は別扱い。
該当なしは空辞書。全階層がコピーされ、変更してもjarは変わらない。
有効期限切れは除き、Secure/HttpOnlyを含める。値がNoneの場合は空文字列になる。
送信先への適用判定・通信・永続化は行わず、jarにない `RequestSpec.cookies` や手動Cookieヘッダーは含めない。

呼出時点の共有jarを参照するため、受信したSet-Cookieの適用後の値を取得できる。
リダイレクト途中、再試行、認証更新、他の並行通信による更新も含み、直前の自分の要求専用の履歴ではない。
`TransformContext` と `PluginFormatContext` にはこの取得機能を追加しない。

Cookieの受信とjarの更新はHTTPクライアントが行う。認証用の `AuthContext.requests` も同じ選択セッションのjarを使う。後続要求への送信にはauth_useとorigin範囲の許可が必要で、永続保存はsession.persistenceに従う。`get_cookies()` / `set_cookies()` の呼出しや手動コピーは更新のために不要で、応答がHTTP成功でもログイン成功を保証するものではない。`AuthLease()` はコアの認証世代・期限のための戻り値で、Cookie保存を行わない。[CSRFサンプルの説明](../how-to/authentication-migration.md#cookie-session-refresh)を参照する。

手動で構築する `PluginExecutionContext` は位置引数のsecretsを削除し、任意のkeyword-only引数
`cookie_provider: CookieProvider | None = None` を追加する。
`CookieProvider.get_cookie_snapshot() -> dict[str, dict[str, dict[str, str]]]` は有効なCookieのコピーを返す。
未注入時の `get_cookies()` は `UnsupportedSiteFeatureError`。本体と開発ツールはproviderを注入する。

`RequestResponse.set_cookies() -> dict[str, str]` は最終応答自身のSet-Cookieだけを同期解析する。
途中の応答は含めず、各ヘッダーを個別にSimpleCookieで解析し、カンマで分割しない。
同名は後のヘッダーが優先し、属性は返さない。削除指定も記載値を返すのでjarの現在値とは異なり得る。
不正なヘッダーは無視し、該当なしは空辞書。jarは変更しない。
keyword-onlyの `set_cookie_headers: tuple[str, ...] | None = None` に個別のヘッダーを保持し、reprには出さない。
手動構築時に未指定なら既存headersのSet-Cookieを単一ヘッダーとして扱うが、結合済みの複数ヘッダーの復元は保証しない。
新APIを使うpluginは対応する本体版を必要とする。API version 3と永続化形式は維持する。
取得した秘密値をmanifest/画像metadata、成果物、公開結果、ログへコピーしないこと。

```python
response = await context.requests.execute(RequestSpec("https://example.test/login"))
received = response.set_cookies()
current = context.get_cookies(domain="example.test", path="/")
session = current.get("session")
all_cookies = context.get_cookies()  # domain -> path -> name -> value
```

<a id="plugin-hook-errors"></a>

<a id="hook-exception-and-result-matrix"></a>

## フックの例外と結果の対応表

フック呼出し側は、例外の種類に応じて扱いを分けます。以下の「公開アプリケーションエラー」は、プラグインが意図的に送出する`ImageDownloaderError`の派生クラスを指します。これは原則そのまま伝播します。ただし、`cleanup_after_use`の例外は常に`PluginError`として報告します。通常の`Exception`は、プラグインIDとフック名を持つ`PluginError`で包みます。`asyncio.CancelledError`は変換せず再送出し、呼出し元までキャンセルを伝えます。

| フックのグループ | 成功時に許可する戻り値 | 作者側の検証・エラー | 呼出し結果と操作への影響 |
| --- | --- | --- | --- |
| `validate_config`, `matches` | 順に`None`, `bool` | `validate_config`では不正な固有設定に`ValueError`を使います。選択フックは通信・秘密情報・ファイルシステムを使いません。 | 不正な戻り値・通常の例外は`PluginError`になります。検証・選択の失敗は、単なる不一致として無視せず、操作または診断の失敗として扱います。 |
| `inspect`, `check_updates` | 完全な`DownloadManifest`、完全な`UpdateSnapshot` | ページの一部や部分差分は返しません。画像・取得元のlocatorは空でない値、要求・更新URLはHTTP(S)にします。 | 不正な戻り値・通常の例外は`PluginError`になり、その操作の結果は返しません。 |
| `auth_flow`, `initialize`, `apply`, `classify_response`, `verify`, `refresh` | `AuthFlow|None`, `AuthLease`, `RequestSpec`, `AuthDecision`, `AuthVerification`, `AuthLease` | secret欠落は `SecretNotFoundError`、認証拒否は `AuthenticationError`、確認不能は `AuthStateUnknownError`。 | 不正な戻り値・通常の例外は `PluginError`。 |
| `create_image_request`, `recover_image_request` | `RequestSpec|ImageFetchRequest`, `RequestSpec|ImageFetchRequest|None` | 有効な絶対HTTP(S) URLを持つ要求DTOを返します。プラグインデータは不変の文字列マッピングです。 | 不正な戻り値・通常の例外は`PluginError`になります。要求・認証・ステータスの失敗はライフサイクルの規則に従い、通常の継続が適用される場合だけ画像単位の取得結果になり得ます。 |
| `transform_image`, プロセッサーの`transform` | `ImageArtifact` | 有効なバイト列・コンテンツ種別・取得元locatorを維持します。プロセッサーには秘密情報・通信のコンテキストがありません。 | 不正な戻り値・通常の例外は`PluginError`になります。通常の画像加工失敗は`continue_on_image_error=true`の場合に画像結果へ記録できます。`PluginError`は操作全体の失敗です。 |
| `output_format_values` | `Mapping[str, str]` | 任意の同期フック。キーが`^[A-Z][A-Z0-9_]{0,63}$`に合う、安定した非秘密のマッピングを返します。未実装なら空のマッピングです。 | 不正な戻り値・通常の例外は`PluginError`になります。値は検査前に収集し、操作全体で再利用します。 |
| `cleanup_after_use` | `None`、またはawait後に`None` | 選択したサイト・設定済みプロセッサーを実行時に使い終えた後の、任意の後始末です。属性がある場合は呼出し可能でなければなりません。完了後は同じインスタンスのプラグインフックを再度呼びません。一時的な選択用インスタンス、`aclose`、`close`、`aclose_operation`、`close_operation`は対象外です。 | 通常終了時の例外・不正な戻り値は`PluginError`です。既存の操作失敗・キャンセルは置き換えず、診断に残します。プロセッサーの構築が途中で失敗した場合も実行します。 |

結果の境界は[実行ライフサイクル](../explanation/execution-lifecycle.md#result-boundary)で定義します。呼出し元は、画像単位の失敗を`ImageOutcome.failure`から確認します。すべてを一つにまとめたプラグイン例外を捕捉する形ではありません。

<a id="cleanup-after-runtime-use"></a>

## 実行時利用後の後始末

`cleanup_after_use()`は、実行時に一つのインスタンスを使い終えた後の後始末用フックです。オブジェクト自体のclose・破棄を行うフックではありません。サイトプラグインは選択したインスタンスにだけ`download()`・`inspect()`・`check_updates()`などの操作終了時、プロセッサーは設定したインスタンスにダウンロード終了時に呼びます。プロセッサーの後始末をサイトより先に行います。通常終了時の失敗は`PluginError`、すでに操作失敗・キャンセルがある場合は主原因を維持し、診断に残します。

```python
class GalleryPlugin:
    async def cleanup_after_use(self) -> None:
        await self._temporary_session.aclose()


class WatermarkProcessor:
    def cleanup_after_use(self) -> None:
        self._scratch_paths.clear()
```

この hook が終わった後、runtime はその instance の plugin hook を再び呼ばない。ただし、Python object の破棄や外部コードによる呼出しを禁止するものではない。selection 用だけの temporary matcher instance には hook を呼ばないため、constructor と `matches()` は cleanup が必要な外部 resource を確保してはならない。以前の `aclose()`、`close()`、`aclose_operation()`、`close_operation()` は cleanup hook として呼ばれない。既存 plugin は `cleanup_after_use()` へ移行する。

<a id="examples"></a>

## 実装例

<a id="plugin-examples"></a>

| 用途 | ソース |
| --- | --- |
| 相対画像URL・Referer | [汎用CSSセレクター](../../../plugin-sources/generic-css-selector/plugin.py) |
| HTMLのOrigin・Referer | [公開ギャラリー](../../../plugin-sources/public-gallery/public_gallery.py) |
| カーソルによるページ分割とトークン | [カーソル方式のAPIギャラリー](../../../plugin-sources/cursor-api-gallery/cursor_api_gallery.py) |
| CSRFログイン | [CSRFログイン対応ギャラリー](../../../plugin-sources/csrf-login-gallery/csrf_login_gallery.py) |
| OAuthの認証更新 | [OAuthメディアAPI](../../../plugin-sources/oauth-media-api/oauth_media_api.py) |
| ユーザー名・パスワードの秘密情報 | [CSRFログイン対応ギャラリー](../../../plugin-sources/csrf-login-gallery/csrf_login_gallery.py) |
| 署名付きURLの再発行 | [署名付きCDNギャラリー](../../../plugin-sources/signed-cdn-gallery/signed_cdn_gallery.py) |
| 更新一覧の提供 | [章別カタログ](../../../plugin-sources/chaptered-catalog/chaptered_catalog.py) |
| プロセッサーの契約 | [加工履歴プロセッサー](../../../plugin-sources/artifact-history-processor/artifact_history_processor.py) |
| Pillowでの縮小 | [リサイズプロセッサー](../../../plugin-sources/resize-processor/resize_processor.py) |
| 要求・サイト変換での画像メタデータと、許可したプロセッサーへの受渡し | [メタデータ連携の組合せ](../../../examples/plugin-v3-metadata-bridge/README.md) |
| 全8段階の追加ファイル・必須データ連携・cleanup | [追加ファイルパッケージ](../../../examples/plugin-v3-additional-files/README.md) |
| 保管庫認証・追加origin・保存指定・設定付き選択・短命URL・workflow | [ローカル機能ラボ](../../../examples/plugin-v3-feature-lab/README.md) |
| Cookie認証のプラグインと、実ブラウザ確認の分離 | [Cookie認証例](../../../examples/plugin-v3-feature-lab/cookie-gallery/plugin.py)、[隔離環境の手動試験](../../../manual-tests/browser-cookies/README.md) |

HTTP(S) 以外、SSE/WebSocket、JavaScript/DOM/headless browser、CAPTCHA、interactive MFA/WebAuthn、multipart/streaming body は contract 外である。必要な site は `UnsupportedSiteFeatureError` または明示的な plugin/authentication error で失敗させる。

<a id="synchronous-image-transforms"></a>

## 同期変換と移行

サイトの `transform_image` とprocessorの `transform` は、`ImageArtifact` を直接返す同期フックである。
`async def` は読み込み時に `PluginError` とし、同期関数からcoroutineやFuture等のawaitableを返しても
実行時に `PluginError` とする。コアによる自動awaitや非同期版へのフォールバックはない。
`transform_image_async` 等の非同期変換フックは現行APIに存在せず、追加の採否は保留である。

変換はサービス所有の専用ワーカースレッドで実行する。コアはワーカー用のasyncioイベントループを
用意しないため、変換内で直接 `await` は書けず、`asyncio.get_running_loop()` や `create_task()` が
利用できるとも仮定してはならない。呼び出し側がコア経由で変換をawaitできることと、
プラグインの変換内部でawaitできることは別である。

HTTP・認証・秘密情報の取得は既存のinspect/request/authフックで行う。非秘密な補助情報は
各DTOの`plugin_data`（`context.plugin_data`）、既存の文字列データは`ImageResource.metadata`、
要求時に得た変換専用の値は `ImageFetchRequest.plugin_data` で渡す。
`TransformContext` はnetwork/secret capabilityを持たず、別フックのcontextやraw HTTP clientを
変換へ持ち込んでこの境界を迂回してはならない。

非同期専用ライブラリを変換内部で使う場合の `asyncio.run()` は、プラグインが所有するアダプターであり、
コアが非同期フックをサポートすることを意味しない。処理と非同期リソースをその呼び出し内で完結させ、
別のループに属するTask/Future/client等を共有しない。ループの所有・終了、例外、待機の上限は
プラグイン側で管理する。`wait()` 等の同期ヘルパーに包んでもこれらの制約は変わらない。

同じインスタンスへ複数スレッドから並行して呼ばれるため、画像・バッファは呼び出しごとのローカル値とし、
共有可変状態はスレッド間で保護する。`asyncio.Lock` はスレッド間の排他には使わない。
変換から戻った後にstateを書き換える未回収のtaskや独自スレッドを残してはならない。
既定のプロセス内実行では、実行中の変換は呼び出し側のキャンセル後も終了まで回収してからcleanupする。
通常CLIの監視付き実行では、強制回収時に対象URLの実行プロセスと変換スレッドをまとめて終了できる。
詳細は[監視付きプラグイン実行](runtime-behavior.md#supervised-plugin-execution)を参照する。
詳細と移行手順は[同期画像変換への移行](../maintenance/synchronous-image-transforms.md)を参照する。

<a id="structured-plugin-data"></a>

## 構造化データと統一参照ビュー

`DownloadManifest`・`Chapter`・`ImageResource`はkeyword-onlyの
`plugin_data: Mapping[str, object]`を持ち、既定値は空mapping。
非秘密のJSON相当データとして、文字列キー、文字列・数値・真偽値・null・配列・入れ子mappingを受け付ける。
DTO作成時にコピーして再帰的に不変化し、配列はtupleになる。
bytes・任意のPythonオブジェクト・循環参照・非有限数・非文字列キーは拒否する。
型違反はTypeError、循環・非有限数はValueErrorで、フック内の構築失敗は通常のPluginError経路に従う。

`PluginDataView(work, chapter, image)`の三つのmappingはそれぞれ上記DTOのデータを表す。
階層間の自動マージや優先順位はない。公開コンストラクターはコピー・不変化し、
`PluginDataView.from_resources(manifest=None, chapter=None, image=None)`は検証済みDTOの不変データを共有する。
コアの画像ごとのビュー構築は深いコピーを行わない。

画像要求・回復、サイト変換・プロセッサーには対象画像に対応する三階層を渡す。
追加ファイルフックと受信・保存コールバックにも対象の階層を渡す。
作品・章・画像が未確定の階層は空。inspect開始前・更新確認は空ビューとなる。
BEFORE_MANIFESTの受信は空、manifest確定後の各章への保存コールバックは対象作品・章を持つ。
呼び出しごとにコンテキストを用意し、並行する画像で共有コンテキストを書き換えない。
非秘密データとしてプロセッサーへ共有し、新しい許可設定は追加しない。

既存`metadata`は文字列mappingとして維持し、自動移動しない。
`ImageFetchRequest.plugin_data`の文字列mappingと`transport_metadata`の公開制御も維持する。
詳細inspect JSONのallでは非空の`plugin_data`だけ各階層に含める。
ログの要約・項目選択・保存モード・長さ制限は変更せず、ログ削減を保証しない。
操作をまたぐストアは提供しない。

公開定数`PLUGIN_API_FEATURES`は`structured_plugin_data`・`auth_snapshot`を含むfrozenset。
新機能を使うプラグインはvalidate_configなど通信前の段階で対応を確認する。
既存プラグインの一斉移行や非推奨警告は行わない。
配置表・新旧コード例・配布順序は[移行ガイド](../how-to/structured-data-and-auth-snapshot-migration.md)を参照する。

サイトの選択、ログイン許可、コマンド単位の非保存は[サイト別認証アクセス](../how-to/auth-access-and-ephemeral-sessions.md)を参照してください。`AuthPort.request_login(reason: str) -> bool`は許可・成功でTrue、拒否でFalseを返します。
