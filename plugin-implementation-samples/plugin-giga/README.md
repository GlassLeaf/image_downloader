# Giga サンプルで画像通知と追加ファイルを併用する

`GigaPlugin` は章の準備時に `additional_files` でエピソードの `info.json` を提供します。
次の例はその処理を継承し、章の準備と画像の保存・スキップを記録します。
署名済みパッケージから派生版を配布する際は、派生版の入口を指定して署名してください。

```python
from image_downloader import DownloadHook, DownloadHookPoint
from plugin import GigaPlugin


class ObservedEpisode(GigaPlugin):
    def download_hooks(self, context):
        return (
            DownloadHook(DownloadHookPoint.CHAPTER_READY, notify=True, additional_files=True),
            DownloadHook(DownloadHookPoint.AFTER_IMAGE_SAVE, notify=True),
        )

    async def on_download_event(self, event, context):
        if event.point == DownloadHookPoint.AFTER_IMAGE_SAVE:
            redirected = event.request_url != event.response_url
            print(event.chapter_number, event.image_index, event.status, "redirected", redirected)
        else:
            print(event.chapter_number, event.point)
```

画像の元の識別子は `event.image_url`、取得に成功した試行の転送前の URL は `event.request_url`、
最終 URL は `event.response_url` で参照できます。例では署名付き URL がログに残らないよう転送の有無を表示します。

`CHAPTER_READY` は追加ファイル処理後に届きます。保存の成否は既存の
`additional_file_saved` で確認できます。通知の例外は画像や追加ファイルの成否に影響しません。

[通知の契約と通知だけを使う例](../../docs/v3/reference/plugin-hooks.md) を参照してください。
ローカルの模擬レスポンスを使った比較は
`python -m pytest tests/v3/plugins/test_sample_plugin_giga.py` で実行できます。
