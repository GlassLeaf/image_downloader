<a id="testing-and-documentation-contracts"></a>

# テストと文書の契約

<a id="testing-config-cli"></a>
<a id="testing-package-trust"></a>
<a id="testing-migration"></a>
<a id="testing-runtime-library"></a>
<a id="testing-release"></a>

v3のテストは、設定値の受理、CLIの振り分け・JSON・秘匿化、プラグインパッケージの信頼、ライフサイクル・認証・回復、通信・永続化の安全性、結果・例外の挙動、ソース形式の画像処理プラグインの例を確認します。

文書の契約テストでは、さらに次を確認します。

- ファサードの`__all__`と公開API一覧の順序。
- [公開シグネチャ一覧](../reference/api-signatures.md)の`api-contract`マーカー、引数の名前・種類・既定値、コルーチンかどうか、DTO・Pydanticのフィールド名、列挙値・リテラル値、`ERROR_CATALOG`。
- パーサーによるオプションの受理・効果・無効指定・拒否、およびJSONの構造。
- 旧資料と現行資料の記述ID、移管先マーカー、元資料のスナップショットにある根拠、`superseded`とした理由。
- 現行ドキュメント内のリンクを再帰的に検査。アーカイブは現行仕様の参照先に含めない。

Pydanticから継承したAPIと非公開名は、独自の安定メソッド一覧から除外します。公開挙動を変更する場合は、実装、正本の参照資料、契約マーカー、挙動テストを同時に更新してください。

<a id="review-assumptions"></a>

## レビュー指摘への反証と変更時の確認

[2026-12-20 の再評価](../../investigations/ai-review-followup-2026-12-20/README.md)の第7.2節・第7.3節にある3件を扱う。判断の前提を変更した場合は、[引き継ぎ書](handover.md)の評価と残課題も見直す。

<a id="review-event-errors"></a>

### イベント受信者の例外が取得失敗を隠すか

