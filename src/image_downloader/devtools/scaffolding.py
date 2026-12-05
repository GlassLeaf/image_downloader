"""Unimplemented API v3 projects, with inert examples and format-v2 configuration."""

from __future__ import annotations

import importlib.resources
import json
import keyword
import re
from typing import Any
from urllib.parse import urlsplit

import yaml

from ..configuration.models import _valid_plugin_id
from .catalog import FEATURES
from .loading import OPTIONAL_HOOKS, SITE_HOOKS

FORMAT_VERSION = 2
PROCESSOR_OPTIONAL = {"image_save_options", "output_format_values", "cleanup_after_use"}
FEATURE_REFERENCES = {
    "host": "plugin-sources/public-gallery/public_gallery.py",
    "configured-host": "examples/plugin-v3-feature-lab/configured-host-gallery/plugin.py",
    "html": "plugin-sources/public-gallery/public_gallery.py",
    "json": "plugin-sources/cursor-api-gallery/cursor_api_gallery.py",
    "pagination": "plugin-sources/cursor-api-gallery/cursor_api_gallery.py",
    "chapters": "plugin-sources/chaptered-catalog/chaptered_catalog.py",
    "api-key": "plugin-sources/cursor-api-gallery/cursor_api_gallery.py",
    "bearer": "examples/plugin-v3-feature-lab/credential-gallery/plugin.py",
    "oauth": "plugin-sources/oauth-media-api/oauth_media_api.py",
    "csrf": "plugin-sources/csrf-login-gallery/csrf_login_gallery.py",
    "cookies": "examples/plugin-v3-feature-lab/cookie-gallery/plugin.py",
    "origins": "examples/plugin-v3-feature-lab/origin-auth-gallery/plugin.py",
    "request": "plugin-sources/public-gallery/public_gallery.py",
    "short-lived": "examples/plugin-v3-feature-lab/short-lived-gallery/plugin.py",
    "transform": "plugin-sources/resize-processor/resize_processor.py",
    "save-options": "examples/plugin-v3-feature-lab/output-gallery/plugin.py",
    "metadata": "examples/plugin-v3-metadata-bridge/README.md",
    "structured-data": "examples/plugin-v3-auth-snapshot/README.md",
    "updates": "plugin-sources/chaptered-catalog/chaptered_catalog.py",
    "additional-files": "examples/plugin-v3-additional-files/README.md",
    "output-values": "examples/plugin-v3-feature-lab/output-gallery/plugin.py",
    "history": "plugin-sources/artifact-history-processor/artifact_history_processor.py",
    "cleanup": "docs/v3/reference/plugin-hooks.md#cleanup-after-runtime-use",
    "empty-policy": "docs/v3/reference/plugin-hooks.md#empty-result-permissions",
    "network": "docs/v3/reference/configuration.md",
}

