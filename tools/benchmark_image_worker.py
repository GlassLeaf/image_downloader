"""Paired, offline image-worker benchmarks against a frozen source checkout."""

# Imports of the selected product checkout intentionally occur inside the child.
# ruff: noqa: E402
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import psutil
from PIL import Image, ImageDraw


def fixtures(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261218)
    for name, size, fmt in (
        ("tiny", (64, 64), "PNG"),
        ("small", (256, 256), "PNG"),
        ("page", (1280, 1920), "JPEG"),
        ("large", (4000, 6000), "JPEG"),
        ("compressed", (4000, 6000), "PNG"),
    ):
        path = directory / name
        if path.exists():
            continue
        picture = Image.new("RGB", size, "white")
        if name != "compressed":
            draw = ImageDraw.Draw(picture)
            for _ in range(300):
                x, y = rng.randrange(size[0]), rng.randrange(size[1])
                draw.line((x, y, min(size[0], x + 80), min(size[1], y + 120)), fill="black", width=2)
        picture.save(path, fmt, quality=90)
    if not (directory / "payload").exists():
        Image.frombytes("RGB", (3500, 3500), rng.randbytes(3500 * 3500 * 3)).save(
            directory / "payload", "PNG", compress_level=0
        )
    if not (directory / "animation").exists():
        frames = [Image.new("RGB", (512, 512), (i * 25, 100, 200 - i * 20)) for i in range(8)]
        frames[0].save(directory / "animation", "GIF", save_all=True, append_images=frames[1:], duration=80, loop=0)