[DownloadExecutor.execute](../../../src/image_downloader/application/download_executor.py#L170) は失敗を記録してから元の例外を再送出する。[失敗通知](../../../src/image_downloader/application/download_executor.py#L321) がこの流れを維持できるのは、[EventBus._emit_safe](../../../src/image_downloader/observability/events.py#L125) が同期呼出しと戻り値の await を受信者ごとに `try` で囲み、通常の `Exception` を診断に回して次の受信者へ進むため。診断ログの通常例外も [別途捕捉する](../../../src/image_downloader/observability/events.py#L183)。

この判断は受信者の通常例外に限る。`asyncio.CancelledError` や、受信者を呼ぶ前のペイロード整形はこの捕捉範囲に入らない。共通化の際に捕捉を `BaseException` まで広げるとキャンセルを抑止し得る。保存済み画像の結果登録を任意の受信者へ移すと、登録失敗まで診断だけで処理される。保存確定と結果登録を済ませ、ロックを解放してから通知する順序を保つ。[ログ配送の契約](../reference/logging.md#diagnostic-logging-api)・[保存確定の設計](architecture.md#architecture-and-non-stable-boundaries)

変更後は、先の受信者が失敗しても後続へ届き、診断に秘密値が露出しないこと、取得エラーの種類と通知回数が保たれること、キャンセル後も確定済みの保存結果が残ることを確認する。[受信者の隔離](../../../tests/v3/observability/test_notifications_v3.py#L219)・[取得失敗時のイベント](../../../tests/v3/observability/test_event_notification_contract.py#L137)・[保存結果の確定](../../../tests/v3/application/test_output_settlement.py)

<a id="review-workflow-progress"></a>

### 強制終了後に処理済み URL を追えるか

[既定で有効な逐次ログ](../../../src/image_downloader/configuration/models.py#L635) は、[URL の開始](../../../src/image_downloader/application/workflow.py#L356) と [終了・中断](../../../src/image_downloader/application/workflow.py#L414) を記録する。[追記処理](../../../src/image_downloader/storage/workflow_logging.py#L107) は JSONL とテキストに個別に書き込み、各回に `flush()` と `os.fsync()` を行う。[最終履歴の保存](../../../src/image_downloader/application/workflow_recording.py#L83) が間に合わなくても、書込み済みの進捗が調査に使える。

1. [ログの保存規則](../reference/logging.md#workflow-output-locations) に従い、同じ実行 ID のファイルを集める。予定は処理候補、`url_started` は着手を示す。`url_finished` には通常の失敗も含むため、結果と試行回数を確認する。`url_interrupted` は処理途中の中断を示す。開始しか残っていない URL の成否は未確定として扱う。原文 URL を含むため、共有前に認証情報や署名付きクエリを伏せる。
2. `workflow_log` で形式ごとの書込み状況、`history_saved` で履歴の保存状況を確認する。逐次ログを無効にした場合や dry-run では逐次記録を期待できない。片方の書込みに失敗しても他方と取得は継続する。強制終了・電源断では末尾や `run_finished` が欠け得る。`verify workflow` は履歴を参照するため、逐次ログだけで最終判定を復元できない。[終了記録の保証範囲](../reference/logging.md#workflow-interruption-records)・[履歴読取り](../../../src/image_downloader/commands/verify.py#L42)

書込みを一括化したり同期の間隔を延ばしたりすると、強制終了で失う範囲が広がる。変更時は各形式の片側障害、履歴だけの失敗、協調キャンセルを検査する。強制終了時の保証を広げる場合は、別プロセスを強制停止して残ったファイルを確認する。[逐次ログの片側障害](../../../tests/v3/application/test_workflow_logging.py#L186)・[履歴保存失敗](../../../tests/v3/application/test_workflow_logging.py#L269)・[中断と未着手](../../../tests/v3/application/test_workflow_logging.py#L287)

<a id="review-verify-status"></a>

### 確定エラーと判定不能が併存するときの終了コード

[CLI の判定規則](../reference/cli.md#保存済みログとworkflow成果物の検証) は判定不能（5）、確定エラー（1）、合格（0）の順に優先する。[ログ・workflow の集計](../../../src/image_downloader/commands/verify.py#L66) と [画像検証の判定](../../../src/image_downloader/application/artifact_verification.py#L189) の両方を確認する。画像検証で不一致を検出した後に検査予算を使い切り、未検査の画像が残った場合も5を返す。[画像検査の終了と再開](../reference/cli.md#保存画像の内容照合)

自動処理では `--json` の `execution.result` から、ログの `logs.summary.errors` と `logs.summary.indeterminate`、画像の `artifacts.summary.failed` と `artifacts.incomplete`・`artifacts.summary.unknown` を対象に応じて読む。台帳を読み取れない場合は [集計が空になる](../../../src/image_downloader/application/artifact_verification.py#L375) ため、件数がないときは `artifacts.status` と `artifacts.issues` を確認する。終了コードだけで確定エラーがゼロと判断すると、検出済みの不一致を見落とす。

次の表は `verify artifacts` で他の問題がない場合の例。絞り込みで全件を除外した場合と、台帳にないパスを明示した場合は、どちらも `artifacts.summary.no_matches` が1、`checked` が0になる。[対象0件とファイル指定の回帰テスト](../../../tests/v3/application/test_artifact_verification.py#L74)

| 検査条件・状態 | 終了コード | `execution.result.artifacts` の確認箇所 |
| --- | --- | --- |
| 絞り込みに一致する画像が0件 | 0 | `status=passed`、`summary.no_matches=1`。少なくとも1件の検査を要求する場合は対象の選択条件を見直す。 |
| 台帳にないパスを `--file` で指定 | 5 | `summary.unknown=1`、`issues` に `not_in_manifest` がある。 |
| 台帳に記録された画像がディスクから消失 | 1 | `summary.failed=1`、`issues` に `missing` がある。 |

内容の一致を確認するジョブでは、ハッシュ検査を指定し、`--changed-size` を外す。同じサイズの画像を読み飛ばした場合も `checked` に含まれる。合格時は `summary.passed` と期待件数を突き合わせる。[対象選択と集計](../../../src/image_downloader/application/artifact_verification.py#L310)・[同じサイズの置換とファイル指定](../../../tests/v3/application/test_artifact_verification.py#L61)

集計や再開処理を変えるときは、エラーだけなら1、判定不能と混在すれば5で双方の情報が残り、再開後も既知の失敗が集計に残ることを確認する。優先順位の変更は CLI の互換性に影響するため、仕様、テスト、移行案内を併せて更新する。[混在時の JSON と終了コード](../../../tests/v3/cli/test_verify_cli.py#L41)・[検査予算と再開](../../../tests/v3/application/test_artifact_verification.py#L90)

## 多環境CIの確認と検証記録

品質検査はUbuntu・Windows・macOSとPython 3.11〜3.14の12組合せです。各ジョブでpip check、Ruff、mypy、全体pytestとcoverage下限75%を確認します。配布smokeは3 OSのPython 3.11でbuildと通常モードのsmokeを実行し、依存解決も検証します。

品質検査のJUnitとcoverage XMLは`.runtime/ci/`へ出力し、失敗時にもCI成果物へ保存します。成果物名はOS・Python版・run attemptを含み、保存期間は14日です。対象は2つのXMLだけで、作業ディレクトリや配布物全体を保存しません。インストール等でpytest開始前に失敗した場合は、レポート未生成の警告を出し、元のジョブ失敗を保持します。

各ジョブの「Record checkout identity」にはhead SHA、checkout SHA、run ID・attemptをJSONで記録します。PR実行ではcheckoutがmerge commitになることがあるため、対象headと区別してください。最新変更に対応する品質検査12ジョブと配布smoke3ジョブのすべてがsuccessであることを確認し、ジョブ単位の未実行・キャンセル・スキップを成功として数えません。

pytestの`-ra`とJUnitでスキップ理由を確認します。OS条件・任意Mailpitによる件数差を許容し、環境間で同じ件数を要求しません。結果は[リファクタリングの進捗](refactoring-progress.md)とDraft PRに記録し、後から新しい変更をpushした場合は最新headのCIを確認します。

## Mailpitによるメール通知の実機テスト

`tests/v3/observability/test_mailpit_integration.py` は実SMTP送信と別プロセスのCLIを検証する。
通常のpytest実行ではスキップする。MailpitをSMTP `localhost:1025`、管理画面/API
`http://localhost:8025` で起動し、認証・TLSなしの状態で実行する。
メール通知だけを使うため、デスクトップ用の `notify` extra は不要。

```powershell
$previousMailpitOptIn = $env:IMAGE_DOWNLOADER_TEST_MAILPIT
try {
    $env:IMAGE_DOWNLOADER_TEST_MAILPIT = "1"
    python -m pytest tests/v3/observability/test_mailpit_integration.py -m mailpit -v -s
} finally {
    if ($null -eq $previousMailpitOptIn) {
        Remove-Item Env:IMAGE_DOWNLOADER_TEST_MAILPIT -ErrorAction SilentlyContinue
    } else {
        $env:IMAGE_DOWNLOADER_TEST_MAILPIT = $previousMailpitOptIn
    }
}
```

このリポジトリの既存検証環境を使う場合、`python` を
`.runtime/quality-venv/Scripts/python.exe` に置換する。
明示的に有効化した状態でSMTPまたはAPIへ接続できなければ、テストは失敗する。

12ケースで、日本語の件名・本文、正常保存、404と部分成功、不正画像のdecode失敗、
既存ファイル競合、複数失敗の集約と秘匿、通知無効・対象外・経路指定、SMTP 550拒否時の
主処理継続、ワークフロー再試行後の成功・失敗通知を確認する。
CLI終了コードは成功0、部分成功5、全件失敗1。全件失敗を5とする当初計画の期待値は、
既存CLI仕様に合わせて訂正した。HTTPの内部リトライは1試行、ワークフローは追加1回、待機0秒。
画像失敗を結果として返すワークフローは、保存0件でもURL単位のJSON状態が `partial` となる。
その場合も全体終了コードは1であり、テストは保存0件・失敗1件を明示的に確認する。

各ケースは一意の `.test` 宛先と一時設定・保存先を使用する。
テスト用HTTP/SMTPサーバーはループバックの空きポートで起動し、終了時に停止する。
Mailpit受信待ちは最大10秒、件数確認後も2秒間監視して重複を検出する。
既存メールの削除、Mailpit設定変更、メールrelease/転送は行わない。

実行レポートは `.runtime/mailpit/<UTC日時>-<実行ID>/` にケース別JSONとして保存する。
合否、検証項目、宛先、メールID・本文、CLI終了コード・JSON・診断ログを含む。
失敗したケースも記録する。APIから取得したテストメールは既読になる。
テストメールは残すため、管理画面でレポートの宛先を検索し、正常・部分成功・再試行後成功の
代表メールを確認できる。API仕様は [Mailpit API documentation](https://mailpit.axllent.org/docs/api-v1/) を参照する。