# Public signatures and obligations are shared by generation and static inspection.
GUIDANCE = {
    "validate_config": (
        "固有configの型・必須値を検証し、不正ならValueError。設定不要ならreturn None。",
        "同期・副作用なし。通信、資格情報取得、ファイル操作を行わない。",
        "plugin-sources/resize-processor/resize_processor.py",
    ),
    "matches": (
        "URL・固有config・app_settingsで判定してboolを返す。判定に必要な不正設定にはFalse。",
        "同期・副作用なし。通信や認証、リソース確保を行わない。",
        "plugin-sources/public-gallery/public_gallery.py",
    ),
    "inspect": (
        "HTML/JSON解析、ページ分割、重複排除・上限・停止条件を実装し、有限で完全なDownloadManifestを返す。",
        "章number・画像indexを採番する。画像本体の取得・保存は本体へ任せる。部分結果で成功させない。",
        "plugin-sources/cursor-api-gallery/cursor_api_gallery.py",
    ),
    "create_image_request": (
        "locator/image_idから絶対HTTP(S)要求を組み立てる。短命URLはここで発行する。",
        "補助APIはcontext.requestsを使う。画像本体は取得せずRequestSpecまたはImageFetchRequestを返す。",
        "plugin-sources/signed-cdn-gallery/signed_cdn_gallery.py",
    ),
    "recover_image_request": (
        "認証更新後も残るHTTPエラー時のURL再発行。利用しない場合はreturn None。最大一回。",
        "transport障害時には呼ばれない。独自の無制限再試行をしない。bare RequestSpecは直前データを維持する。",
        "examples/plugin-v3-feature-lab/short-lived-gallery/plugin.py",
    ),
    "auth_flow": (
        "独自AuthFlowを構築する。認証不要ならreturn None。scaffolds/auth_flow.pyも参照。",
        "秘密値をconfig/metadataへ保存しない。認証通信はAuthContext.requests、同期applyでは通信しない。",
        "plugin-sources/oauth-media-api/oauth_media_api.py",
    ),
    "transform": (
        "同期で新しいImageArtifactを返す。data/content_type/extensionを整合させsource_url/image_idを保持。",
        "通信・資格情報取得・最終ファイル保存は禁止。同一インスタンスへのスレッド並行呼出しに対応する。",
        "plugin-sources/resize-processor/resize_processor.py",
    ),
    "check_updates": (
        "更新比較用の完全なUpdateSnapshotを返す。部分的な差分だけを返さない。",
        "差分比較と更新状態の保存は本体へ任せる。",
        "plugin-sources/chaptered-catalog/chaptered_catalog.py",
    ),
    "image_save_options": (
        "全変換後のArtifactから保存の最低条件ImageSaveOptionsを返す。条件不要ならreturn None。",
        "同期。画像変換や保存を行わない。TransformContextに通信・資格情報の権限はない。",
        "examples/plugin-v3-feature-lab/output-gallery/plugin.py",
    ),
    "additional_file_hook_points": (
        "利用する段階の重複なしtupleを宣言する。additional_filesと対で組み込む。",
        "同期・副作用なし。宣言だけで取得しない。未使用なら両フックとも組み込まない。",
        "examples/plugin-v3-additional-files/plugin.py",
    ),
    "additional_files": (
        "段階別のAdditionalFileSpecをtupleで返す。相対パスとrequestまたはbytesを宣言する。",
        "通信・保存は本体へ任せる。失敗は主処理の失敗にならないので必須データ不足は後続フックで拒否。",
        "examples/plugin-v3-additional-files/plugin.py",
    ),
    "additional_file_received": (
        "受信成功・失敗を処理してNoneを返す。状態はinvocationと画像ごとに分離する。",
        "コールバック失敗でも保存は継続する。秘密bytesをログ・公開結果へ転記しない。",
        "examples/plugin-v3-additional-files/plugin.py",
    ),
    "additional_file_saved": (
        "保存・skip・失敗を処理してNoneを返す。skip時のdataは既存ファイルの内容。",
        "読取り失敗時のdata=Noneを扱う。並行呼出しで共有可変状態を混同しない。",
        "examples/plugin-v3-additional-files/plugin.py",
    ),
    "output_format_values": (
        "操作中に一定の、大文字スネークケースkeyから非秘密文字列へのmappingを返す。",
        "同期・I/Oなし。時刻、画像、章、成果物に依存しない。未使用なら組み込まない。",
        "examples/plugin-v3-feature-lab/output-gallery/plugin.py",
    ),
    "cleanup_after_use": (
        "利用終了時に一回、所有するリソースを解放してNoneを返す。不要なら組み込まない。",
        "画像の処理中や保存中の状態を破棄しない。通常終了時の例外は全体の失敗になる。",
        "plugin-sources/artifact-history-processor/artifact_history_processor.py",
    ),
}
GUIDANCE["transform_image"] = (
    "サイト側の同期画像変換。変換不要ならreturn artifact。" + GUIDANCE["transform"][0],
    GUIDANCE["transform"][1],
    "examples/plugin-v3-metadata-bridge/site-plugin/metadata_bridge_gallery.py",
)


def normalize_spec(spec: dict[str, Any]) -> dict[str, Any]:
    result = dict(spec)
    version = result.get("generation_format", FORMAT_VERSION)
    if type(version) is not int or version != FORMAT_VERSION:
        raise ValueError("unsupported generation_format; legacy projects must use extend")
    kind = result.setdefault("kind", "site_plugin")
    if kind not in {"site_plugin", "image_processor_plugin"}:
        raise ValueError("kind must be site_plugin or image_processor_plugin")
    result.setdefault("id", "com.example.gallery" if kind == "site_plugin" else "com.example.processor")
    if not isinstance(result["id"], str) or not _valid_plugin_id(result["id"]):
        raise ValueError("id must be a valid reverse DNS plugin ID")
    result.setdefault("class", "GalleryPlugin" if kind == "site_plugin" else "ImageProcessorPlugin")
    name = result["class"]
    if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name):
        raise ValueError("class must be a Python identifier")
    if result.get("features"):
        raise ValueError("all applicable scaffolds are generated; --features is only available for legacy extend")
    for key in ("config", "application", "authentication", "endpoints", "secret_references", "secrets", "cookies"):
        if result.get(key):
            raise ValueError(f"new projects do not accept {key} answers; edit the generated configuration files")
        result.pop(key, None)
    result.pop("features", None)
    result["generation_format"] = FORMAT_VERSION
    result.setdefault("target", "plugin")
    if result["target"] != "plugin":
        raise ValueError("new project target must be plugin")
    result.setdefault("app_config", "conf/app.yaml")
    if not isinstance(result["app_config"], str) or not result["app_config"].strip():
        raise ValueError("app_config must be a nonempty path string")
    result.setdefault("sample_url", "https://example.test/gallery")
    parsed = urlsplit(result["sample_url"])
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("sample_url must be an absolute HTTP(S) URL")
    return result