class MemorySampler:
    def __init__(self) -> None:
        self.parent = psutil.Process()
        self.samples: list[float] = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.collect, daemon=True)

    def collect(self) -> None:
        while not self.stop.is_set():
            try:
                total = self.parent.memory_info().rss
                for child in self.parent.children(recursive=True):
                    try:
                        total += child.memory_info().rss
                    except psutil.Error:
                        pass
                self.samples.append(total / 2**20)
            except psutil.Error:
                pass
            self.stop.wait(0.05)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def benchmark_child(root: Path, image_dir: Path, timeout: float | None, focus: bool, batch_scale: int) -> dict:  # noqa: C901
    sys.path.insert(0, str(root / "src"))
    from image_downloader import (
        AppConfig,
        AuthMode,
        Chapter,
        DownloadManifest,
        DownloadRequest,
        ImageResource,
        RequestSpec,
        RuntimeComposer,
        UpdateCandidate,
        UpdateSnapshot,
        WorkflowRequest,
    )
    from image_downloader.media import ImageProcessor, TransformExecutor
    from image_downloader.media.artifact_pipeline import ArtifactPipeline
    from image_downloader.media.image_processor import ImageEncodingOptions
    from image_downloader.media.pipeline_binding import PreparedPipelineBinding
    from image_downloader.models import ImageArtifact
    from image_downloader.plugins.builtin import GenericHtmlPlugin
    from image_downloader.plugins.plugin_invoker import PluginInvoker

    images = {
        name: ((image_dir / name).read_bytes(), mime)
        for name, mime in (
            ("tiny", "image/png"),
            ("small", "image/png"),
            ("page", "image/jpeg"),
            ("large", "image/jpeg"),
            ("compressed", "image/png"),
            ("payload", "image/png"),
            ("animation", "image/gif"),
        )
    }
    results = {}

    def core_call():
        return ImageProcessor() if timeout is None else ImageProcessor(timeout_seconds=timeout)

    def generation(core):
        # Inspect the process identity without changing either implementation.
        manager = getattr(core, "_worker_manager", None)
        if manager is not None:
            return manager._worker.process.pid
        return next(iter(core._executor._processes))

    def measure(key, count, function):
        values = []
        times = []
        start = time.perf_counter()
        for _ in range(count):
            before = time.perf_counter()
            values.append(function())
            times.append(time.perf_counter() - before)
        elapsed = time.perf_counter() - start
        signatures = [
            digest(value[0]) if isinstance(value, tuple) and isinstance(value[0], bytes) else str(value)
            for value in values
        ]
        results[key] = {
            "seconds": elapsed,
            "count": count,
            "p95_ms": sorted(times)[int(0.95 * (count - 1))] * 1000,
            "hash": digest("\n".join(signatures).encode()),
        }

    def core_benchmark():
        start = time.perf_counter()
        with core_call() as core:
            assert core.inspect(images["tiny"][0]) == "image/png"
            results["cold"] = {"seconds": time.perf_counter() - start, "count": 1}
            pid = generation(core)
            if focus:
                # Separate IPC overhead from the image-preservation cases
                # near the decision threshold in the comprehensive run.
                for name, count in (("page", 24), ("compressed", 12)):
                    data, mime = images[name]
                    measure(name + "_ipc", 100, partial(core._submit, bytes, data))
                    measure(name + "_inspect", count, partial(core.inspect, data))
                    measure(
                        name + "_preserve",
                        count,
                        partial(core.process, data, source_url="https://benchmark.test/" + name, content_type=mime),
                    )
                    assert generation(core) == pid
                return
            for name, count in (
                ("tiny", 100),
                ("small", 40),
                ("page", 8),
                ("large", 2),
                ("compressed", 1),
                ("payload", 1),
                ("animation", 3),
            ):
                data, mime = images[name]
                locator = "https://benchmark.test/" + name
                measure(name + "_inspect", count, partial(core.inspect, data))
                measure(name + "_describe", count, partial(core.describe, data))
                measure(name + "_preserve", count, partial(core.process, data, source_url=locator, content_type=mime))
                if name != "payload":
                    fmt = "GIF" if name == "animation" else "JPEG"
                    measure(
                        name + "_encode",
                        count,
                        partial(
                            core.process,
                            data,
                            source_url=locator,
                            content_type=mime,
                            options=ImageEncodingOptions(format=fmt),
                        ),
                    )
                assert generation(core) == pid
            assert generation(core) == pid

    async def pipeline_benchmark():
        config = AppConfig()
        mix = ["tiny", "small", "page", "page"] * (4 * batch_scale)
        resources = tuple(ImageResource(f"image:{i}", index=i + 1) for i in range(len(mix)))
        chapter = Chapter(1, "chapter", images=resources)
        manifest = DownloadManifest("work", (chapter,))

        async def log(*_args, **_kwargs):
            pass

        logger = SimpleNamespace(core=log, plugin=log)
        with core_call() as core:
            core.inspect(images["tiny"][0])
            pid = generation(core)
            for fmt in ("ORIGINAL", "JPEG"):
                async with TransformExecutor() as executor:
                    pipeline = ArtifactPipeline._from_binding(
                        PreparedPipelineBinding.prepare(config, "bench", {}, {}, {}, None, image_format=fmt),
                        core,
                        logger,
                        PluginInvoker("bench", logger),
                        (),
                        transform_executor=executor,
                    )
                    slots = asyncio.Semaphore(8)
                    latencies = []

                    async def job(i, slots=slots, pipeline=pipeline, latencies=latencies):
                        async with slots:
                            data, mime = images[mix[i]]
                            start = time.perf_counter()
                            result = await pipeline.process(
                                GenericHtmlPlugin(),
                                ImageArtifact(data, mime, resources[i].url),
                                resources[i],
                                manifest,
                                chapter,
                            )
                            latencies.append(time.perf_counter() - start)
                            return result.data

                    elapsed, output, lag = await async_measure(
                        lambda: asyncio.gather(*(job(i) for i in range(len(mix))))
                    )
                    results["pipeline_" + fmt] = {
                        "seconds": elapsed,
                        "count": len(output),
                        "p95_ms": sorted(latencies)[int(0.95 * (len(latencies) - 1))] * 1000,
                        "lag_max_ms": lag,
                        "hash": digest("".join(digest(data) for data in output).encode()),
                    }
                assert generation(core) == pid

    class Gallery(GenericHtmlPlugin):
        def __init__(self, base):
            self.base = base

        async def check_updates(self, url, context):
            return UpdateSnapshot(
                url,
                tuple(UpdateCandidate(f"{self.base}/gallery/{i}", str(i), "1") for i in range(2)),
                datetime.now(UTC),
            )

        async def inspect(self, url, context):
            return DownloadManifest(
                url.rsplit("/", 1)[-1],
                tuple(
                    Chapter(
                        n + 1,
                        f"chapter{n}",
                        images=tuple(
                            ImageResource(f"{self.base}/image/{item}", index=i + 1)
                            for i, item in enumerate(("tiny", "small", "page", "page") * batch_scale)
                        ),
                    )
                    for n in range(2)
                ),
            )

        async def create_image_request(self, image, context):
            return RequestSpec(image.url, auth=AuthMode.NONE)

    async def service_benchmark():
        delay = 0.0

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                data, mime = images[self.path.rsplit("/", 1)[-1]]
                time.sleep(delay)
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            for mode in ("download", "workflow"):
                for delay_ms, fmt in ((0, "ORIGINAL"), (50, "JPEG")):
                    delay = delay_ms / 1000
                    with tempfile.TemporaryDirectory(prefix="image-worker-benchmark-") as temporary:
                        directory = Path(temporary).resolve()
                        media = {} if timeout is None else {"worker_timeout_seconds": timeout}
                        config = AppConfig.model_validate(
                            {
                                "storage": {"data_root": str(directory / "data")},
                                "plugins": {"root": str(directory / "plugins")},
                                "logging": {"console": {"enabled": False}},
                                "media": media,
                            }
                        )
                        async with RuntimeComposer(
                            config, config_root=directory, plugin_root=directory / "plugins"
                        ).compose() as service:
                            record = service.registry.records["core.generic-html"]
                            gallery = Gallery(base)
                            service.registry.acquire_site = AsyncMock(return_value=(record, gallery))
                            service.image_processor.inspect(images["tiny"][0])
                            pid = generation(service.image_processor)
                            if mode == "download":
                                elapsed, value, lag = await async_measure(
                                    partial(
                                        service.download, DownloadRequest(url=base + "/gallery/0", image_format=fmt)
                                    )
                                )
                                records = (value,)
                            else:
                                elapsed, value, lag = await async_measure(
                                    partial(
                                        service.workflow,
                                        WorkflowRequest(url=base + "/feed", image_format=fmt, workflow_retries=0),
                                    )
                                )
                                assert all(item.status == "success" for item in value.items)
                                records = tuple(item.download for item in value.items)
                            assert all(record and not record.failures for record in records)
                            files = [Path(path).read_bytes() for record in records for path in record.saved_files]
                            assert len(files) == (8 if mode == "download" else 16) * batch_scale
                            assert generation(service.image_processor) == pid
                            results[f"{mode}_{fmt}_{delay_ms}ms"] = {
                                "seconds": elapsed,
                                "count": len(files),
                                "lag_max_ms": lag,
                                "hash": digest("".join(sorted(digest(data) for data in files)).encode()),
                            }
        finally:
            await asyncio.to_thread(server.shutdown)
            server.server_close()

    with MemorySampler() as memory:
        core_benchmark()
        if not focus:
            asyncio.run(pipeline_benchmark())
            asyncio.run(service_benchmark())
    return {
        "measurements": results,
        "rss_peak_mib": max(memory.samples),
        "python": sys.version,
        "platform": platform.platform(),
        "pillow": Image.__version__,
        "fixture_sizes": {name: len(data) for name, (data, _) in images.items()},
    }


