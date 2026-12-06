from __future__ import annotations

import ast
import asyncio
import io
import json
import sys
from pathlib import Path

import pytest
import yaml
from support.development import create_project as create_legacy_project

from image_downloader.configuration.inventory import validate_tree
from image_downloader.devtools.catalog import FEATURES
from image_downloader.devtools.cli import main
from image_downloader.devtools.generation import (
    create_project,
    extend_project,
    render_legacy_project,
    render_project,
    wizard,
)
from image_downloader.devtools.loading import SITE_HOOKS, resolve_target
from image_downloader.devtools.output import RawOutput
from image_downloader.devtools.project import development_config, inspect_project
from image_downloader.devtools.runtime import DevelopmentSession
from image_downloader.devtools.scaffolding import FEATURE_REFERENCES, GUIDANCE, PROCESSOR_OPTIONAL

KINDS = ("site_plugin", "image_processor_plugin")


@pytest.mark.parametrize("render", [render_project, render_legacy_project])
def test_generated_matching_uses_one_configured_contract(render):
    files = render({"features": ["configured-host"]} if render is render_legacy_project else {})
    source = files["plugin/plugin.py"]
    plugin = next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef))
    matches = [node for node in plugin.body if isinstance(node, ast.FunctionDef) and node.name == "matches"]
    assert len(matches) == 1
    assert [arg.arg for arg in matches[0].args.args] == ["self", "url", "config", "app_settings"]
    assert "matches_with_config" not in source
    assert "DEFAULT_CONFIG" not in source


PROCESSOR = """from dataclasses import replace
from image_downloader import ImageArtifact, TransformContext

class ImageProcessorPlugin:
    def validate_config(self, config, app_settings):
        if config.get("invalid"):
            raise ValueError("invalid processor configuration")

    def transform(self, artifact: ImageArtifact, context: TransformContext) -> ImageArtifact:
        return replace(artifact, history=(*artifact.history, context.config.get("label", "manual")))

    def image_save_options(self, artifact, context):
        return None

    def output_format_values(self, context):
        return {"FILTER": "test"}

    def cleanup_after_use(self):
        self.closed = True
"""

SITE = """import re
from urllib.parse import urlparse
from image_downloader import Chapter, DownloadManifest, ImageResource, RequestSpec

class GalleryPlugin:
    def validate_config(self, config, app_settings):
        return None

    def matches(self, url, config, app_settings):
        return urlparse(url).hostname == "example.test"

    async def inspect(self, url, context):
        response = await context.requests.execute(RequestSpec(url))
        urls = re.findall(r'src="([^"]+)"', response.body.decode())
        return DownloadManifest("Manual", (Chapter(1, "Chapter", images=tuple(
            ImageResource(value, index=index, image_id=str(index)) for index, value in enumerate(urls, 1)
        )),))

    async def create_image_request(self, image, context):
        return RequestSpec(image.url)

    async def recover_image_request(self, image, failed, response, context):
        return None

    def auth_flow(self, context):
        return None

    def transform_image(self, artifact, context):
        return artifact
"""


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")
    return path


def project(tmp_path, kind="site_plugin", plugin_id=None, implemented=False):
    create_project(tmp_path, {"kind": kind, **({"id": plugin_id} if plugin_id else {})})
    if implemented:
        (tmp_path / "plugin/plugin.py").write_text(
            PROCESSOR if kind == "image_processor_plugin" else SITE, encoding="utf-8"
        )
    return tmp_path


def inspect(target, **options):
    return inspect_project({"target": str(target), **options})