def required_hooks(kind: str) -> set[str]:
    return SITE_HOOKS if kind == "site_plugin" else {"validate_config", "transform"}


def pending_hooks(kind: str) -> dict[str, str]:
    return {name: f"TODO: implement {name}" for name in sorted(required_hooks(kind))}


def method_source(name: str, signature: str) -> str:
    implement, avoid, sample = GUIDANCE[name]
    return (
        f"    # devtools:begin {name}\n"
        f"    {signature}:\n"
        f"        # 実装: {implement}\n"
        f"        # 注意: {avoid}\n"
        "        # コンテキストは読取り専用。新しいDTOを返す。\n"
        "        # 契約: docs/v3/reference/plugin-hooks.md\n"
        "        # 順序・並行性: docs/v3/explanation/execution-lifecycle.md\n"
        f"        # サンプル: {sample}\n"
        f"        raise NotImplementedError('TODO: implement {name}; see the comments and README.md')\n"
        f"    # devtools:end {name}\n"
    )


def class_source(name: str, hooks: set[str], signatures: dict[str, str]) -> str:
    names = set(re.findall(r"\b[A-Z][A-Za-z]+\b", "\n".join(signatures[hook] for hook in hooks)))
    public = sorted(names - {"Mapping", "None"})
    imports = "from collections.abc import Mapping\n" if "Mapping" in names else ""
    imports += "from image_downloader import (\n    " + ",\n    ".join(public) + ",\n)\n"
    imports = "# devtools:imports:begin\n" + imports + "# devtools:imports:end\n"
    methods = "\n".join(method_source(hook, signatures[hook]) for hook in signatures if hook in hooks)
    return (
        '"""Unimplemented API v3 hooks. See the project README before running."""\n'
        "# 参照パスはimage-downloaderリポジトリのルート基準。\n"
        "from __future__ import annotations\n\n" + imports + f"\n\nclass {name}:\n" + methods
    )


def _template(name: str) -> str:
    return (
        importlib.resources.files("image_downloader.devtools").joinpath("templates", name).read_text(encoding="utf-8")
    )


def configuration_files(spec: dict[str, Any]) -> dict[str, str]:
    plugin_id = spec["id"]
    site = spec["kind"] == "site_plugin"
    author = "# 作者既定値。署名対象。利用者の値はconf/plugin-settingsへ。\nconfig: {}\n"
    if site:
        author += "# authentication: {}  # 作者の認証確認方針。利用者の許可ではない\n# endpoints: {}\n"
    app = "# 設定形式v2。config_versionはメイン設定だけに記述する。\nconfig_version: 2\n"
    app += f"site_plugins:\n  order: [{plugin_id if site else ''}]\n"
    app += "# storage: {data_root: null}  # nullはOS標準。指定するなら絶対パス\n"
    app += "# plugins: {root: null}      # 通常利用はインストール後に使用\n"
    app += "# media: {transform_workers: 2}  # 全体の同期変換スレッド数\n"
    if not site:
        app += "# 通常利用にはインストールと以下のチェーン登録が必要（enabledだけでは実行しない）。\n"
        app += f"# image_processors:\n#   chain: [{plugin_id}]\n"
        app += "#   transport_metadata_access: {}  # 必要なサイトとの組合せだけを明示\n"
    private = "# 利用者用。ファイル名のIDをmanifestと一致させる。\n# enabled: true\n# config: {}\n"
    if site:
        private += "# download_policy: {request_concurrency: 2, preserve_image_start_order: false}\n"
    private += "# 認証・接続方針はauth.yamlへ。作者既定値のうち必要な値だけを上書き。\n"
    if site:
        from urllib.parse import urlsplit

        target = urlsplit(spec.get("sample_url", "https://example.test/"))
        private += f"selection:\n  origins: [{target.scheme}://{target.netloc}]\n"
    else:
        private += "{}\n"
    auth = "# 利用者の認証方針。秘密値ではなく保管庫の参照名だけを書く。\n"
    if site:
        auth += (
            f"# plugins:\n#   {plugin_id}:\n"
            "#     bindings:\n#       personal:\n#         origins: [https://example.test]\n"
            "#         credentials: {access_token: ACCESS_TOKEN}\n"
            "#         credential_access: allow\n#         login: ask\n"
            "#     connections:\n#       authentication: {verify_on_start: false}\n"
            "#       endpoints: {}\n"
            "# 選択: selection.host_groups -> ${selection.host_groups.<name>}\n"
            "# 接続: connections.host_groups -> ${connections.host_groups.<name>}\n"
            "# 認証: auth_host_groups -> ${auth_host_groups.<name>}\n"
            "# bindingsは共通・プロファイルだけ。サイト配下はconnectionsとexecutionのみ。\n"
        )
    else:
        auth += "# プロセッサーに認証bindingを付与しない。通信・認証はサイト側の要求段階へ。\n"
    return {
        "plugin/plugin.yaml": author,
        "conf/app.yaml": app,
        "conf/auth.yaml": auth + "{}\n",
        f"conf/plugin-settings/{plugin_id}.yaml": private,
    }


