"""Check beta artifacts through a non-editable installation."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import venv
import zipfile
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
FORBIDDEN_PARTS = {"__pycache__", ".local", ".runtime", "profiles", "image_downloader.und"}
ROOT_MODULES = {
    "_cli_context.py",
    "_diagnostic.py",
    "_diagnostic_catalog.py",
    "bootstrap.py",
    "diagnostic_rendering.py",
    "_cli_help.py",
    "_numeric.py",
    "__init__.py",
    "__main__.py",
    "cli.py",
    "config.py",
    "diagnostics.py",
    "exceptions.py",
    "immutable.py",
    "models.py",
    "ports.py",
    "runtime.py",
    "security.py",
}
OBSOLETE_MODULES = {"commands/handlers.py", "observability/log_safety.py"}


def _artifacts() -> tuple[Path, Path, str]:
    project = tomllib.loads((REPOSITORY / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = str(project["version"])
    wheel = REPOSITORY / "dist" / f"image_downloader-{version}-py3-none-any.whl"
    sdist = REPOSITORY / "dist" / f"image_downloader-{version}.tar.gz"
    if not wheel.is_file() or not sdist.is_file():
        raise RuntimeError("build both wheel and sdist before running release smoke")
    return wheel, sdist, version


def _check_archive_names(names: list[str], *, source_archive: bool) -> None:
    if any(FORBIDDEN_PARTS.intersection(Path(name).parts) for name in names):
        raise RuntimeError("distribution contains local or generated data")
    for name in names:
        parts = Path(name).parts
        if "image_downloader" not in parts:
            continue
        package_index = parts.index("image_downloader")
        if len(parts) == package_index + 2 and parts[-1].endswith(".py") and parts[-1] not in ROOT_MODULES:
            raise RuntimeError(f"distribution contains an obsolete root module: {parts[-1]}")
        if any(name.endswith(f"image_downloader/{module}") for module in OBSOLETE_MODULES):
            raise RuntimeError(f"distribution contains an obsolete module: {name}")
    if not any(name.endswith("image_downloader/app.yaml") for name in names):
        raise RuntimeError("distribution is missing bundled configuration")
    if not any(name.endswith("image_downloader/configuration/public_suffix_list.dat") for name in names):
        raise RuntimeError("distribution is missing the bundled authentication Public Suffix List")
    required_modules = (
        "_cli_context.py",
        "_diagnostic.py",
        "_diagnostic_catalog.py",
        "bootstrap.py",
        "diagnostic_rendering.py",
        "_cli_help.py",
        "application/service.py",
        "application/requests.py",
        "application/site_operation.py",
        "application/download_executor.py",
        "application/chapter_executor.py",
        "application/image_executor.py",
        "application/workflow_finalizer.py",
        "commands/dispatch.py",
        "commands/prepared.py",
        "commands/argument_rules.py",
        "commands/help.py",
        "commands/help_catalog.py",
        "commands/option_help.py",
        "commands/download.py",
        "commands/cookie.py",
        "commands/doctor.py",
        "commands/config.py",
        "commands/plugin.py",
        "configuration/layers.py",
        "configuration/normalization.py",
        "credentials/plugin_secrets.py",
        "media/artifact_pipeline.py",
        "observability/chapter_reporter.py",
        "plugins/management.py",
        "plugins/plugin_manifest.py",
        "plugins/plugin_catalog.py",
        "plugins/plugin_verification.py",
        "plugins/runtime.py",
        "privacy/log_safety.py",
        "storage/path_safety.py",
        "storage/reading.py",
        "storage/transactions.py",
        "transport/gateway.py",
        "transport/operation.py",
        "transport/image_requests.py",
        "devtools/cli.py",
        "devtools/help.py",
        "devtools/display.py",
        "devtools/worker.py",
        "devtools/generation.py",
        "devtools/templates/support.py.txt",
    )
    for module in required_modules:
        if not any(name.endswith(f"image_downloader/{module}") for name in names):
            raise RuntimeError(f"distribution is missing reorganized module: {module}")
    if source_archive and any("archive/docs/legacy/" in name for name in names):
        raise RuntimeError("historical documentation unexpectedly entered the source distribution")


def _run(*arguments: str) -> str:
    try:
        result = subprocess.run(arguments, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        if exc.stdout:
            print(exc.stdout, end="", file=sys.stderr)
        if exc.stderr:
            print(exc.stderr, end="", file=sys.stderr)
        raise
    return result.stdout


def verify(*, offline: bool) -> None:
    wheel, sdist, version = _artifacts()
    with zipfile.ZipFile(wheel) as package:
        _check_archive_names(package.namelist(), source_archive=False)
    with tarfile.open(sdist, "r:gz") as package:
        _check_archive_names(package.getnames(), source_archive=True)

    with tempfile.TemporaryDirectory(prefix="image-downloader-beta-smoke-") as temporary:
        base = Path(temporary).resolve()
        environment = base / "venv"
        venv.EnvBuilder(with_pip=True, system_site_packages=offline).create(environment)
        python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        install = [str(python), "-m", "pip", "install"]
        if offline:
            install.extend(("--no-index", "--no-deps"))
        _run(*install, str(wheel))
        origin = _run(str(python), "-c", "import image_downloader; print(image_downloader.__file__)")
        installed_path = Path(origin.strip())
        if not installed_path.is_relative_to(environment):
            raise RuntimeError(f"import did not use the wheel installation: {installed_path}")
        _run(
            str(python),
            "-c",
            "import asyncio\n"
            "from image_downloader import AppConfig, Endpoint\n"
            "from image_downloader.config import PluginSettings\n"
            "from image_downloader.runtime import RequestGateway\n"
            "gateway = RequestGateway(AppConfig())\n"
            "session = gateway.operation(plugin_id=None, operation_url='https://reader.alice.vercel.app/page', "
            "settings=PluginSettings.model_validate({'endpoints': {'images': "
            "{'origin': 'https://cdn.${operation.site_domain}', 'auth': 'none'}}}))\n"
            "assert session.endpoints['images'].origin == 'https://cdn.alice.vercel.app:443'\n"
            "assert Endpoint('https://*.example.com').for_origin('https://cdn.example.com').origin "
            "== 'https://cdn.example.com:443'\n"
            "asyncio.run(gateway.close())\n",
        )

        data_root = base / "data"
        plugin_root = base / "plugins"
        data_root.mkdir()
        plugin_root.mkdir()
        config = base / "app.yaml"
        config.write_text(
            json.dumps(
                {"config_version": 2, "storage": {"data_root": str(data_root)}, "plugins": {"root": str(plugin_root)}}
            ),
            encoding="utf-8",
        )
        _run(str(python), "-m", "image_downloader", "config", "validate", "--config", str(config), "--json")
        legacy = base / "old-conf" / "app.yaml"
        legacy.parent.mkdir()
        legacy.write_text(
            json.dumps({"storage": {"data_root": str(data_root)}, "plugins": {"root": str(plugin_root)}}),
            encoding="utf-8",
        )
        migrated = base / "new-conf"
        migration = (
            str(python),
            "-m",
            "image_downloader",
            "config",
            "migrate",
            "--config",
            str(legacy),
            "--destination",
            str(migrated),
            "--json",
        )
        _run(*migration)
        if migrated.exists():
            raise RuntimeError("installed migration dry run created output")
        _run(*migration, "--apply")
        _run(
            str(python),
            "-m",
            "image_downloader",
            "config",
            "validate",
            "--config",
            str(migrated / "app.yaml"),
            "--json",
        )
        # Every invocation uses explicit temporary configuration; user settings
        # must never be created, normalized or consulted by a package smoke test.
        common = ("--config", str(config), "--data-root", str(data_root), "--plugin-root", str(plugin_root), "--json")
        doctor = json.loads(_run(str(python), "-m", "image_downloader", "doctor", *common))["execution"]["result"]
        if doctor["application"]["version"] != version or not doctor["healthy"]:
            raise RuntimeError("installed package doctor did not pass")

        source = REPOSITORY / "plugin-sources" / "public-gallery"
        _run(
            str(python),
            "-m",
            "image_downloader",
            "plugin",
            "install",
            str(source),
            "--config",
            str(config),
            "--plugin-root",
            str(plugin_root),
            "--yes",
            "--json",
        )
        installed = json.loads(_run(str(python), "-m", "image_downloader", "doctor", *common))["execution"]["result"]
        if not installed["healthy"] or not any(
            item["name"] == "local.image-downloader.public-gallery" and item["loaded"] for item in installed["plugins"]
        ):
            raise RuntimeError("installed signed plugin was not loaded in strict mode")
        development = base / "development"
        _run(
            str(python),
            "-m",
            "image_downloader.devtools",
            "init",
            str(development),
            "--features",
            "json,cleanup",
            "--non-interactive",
            "--json",
        )
        executable = environment / (
            "Scripts/image-downloader-dev.exe" if sys.platform == "win32" else "bin/image-downloader-dev"
        )
        loaded = json.loads(_run(str(executable), "load", str(development), "--json"))
        if not loaded["ok"]:
            raise RuntimeError("installed development CLI could not load its generated plugin")
        replay = json.loads(
            _run(
                str(python),
                "-m",
                "image_downloader.devtools",
                "simulate",
                str(development),
                "https://example.test/gallery",
                "--mode",
                "replay",
                "--fixture",
                str(development / "fixtures/replay.yaml"),
                "--log-level",
                "WARNING",
                "--exclude-event",
                "http_*",
                "--json",
            )
        )
        if not replay["ok"] or replay["result"]["chapters"][0]["outcomes"][0]["kind"] != "saved":
            raise RuntimeError("installed development CLI could not replay a generated fixture")
    print(f"release smoke passed: {version}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="reuse system dependencies for local smoke tests")
    verify(offline=parser.parse_args().offline)