@pytest.mark.parametrize("kind", KINDS)
def test_complete_inert_scaffold_and_format_v2_configuration(tmp_path, kind):
    result = create_project(tmp_path, {"kind": kind})
    settings = yaml.safe_load((tmp_path / "plugin-dev.yaml").read_text(encoding="utf-8"))
    assert settings["generation_format"] == 2 and settings["app_config"] == "conf/app.yaml"
    assert not {"application", "config", "secrets", "features"} & settings.keys()
    assert validate_tree(tmp_path / "conf/app.yaml")["valid"]
    assert yaml.safe_load((tmp_path / "conf/auth.yaml").read_text(encoding="utf-8")) == {}
    private = tmp_path / "conf/plugin-settings" / (settings["id"] + ".yaml")
    assert yaml.safe_load(private.read_text(encoding="utf-8")) == (
        {"selection": {"origins": ["https://example.test"]}} if kind == "site_plugin" else {}
    )
    assert yaml.safe_load((tmp_path / "plugin/plugin.yaml").read_text(encoding="utf-8")) == {"config": {}}
    tree = ast.parse((tmp_path / "plugin/plugin.py").read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    methods = {node.name for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    expected = SITE_HOOKS if kind == "site_plugin" else {"validate_config", "transform"}
    assert methods == expected
    optional = ast.parse((tmp_path / "scaffolds/optional_hooks.py").read_text(encoding="utf-8"))
    optional_methods = {
        node.name for node in ast.walk(optional) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if kind == "image_processor_plugin":
        assert optional_methods == PROCESSOR_OPTIONAL
        assert "download_policy" not in private.read_text(encoding="utf-8")
        assert not (tmp_path / "scaffolds/auth_flow.py").exists()
    assert not (tmp_path / "plugin/_generated_support.py").exists()
    assert len(result["unimplemented"]) == len(expected)
    assert {item["method"] for item in inspect(tmp_path)["unimplemented"]} == expected
    assert json.loads((tmp_path / "plugin/plugin-metadata.json").read_text())["capabilities"] == []


def test_all_reference_targets_exist(repository_root):
    for path in [*FEATURE_REFERENCES.values(), *(item[2] for item in GUIDANCE.values())]:
        assert (repository_root / path.split("#", 1)[0]).is_file(), path


@pytest.mark.parametrize("kind", KINDS)
def test_generated_references_are_repository_relative(tmp_path, kind):
    project(tmp_path, kind)
    assert_no_github_references(tmp_path.rglob("*"))

    sources = ["plugin/plugin.py", "scaffolds/optional_hooks.py"]
    if kind == "site_plugin":
        sources.append("scaffolds/auth_flow.py")
    for name in sources:
        source = (tmp_path / name).read_text(encoding="utf-8")
        assert "参照パスはimage-downloaderリポジトリのルート基準" in source
        assert "# 契約: docs/v3/reference/plugin-hooks.md" in source
        assert "plugin-sources/" in source

    guide = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "リポジトリのルートを基準とした相対パス" in guide
    assert "`docs/v3/reference/configuration.md`" in guide
    assert "`plugin-sources/resize-processor/resize_processor.py`" in guide


def assert_no_github_references(paths):
    for path in paths:
        if path.is_file() and path.suffix != ".png":
            text = path.read_text(encoding="utf-8")
            assert "github.com" not in text.casefold(), path
            assert "@REFERENCE_ROOT@" not in text, path


@pytest.mark.parametrize("kind", KINDS)
def test_cli_extend_refreshes_unedited_reference_urls_and_sign_preserves_relative_paths(
    tmp_path, kind, capsys, monkeypatch
):
    target = tmp_path / "project"
    assert main(["init", str(target), "--kind", kind, "--non-interactive", "--json"]) == 0
    capsys.readouterr()
    state_path = target / ".plugin-dev/generation.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    old_root = "https://github.com/previous-owner/image_downloader/blob/previous/"
    for name, content in state.items():
        for root in ("docs/v3/", "examples/", "plugin-sources/"):
            content = content.replace(root, old_root + root)
        state[name] = content
        (target / name).write_text(content, encoding="utf-8")
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    before = {path: path.read_bytes() for path in target.rglob("*") if path.is_file()}

    assert main(["extend", str(target), "--non-interactive", "--json"]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert not preview["applied"] and not preview["conflicts"]
    assert preview["diff"]
    additions = [line for line in preview["diff"].splitlines() if line.startswith("+") and not line.startswith("+++")]
    assert "docs/v3/reference/plugin-hooks.md" in "\n".join(additions)
    assert all("github.com" not in line.casefold() for line in additions)
    assert {path: path.read_bytes() for path in target.rglob("*") if path.is_file()} == before

    assert main(["extend", str(target), "--non-interactive", "--apply", "--json"]) == 0
    applied = json.loads(capsys.readouterr().out)
    assert applied["applied"] and not applied["conflicts"]
    backup = Path(applied["backup"])
    journal = json.loads((backup / "files.json").read_text(encoding="utf-8"))
    source = next(entry for entry in journal if Path(entry["path"]) == target / "plugin/plugin.py")
    assert (backup / source["backup"]).read_bytes() == before[target / "plugin/plugin.py"]
    assert_no_github_references([*(target / name for name in state), state_path])
    assert "# 契約: docs/v3/reference/plugin-hooks.md" in (target / "plugin/plugin.py").read_text(encoding="utf-8")
    assert "`docs/v3/reference/configuration.md`" in (target / "README.md").read_text(encoding="utf-8")
    assert main(["extend", str(target), "--non-interactive", "--json"]) == 0
    assert not json.loads(capsys.readouterr().out)["diff"]

    monkeypatch.setattr(sys, "stdin", io.StringIO("fixture passphrase\n"))
    assert (
        main(
            [
                "sign",
                str(target),
                "--key",
                str(tmp_path / "signing.pem"),
                "--create-key",
                "--passphrase-stdin",
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert_no_github_references([*(target / name for name in state), state_path])


@pytest.mark.parametrize(
    "kind,feature", [(kind, feature.id) for kind in KINDS for feature in FEATURES if kind in feature.kinds]
)
def test_cli_legacy_extend_generates_no_github_references(tmp_path, kind, feature, capsys):
    target = tmp_path / "project"
    create_legacy_project(target, {"kind": kind, "features": ["html" if kind == "site_plugin" else "transform"]})
    assert main(["extend", str(target), "--features", feature, "--non-interactive", "--apply", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["applied"] and not result["conflicts"]
    assert "github.com" not in result["diff"].casefold()
    settings = yaml.safe_load((target / "plugin-dev.yaml").read_text(encoding="utf-8"))
    assert_no_github_references(
        [*(target / name for name in render_legacy_project(settings)), target / ".plugin-dev/generation.json"]
    )


def test_generation_is_deterministic_and_questions_are_structural(monkeypatch):
    replies = iter(["y", "com.example.filter", "MyFilter"])
    questions = []

    def answer(prompt):
        questions.append(prompt)
        return next(replies)

    monkeypatch.setattr("builtins.input", answer)
    spec = wizard({})
    assert len(questions) == 3 and spec["kind"] == "image_processor_plugin"
    assert render_project(spec) == render_project(spec)
    with pytest.raises(ValueError, match="legacy extend"):
        render_project({"features": ["json"]})
    with pytest.raises(ValueError, match="configuration files"):
        render_project({"config": {"hosts": ["example.test"]}})


def test_static_check_never_imports_plugin_or_initializes_runtime(tmp_path, monkeypatch, capsys):
    target = project(tmp_path / "site")
    source = target / "plugin/plugin.py"
    source.write_text("raise RuntimeError('must not import')\n" + source.read_text(encoding="utf-8"), encoding="utf-8")

    def forbidden(*args, **kwargs):
        pytest.fail("static check constructed a runtime")

    monkeypatch.setattr("image_downloader.devtools.cli.WorkerClient", forbidden)
    assert main(["check", str(target), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)["result"]
    assert not report["runtime_validated"] and len(report["unimplemented"]) == 7
    assert not (target / ".plugin-dev/runs").exists()
    assert main(["check", str(target), "--static-only", "--json"]) == 1


def test_static_check_scans_runtime_helpers_but_ignores_unused_scaffolds(tmp_path):
    target = project(tmp_path / "processor", "image_processor_plugin", implemented=True)
    assert inspect(target)["valid"]
    helper = target / "plugin/auth.py"
    helper.write_text("def login():\n    raise NotImplementedError('unfinished helper')\n", encoding="utf-8")
    assert inspect(target)["unimplemented"][0]["file"] == str(helper)
    helper.write_text(
        "def login(supported):\n    if not supported:\n        raise NotImplementedError\n", encoding="utf-8"
    )
    assert inspect(target)["valid"]


def test_project_path_explicit_replacement_profile_and_site_layers(tmp_path, monkeypatch):
    target = project(tmp_path / "project")
    plugin_id = "com.example.gallery"
    write(
        target / f"conf/plugin-settings/{plugin_id}.yaml",
        {"config": {"value": "common"}, "selection": {"origins": ["https://example.test"]}},
    )
    write(target / "conf/profiles/work/app.yaml", {})
    write(target / f"conf/profiles/work/plugin-settings/{plugin_id}.yaml", {"config": {"value": "profile"}})
    write(target / f"conf/sites/example.test/plugin-settings/{plugin_id}.yaml", {"config": {"value": "site"}})
    settings = yaml.safe_load((target / "plugin-dev.yaml").read_text(encoding="utf-8"))
    record = resolve_target(target)
    monkeypatch.chdir(tmp_path)
    config = development_config({"profile": "work"}, settings, target, [record], tmp_path / "run")
    assert config.profile.default == "work"
    assert config.plugin_settings[plugin_id].config["value"] == "site"
    alternate = write(
        tmp_path / "other/app.yaml",
        {"config_version": 2, "config_format": "auth-targets", "site_plugins": {"order": []}},
    )
    write(alternate.parent / f"plugin-settings/{plugin_id}.yaml", {"config": {"alternate": True}})
    config = development_config({"app_config": str(alternate)}, settings, target, [record], tmp_path / "run")
    assert dict(config.plugin_settings[plugin_id].config) == {"alternate": True}
    assert inspect(target)["configuration"]["valid"]


def test_missing_and_misplaced_configuration_are_not_ignored(tmp_path):
    target = project(tmp_path / "project")
    with pytest.raises(Exception, match="missing|exist|configuration"):
        inspect(target, app_config=str(tmp_path / "missing/app.yaml"))
    write(target / "conf/sites/example.test/auth.yaml", {"plugins": {"com.example.gallery": {"bindings": {}}}})
    with pytest.raises(Exception, match="plugin-settings"):
        inspect(target)


@pytest.mark.parametrize("value", [None, "", 1])
def test_invalid_project_config_path_is_not_treated_as_omitted(tmp_path, value):
    target = project(tmp_path / "project")
    spec_path = target / "plugin-dev.yaml"
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    spec["app_config"] = value
    write(spec_path, spec)
    with pytest.raises(ValueError, match="app_config"):
        inspect(target)


def test_user_selected_app_config_survives_extension(tmp_path):
    target = project(tmp_path / "project")
    spec_path = target / "plugin-dev.yaml"
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    spec["app_config"] = "custom/app.yaml"
    write(spec_path, spec)
    write(
        target / "custom/app.yaml",
        {"config_version": 2, "config_format": "auth-targets", "site_plugins": {"order": []}},
    )
    assert inspect(target)["configuration"]["valid"]
    # The specification is user-owned after editing; regeneration cannot replace it.
    assert not extend_project(target, {})["diff"]


def test_explicit_processor_auth_remains_rejected(tmp_path):
    target = project(tmp_path / "processor", "image_processor_plugin", implemented=True)
    write(target / "conf/plugin-settings/com.example.processor.yaml", {"auth": {"bindings": {}}})

    async def scenario():
        session = DevelopmentSession({"target": str(target)}, RawOutput(tmp_path / "run", stream=io.StringIO()))
        try:
            with pytest.raises(Exception, match="cannot declare auth_access"):
                await session.open()
        finally:
            await session.close()

    asyncio.run(scenario())


def test_origin_settings_only_and_processor_order(tmp_path):
    site = project(tmp_path / "site")
    first = project(tmp_path / "first", "image_processor_plugin", "com.example.first")
    second = project(tmp_path / "second", "image_processor_plugin", "com.example.second")
    write(first / "conf/plugin-settings/com.example.first.yaml", {"config": {"label": "ignored"}})
    write(site / "conf/plugin-settings/com.example.first.yaml", {"config": {"label": "origin"}})
    settings = yaml.safe_load((site / "plugin-dev.yaml").read_text(encoding="utf-8"))
    records = [resolve_target(path) for path in (site, first, second)]
    config = development_config({}, settings, site, records, tmp_path / "run")
    assert tuple(config.image_processors.chain) == ("com.example.first", "com.example.second")
    assert config.plugin_settings["com.example.first"].config["label"] == "origin"


def test_explicit_main_config_keeps_legacy_effective_value_precedence(tmp_path):
    target = project(tmp_path / "site")
    plugin_id = "com.example.gallery"
    write(
        target / f"conf/plugin-settings/{plugin_id}.yaml",
        {"config": {"from_file": True}, "selection": {"origins": ["https://example.test"]}},
    )
    settings = {
        "application": {"plugin_settings": {plugin_id: {"enabled": False, "config": {"legacy": True}}}},
    }
    config = development_config(
        {"app_config": str(target / "conf/app.yaml")},
        settings,
        target,
        [resolve_target(target)],
        tmp_path / "run",
    )
    assert config.plugin_settings[plugin_id].enabled
    assert dict(config.plugin_settings[plugin_id].config) == {"legacy": True, "from_file": True}


def test_manual_processor_local_input_sync_contract_and_optional_hooks(tmp_path):
    target = project(tmp_path / "processor", "image_processor_plugin", implemented=True)

    async def scenario():
        session = DevelopmentSession({"target": str(target)}, RawOutput(tmp_path / "run", stream=io.StringIO()))
        try:
            await session.open()
            document = yaml.safe_load((target / "inputs/transform.yaml").read_text())
            result = await session.call("transform", document, root=target / "inputs")
            assert result.history == ("manual",) and result.image_id == "image1"
            assert result.source_url == "https://example.test/image.png"
            assert await session.call("image_save_options", document, root=target / "inputs") is None
            assert await session.call("output_format_values") == {"FILTER": "test"}
            instance = session.instance

            async def invalid(artifact, context):
                return artifact

            instance.transform = invalid
            with pytest.raises(TypeError, match="synchronous"):
                await session.call("transform", document, root=target / "inputs")
        finally:
            await session.close()
        assert instance.closed

    asyncio.run(scenario())


@pytest.mark.parametrize("processor_only", [False, True])
def test_manual_implementations_replay_and_preview(tmp_path, processor_only):
    site = project(tmp_path / "site", implemented=True)
    processor = project(tmp_path / "processor", "image_processor_plugin", implemented=True)
    target = processor if processor_only else site

    async def scenario():
        output = RawOutput(tmp_path / "run", stream=io.StringIO())
        options = {"target": str(target), "fixture": str(target / "fixtures/replay.yaml")}
        if not processor_only:
            options["processors"] = [str(processor)]
        session = DevelopmentSession(options, output)
        try:
            await session.open()
            result = await session.simulate("https://example.test/gallery", "replay")
            assert result.saved_files and not result.failures
        finally:
            await session.close()
        events = (output.directory / "events.jsonl").read_text(encoding="utf-8")
        assert "com.example.processor.transform" in events
        assert "cleanup_after_use" in events

    asyncio.run(scenario())


@pytest.mark.parametrize("allowed", [False, True])
def test_chain_order_and_transport_metadata_access(tmp_path, allowed):
    site = project(tmp_path / "site", implemented=True)
    processors = [
        project(tmp_path / name, "image_processor_plugin", "com.example." + name, implemented=True)
        for name in ("first", "second")
    ]
    for name, path in zip(("first", "second"), processors, strict=True):
        source = PROCESSOR.replace(
            'context.config.get("label", "manual")',
            f'"{name}:" + str(context.transport_metadata.is_redacted)',
        )
        (path / "plugin/plugin.py").write_text(source, encoding="utf-8")
    if allowed:
        write(
            site / "conf/app.yaml",
            {
                "config_version": 2,
                "config_format": "auth-targets",
                "site_plugins": {"order": []},
                "image_processors": {"transport_metadata_access": {"com.example.first": ["com.example.gallery"]}},
            },
        )

    async def scenario():
        output = RawOutput(tmp_path / "run", stream=io.StringIO())
        session = DevelopmentSession(
            {
                "target": str(site),
                "processors": [str(path) for path in processors],
                "fixture": str(site / "fixtures/replay.yaml"),
            },
            output,
        )
        try:
            await session.open()
            result = await session.simulate("https://example.test/gallery", "replay")
            assert result.saved_files and not result.failures
        finally:
            await session.close()
        events = [json.loads(line) for line in (output.directory / "events.jsonl").read_text().splitlines()]
        calls = [
            event["method"]
            for event in events
            if event["event"] == "call_started" and event.get("method", "").endswith(".transform")
        ]
        assert calls == ["com.example.first.transform", "com.example.second.transform"]
        expected = "first:False" if allowed else "first:True"
        returns = [event for event in events if event["event"] == "call_finished"]
        assert expected in json.dumps(returns) and "second:True" in json.dumps(returns)

    asyncio.run(scenario())


def test_disabled_processor_is_skipped_and_preview_does_not_transform(tmp_path):
    target = project(tmp_path / "processor", "image_processor_plugin", implemented=True)
    write(target / "conf/plugin-settings/com.example.processor.yaml", {"enabled": False})

    async def scenario():
        for mode in ("preview", "replay"):
            output = RawOutput(tmp_path / mode, stream=io.StringIO())
            session = DevelopmentSession(
                {"target": str(target), "fixture": str(target / "fixtures/replay.yaml")}, output
            )
            try:
                await session.open()
                await session.simulate("https://example.test/gallery", mode)
            finally:
                await session.close()
            events = (output.directory / "events.jsonl").read_text()
            assert '"method": "com.example.processor.transform"' not in events

    asyncio.run(scenario())


def test_default_profile_does_not_open_existing_credentials(tmp_path, monkeypatch):
    target = project(tmp_path / "processor", "image_processor_plugin", implemented=True)

    def forbidden():
        pytest.fail("implicit profile selection read the user's existing data root")

    monkeypatch.setattr("image_downloader.devtools.runtime.default_data_root", forbidden)

    async def scenario():
        session = DevelopmentSession({"target": str(target)}, RawOutput(tmp_path / "run", stream=io.StringIO()))
        try:
            await session.open()
            assert session.credentials.source is None
        finally:
            await session.close()

    asyncio.run(scenario())


def test_extend_preserves_edits_is_idempotent_and_detects_conflict(tmp_path, monkeypatch):
    target = project(tmp_path / "site")
    source = target / "plugin/plugin.py"
    source.write_text(source.read_text(encoding="utf-8") + "\n# user implementation\n", encoding="utf-8")
    auth = target / "conf/auth.yaml"
    auth.write_text("# user comment\n{}\n", encoding="utf-8")
    assert not extend_project(target, {})["diff"]
    assert not extend_project(target, {}, apply=True)["conflicts"]
    assert "user implementation" in source.read_text(encoding="utf-8")
    from image_downloader.devtools import generation

    render = generation.render_project

    def updated(spec):
        files = render(spec)
        files["conf/auth.yaml"] += "# new template comment\n"
        return files

    monkeypatch.setattr(generation, "render_project", updated)
    result = extend_project(target, {}, apply=True)
    assert result["conflicts"] == ["conf/auth.yaml"] and not result["applied"]
    assert auth.read_text(encoding="utf-8") == "# user comment\n{}\n"


def test_extend_updates_unedited_hooks_while_retaining_manual_implementation(tmp_path, monkeypatch):
    from image_downloader.devtools import generation

    target = project(tmp_path / "site")
    source = target / "plugin/plugin.py"
    current = source.read_text(encoding="utf-8")
    current = current.replace(
        "raise NotImplementedError('TODO: implement matches; see the comments and README.md')",
        "return False",
    )
    source.write_text(current, encoding="utf-8")
    render = generation.render_project

    def updated(spec):
        files = render(spec)
        files["plugin/plugin.py"] = files["plugin/plugin.py"].replace(
            "# devtools:begin inspect",
            "# devtools:begin inspect\n    # updated inspection guidance",
        )
        return files

    monkeypatch.setattr(generation, "render_project", updated)
    result = extend_project(target, {}, apply=True)
    assert result["applied"] and not result["conflicts"]
    updated_source = source.read_text(encoding="utf-8")
    assert "return False" in updated_source and "updated inspection guidance" in updated_source
    assert not extend_project(target, {})["diff"]


@pytest.mark.parametrize(
    "change", [{"id": "com.example.other"}, {"class": "OtherPlugin"}, {"kind": "image_processor_plugin"}]
)
def test_extend_rejects_identity_changes_in_edited_project_spec(tmp_path, change):
    target = project(tmp_path / "site")
    path = target / "plugin-dev.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    write(path, {**spec, **change})
    manifest = (target / "plugin/manifest.json").read_bytes()
    with pytest.raises(ValueError, match="cannot change"):
        extend_project(target, {}, apply=True)
    assert (target / "plugin/manifest.json").read_bytes() == manifest