def render_project(spec: dict[str, Any], signatures: dict[str, str], png: bytes) -> dict[str, str | bytes]:
    spec = normalize_spec(spec)
    kind = spec["kind"]
    optional = OPTIONAL_HOOKS if kind == "site_plugin" else PROCESSOR_OPTIONAL
    metadata = {
        "id": spec["id"],
        "publisher": spec.get("publisher", ".".join(spec["id"].split(".")[:-1])),
        "version": spec.get("version", "0.1.0"),
        "kind": kind,
        "capabilities": [],
        "entry": {"file": "plugin.py", "class": spec["class"]},
        "config_file": "plugin.yaml",
    }
    files: dict[str, str | bytes] = {
        "plugin/plugin.py": class_source(spec["class"], required_hooks(kind), signatures),
        "plugin/plugin-metadata.json": json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        "plugin/manifest.json": json.dumps({"manifest": metadata}, ensure_ascii=False, indent=2) + "\n",
        "scaffolds/optional_hooks.py": class_source("OptionalHooks", optional, signatures),
        "plugin-dev.yaml": yaml.safe_dump(spec, allow_unicode=True, sort_keys=False),
        "fixtures/image.png": png,
        "requirements-dev.txt": "image-downloader[parser]\npytest>=8\n",
        ".gitignore": ".plugin-dev/\n__pycache__/\n.pytest_cache/\n",
        "tests/test_generated.py": _template("tests.py.txt"),
    }
    if kind == "site_plugin":
        files["scaffolds/auth_flow.py"] = _template("auth_flow.py.txt")
    else:
        files["inputs/transform.yaml"] = yaml.safe_dump(
            {
                "args": [
                    {
                        "$type": "ImageArtifact",
                        "data": {"$file": "../fixtures/image.png"},
                        "content_type": "image/png",
                        "extension": "png",
                        "source_url": "https://example.test/image.png",
                        "image_id": "image1",
                    }
                ],
            },
            sort_keys=False,
        )
        files["inputs/transform-with-resources.yaml"] = yaml.safe_dump(
            {
                "args": [
                    {
                        "$type": "ImageArtifact",
                        "data": {"$file": "../fixtures/image.png"},
                        "content_type": "image/png",
                        "source_url": "https://example.test/image.png",
                    }
                ],
                "resources": {
                    "image": {
                        "$type": "ImageResource",
                        "url": "https://example.test/image.png",
                        "plugin_data": {"orientation": 1},
                    }
                },
            },
            sort_keys=False,
        )
    files["fixtures/replay.yaml"] = yaml.safe_dump(
        {
            "requests": [
                {
                    "match": {"url": spec["sample_url"]},
                    "response": {
                        "headers": {"content-type": "text/html"},
                        "body": '<html><title>Offline gallery</title><img src="https://example.test/image.png"></html>',
                    },
                },
                {
                    "match": {"url": "https://example.test/image.png"},
                    "response": {"headers": {"content-type": "image/png"}, "body_file": "image.png"},
                },
            ]
        },
        sort_keys=False,
    )
    files.update(configuration_files(spec))
    guide = _template("project.md.txt").replace("@PLUGIN_ID@", spec["id"])
    guide += "\n## 機能と参照先\n\n"
    for feature in FEATURES:
        if kind in feature.kinds:
            guide += f"- `{feature.id}`: {feature.label}。"
            guide += f"サンプル・設定例: `{FEATURE_REFERENCES[feature.id]}` / "
            guide += "契約: `docs/v3/reference/plugin-hooks.md`\n"
    guide += (
        "\n画像処理の単体呼出し（実装後）:\n\n"
        "```powershell\nimage-downloader-dev call . transform --input inputs/transform.yaml\n"
        "image-downloader-dev call . transform --input inputs/transform-with-resources.yaml\n```\n"
        "縮小・形式変換: `plugin-sources/resize-processor/resize_processor.py` / "
        "加工履歴: `plugin-sources/artifact-history-processor/artifact_history_processor.py`\n"
        if kind == "image_processor_plugin"
        else "\n認証は `scaffolds/auth_flow.py` と "
        "CSRF例 `plugin-sources/csrf-login-gallery/csrf_login_gallery.py`も参照。\n"
    )
    files["README.md"] = guide
    return files