async def async_measure(function):
    stop = asyncio.Event()
    lags = []

    async def heartbeat():
        while not stop.is_set():
            target = time.perf_counter() + 0.01
            await asyncio.sleep(0.01)
            lags.append(max(0, time.perf_counter() - target))

    task = asyncio.create_task(heartbeat())
    await asyncio.sleep(0)
    start = time.perf_counter()
    try:
        value = await function()
        elapsed = time.perf_counter() - start
    finally:
        stop.set()
        await task
    return elapsed, value, max(lags, default=0) * 1000


def run_trial(command: list[str], root: Path) -> None:
    process = subprocess.Popen(command, env={**os.environ, "PYTHONPATH": str(root.resolve() / "src")})
    try:
        code = process.wait(timeout=240)
    except BaseException:
        try:
            for child in psutil.Process(process.pid).children(recursive=True):
                try:
                    child.kill()
                    child.wait(10)
                except psutil.NoSuchProcess:
                    pass
        finally:
            process.kill()
            process.wait()
        raise
    if code:
        raise subprocess.CalledProcessError(code, command)


def deadline_probe(root: Path, image_dir: Path, output: Path, pairs: int) -> None:
    """Alternate deadline-disabled/enabled calls inside the same interpreter."""
    sys.path.insert(0, str(root / "src"))
    from image_downloader.media import ImageProcessor

    data = (image_dir / "page").read_bytes()
    tiny = (image_dir / "tiny").read_bytes()
    rows = []
    for pair in range(pairs):
        row = {}
        order = (("default", None), ("timed", 120.0))
        if pair % 2:
            order = order[::-1]
        for name, timeout in order:
            start = time.perf_counter()
            with ImageProcessor(timeout_seconds=timeout) as core:
                assert core.inspect(tiny) == "image/png"
                cold = time.perf_counter() - start
                pid = core._worker_manager._worker.process.pid
                start = time.perf_counter()
                for _ in range(24):
                    assert core.inspect(data) == "image/jpeg"
                inspect_time = time.perf_counter() - start
                assert core._worker_manager._worker.process.pid == pid
                row[name] = {"cold": cold, "page_inspect": inspect_time}
        rows.append(row)
        print(f"Completed deadline pair {pair + 1}/{pairs}", flush=True)
    summary = {
        case: {
            "default_s": statistics.median(row["default"][case] for row in rows),
            "timed_s": statistics.median(row["timed"][case] for row in rows),
            "paired_percent": statistics.median((row["timed"][case] / row["default"][case] - 1) * 100 for row in rows),
        }
        for case in ("cold", "page_inspect")
    }
    output.write_text(json.dumps({"summary": summary, "pairs": rows}, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pairs", type=int, default=10)
    parser.add_argument("--resume", action="store_true", help="Reuse only complete pairs in the same experiment")
    parser.add_argument("--focus", action="store_true", help="Repeat the preservation cases and isolate IPC cost")
    parser.add_argument("--deadline-probe", action="store_true", help="Measure deadline overhead in one interpreter")
    parser.add_argument("--batch-scale", type=int, default=1, help="Multiply pipeline and HTTP image counts")
    parser.add_argument("--child", type=Path)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--fixtures", type=Path)
    args = parser.parse_args()
    if args.deadline_probe:
        assert args.candidate and args.fixtures
        deadline_probe(args.candidate.resolve(), args.fixtures.resolve(), args.output.resolve(), args.pairs)
        return
    if args.child:
        assert args.fixtures
        result = benchmark_child(
            args.child.resolve(), args.fixtures.resolve(), args.timeout, args.focus, args.batch_scale
        )
        args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return
    assert args.baseline and args.candidate
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    image_dir = args.fixtures.resolve() if args.fixtures else output / "fixtures"
    fixtures(image_dir)
    variants = (
        ("baseline", args.baseline, None),
        ("candidate", args.candidate, None),
        ("timed", args.candidate, 120.0),
    )
    all_results = []
    for pair in range(args.pairs):
        ordered = variants[pair % 3 :] + variants[: pair % 3]
        row = {}
        complete = args.resume and all((output / f"{pair:02}_{name}.json").exists() for name, _, _ in variants)
        for name, root, timeout in ordered:
            path = output / f"{pair:02}_{name}.json"
            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--child",
                str(root.resolve()),
                "--fixtures",
                str(image_dir),
                "--output",
                str(path),
                "--batch-scale",
                str(args.batch_scale),
            ]
            if timeout is not None:
                command += ["--timeout", str(timeout)]
            if args.focus:
                command.append("--focus")
            if not complete:
                path.unlink(missing_ok=True)
                run_trial(command, root)
            row[name] = json.loads(path.read_text(encoding="utf-8"))
        for case, base in row["baseline"]["measurements"].items():
            for name in ("candidate", "timed"):
                assert row[name]["measurements"][case].get("hash") == base.get("hash"), (case, name)
        all_results.append(row)
        print(f"Completed pair {pair + 1}/{args.pairs}", flush=True)
    summary = {}
    for case in all_results[0]["baseline"]["measurements"]:
        baseline = [row["baseline"]["measurements"][case]["seconds"] for row in all_results]
        summary[case] = {"baseline_s": statistics.median(baseline)}
        for name in ("candidate", "timed"):
            current = [row[name]["measurements"][case]["seconds"] for row in all_results]
            summary[case][name + "_s"] = statistics.median(current)
            summary[case][name + "_paired_percent"] = statistics.median(
                (new / old - 1) * 100 for old, new in zip(baseline, current, strict=True)
            )
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
