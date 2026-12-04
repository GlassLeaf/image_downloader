# 設定付きmatchesへの移行

ベータAPI v3の選択契約を `matches(url, config, app_settings)` に統一しました。
`api_version` は `"3"` を維持しますが、以前の契約との互換性はありません。
URLだけを受け取る旧 `matches(url)` と、旧 `matches_with_config()` だけの実装はロード時に拒否します。
本体とプラグインのソースを同時に更新してください。

## ソースの変更

```python
from collections.abc import Mapping
from urllib.parse import urlsplit


def matches(
    self,
    url: str,
    config: Mapping[str, object],
    app_settings: Mapping[str, object],
) -> bool:
    hosts = config.get("supported_hosts", ())
    if not isinstance(hosts, (list, tuple)) or any(
        not isinstance(host, str) or not host for host in hosts
    ):
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme in {"http", "https"} and parsed.hostname in hosts
    except ValueError:
        return False
```

- 固定ホストのプラグインにも `config` と `app_settings` を追加します。使わない引数は無視できます。
- 旧 `matches_with_config()` の本体を新しい `matches()` に移し、旧フックとダミーの旧 `matches()` を削除します。
- 任意拡張の `ConfigurableSitePlugin` は削除しました。この型のimportと型注釈は `SitePlugin` に置き換えてください。
- 直接呼び出すテスト・ツールにも三つの引数を渡してください。判定時に旧形式へ再試行する処理はありません。
- 設定のマージ順は変わりません。判定には作者既定値・ユーザー設定・実行時上書きを反映した読み取り専用設定が渡されます。

`app_settings` は既存の読み取り専用アプリ設定ビューで、判定に利用できます。
ビューの範囲は既存の `output`、`media`、`download`、`network` で、networkのheadersとproxyは除去されます。
アプリ設定に依存する場合は、同じURLでも設定によって選択結果が変わることを考慮してください。
入力の変更、通信、秘密情報取得、ファイル操作、判定結果を後続処理へ伝えるためのインスタンス状態変更は行いません。
単一設定からホスト別の設定を選ぶ新しい仕組みは、この改訂には含めません。

## 設定検証と診断

呼び出し順は候補の `matches()`、選択、選択されたプラグインの `validate_config()` です。
判定には未検証の設定が届き得るため、判定に必要な項目の欠落・型不正は安全に `False` としてください。
無関係な設定の完全検証を `matches()` から呼ばないでください。
予期しない実装例外は隠さず、例外とbool以外の戻り値は従来どおり `PluginError` として扱います。

不正設定で `False` を返すと、そのプラグインの完全検証は行われず、設定に応じて汎用フォールバックが選ばれます。
期待したプラグインが選ばれない場合は、`doctor --host HOST --json` の選択結果と設定診断を確認してください。
設定検証は不正な固有設定に `ValueError` を返す既存の契約を維持します。

通常選択の診断は `matcher: "matches"` となり、以前の `"configured"` は出力しません。
汎用フォールバックの `"builtin"` と強制選択の `"forced"` は変わりません。
優先順位と競合、明示選択、強制選択の挙動も維持します。

## 開発・配布

生成・拡張するソースも新シグネチャを使います。`configured-host` は機能項目として残りますが、
別の任意フックは追加しません。生成される判定は、実行時の `config` を使います。
既存プロジェクトの手書きソースを自動変換する移行機能はありません。

署名付きプラグインはソース修正後、既存の署名ツールと元の鍵で再署名してください。
生成されたmanifestは直接編集しません。配布先ではプラグインの再インストールが必要です。
鍵の自動置換や実行環境の自動更新は行いません。

今回の同梱ソース更新では、元の鍵が不明だった `csrf-login-gallery`、`cursor-api-gallery`、
`oauth-media-api` は、利用者の承認に基づき既存のローカル署名鍵へ揃えて再署名しました。
これらを再インストールする場合は、鍵IDとカタログpinの変更を確認してください。

フックの正本は[プラグインフック](../reference/plugin-hooks.md#plugin-selection)、
順序は[実行ライフサイクル](../explanation/execution-lifecycle.md)を参照してください。
