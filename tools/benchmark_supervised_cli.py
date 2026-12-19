"""Paired CLI performance comparison using the signed supervision regression fixture.

Requires the project's development dependencies and psutil. All traffic is loopback.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import PIL
import psutil
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests/v3"))
sys.path.insert(0, str(ROOT / "tests/v3/application"))

HEARTBEAT = """\
import asyncio, json, os, threading, time
from pathlib import Path
_run = asyncio.run

def run(coroutine, *args, **kwargs):
    async def instrument():
        delay = []
        async def heartbeat():
            while True:
                start = time.perf_counter()
                await asyncio.sleep(.01)
                delay.append(max(0, time.perf_counter() - start - .01))
        task = asyncio.create_task(heartbeat())
        try:
            return await coroutine
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            directory = Path(os.environ['SUPERVISION_HEARTBEAT'])
            path = directory / f'{os.getpid()}-{threading.get_ident()}.json'
            path.write_text(json.dumps({'max_ms': max(delay, default=0) * 1000, 'samples': len(delay)}))
    return _run(instrument(), *args, **kwargs)

asyncio.run = run
"""


def image_bytes(size, format_):
    rng = random.Random(17)
    image = Image.frombytes("RGB", size, rng.randbytes(size[0] * size[1] * 3))
    output = io.BytesIO()
    image.save(output, format_, **({"compress_level": 0} if format_ == "PNG" and size[0] >= 3000 else {}))
    return output.getvalue()


def source_digest(root):
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix in {".py", ".yaml", ".dat", ".txt"} and "__pycache__" not in path.parts:
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


CASES = {
    "tiny_download": ((64, 64), "PNG", 2, ("a",), False, 0, "download", "ORIGINAL", 2),
    "page_workflow": ((1280, 1920), "JPEG", 4, tuple("abcdefgh"), False, 0, "workflow", "ORIGINAL", 2),
    "page_http_encode": ((1280, 1920), "JPEG", 8, ("a", "b", "c"), False, 0.05, "workflow", "JPEG", 2),
    "transform_workflow": ((768, 1024), "JPEG", 8, ("a", "b", "c"), True, 0.05, "workflow", "ORIGINAL", 4),
    "large_payload": ((3500, 3500), "PNG", 2, ("a",), False, 0, "download", "ORIGINAL", 2),
}
VARIANTS = ["baseline", "direct", "supervised", "timed"]
BASELINE_VARIANTS = {"baseline", "baseline_supervised"}
SUPERVISED_VARIANTS = {"supervised", "timed", "baseline_supervised"}


def trial(config, src, origin, case, variant, trial_name, root):
    settings = json.loads(config.read_text(encoding="utf-8"))
    data = root / trial_name
    settings["storage"]["data_root"] = str(data)
    settings["output"] = {"image_format": case[7]}
    settings["media"] = {"transform_workers": case[8]}
    settings["download"]["image_concurrency_per_chapter"] = case[8]
    if variant == "baseline":
        settings["plugins"] = {"root": settings["plugins"]["root"]}
    else:
        settings["plugins"].update(
            execution_mode="in_process" if variant == "direct" else "supervised",
            hook_timeout_seconds=120 if variant == "timed" else None,
            transform_timeout_seconds=120 if variant == "timed" else None,
        )
    command_config = config.parent / (trial_name + ".yaml")
    command_config.write_text(json.dumps(settings), encoding="utf-8")
    telemetry = root / (trial_name + "-heartbeat")
    telemetry.mkdir()
    command = case[6]
    args = [
        sys.executable,
        "-m",
        "image_downloader",
        command,
        origin + ("/feed" if command == "workflow" else "/a"),
        "--config",
        str(command_config),
        "--json",
    ]
    if command == "workflow":
        args.extend(("--workflow-retries", "0"))
    started = time.perf_counter()
    process = subprocess.Popen(
        args,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(root.parent / "instrument"), str(src))),
            "SUPERVISION_HEARTBEAT": str(telemetry),
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
    )
    owner = psutil.Process(process.pid)
    rss, cpu = 0, {}
    while True:
        try:
            processes = [owner, *owner.children(recursive=True)]
        except psutil.Error:
            processes = []
        current = 0
        for child in processes:
            try:
                current += child.memory_info().rss
                times = child.cpu_times()
                cpu[child.pid] = times.user + times.system
            except psutil.Error:
                continue
        rss = max(rss, current)
        try:
            stdout, stderr = process.communicate(timeout=0.05)
            break
        except subprocess.TimeoutExpired:
            if time.perf_counter() - started > 180:
                process.kill()
                process.communicate()
                raise RuntimeError(f"benchmark timed out: {trial_name}") from None
    elapsed = time.perf_counter() - started
    if process.returncode:
        raise RuntimeError(f"benchmark failed {trial_name}: {stdout} {stderr}")
    payload = json.loads(stdout)
    assert payload["exit_code"] == 0
    profile = data / "profiles/default"
    files = sorted(p for p in (profile / "downloads").rglob("*") if p.suffix in {".png", ".jpg", ".jpeg", ".webp"})
    assert len(files) == case[2] * len(case[3]), (trial_name, len(files))
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
    debug = (profile / "logs/debug.log").read_text(encoding="utf-8")
    workers = debug.count("event=plugin_worker_started")
    assert workers == (1 if variant in SUPERVISED_VARIANTS else 0), (trial_name, workers)
    from datetime import datetime

    durations = []
    for journal in (profile / "logs/workflow").glob("*.jsonl"):
        starts = {}
        for line in journal.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record["event"] == "url_started":
                starts[record["url"]] = datetime.fromisoformat(record["timestamp"])
            elif record["event"] == "url_finished":
                durations.append((datetime.fromisoformat(record["timestamp"]) - starts[record["url"]]).total_seconds())
    heartbeats = [json.loads(p.read_text()) for p in telemetry.glob("*.json")]
    # These per-trial output trees are created solely for this benchmark. Keep
    # their hashes and timing evidence, and avoid retaining gigabytes of images.
    if data.resolve().parent != root.resolve():
        raise RuntimeError("benchmark output escaped its case directory")
    shutil.rmtree(data)
    return {
        "seconds": elapsed,
        "rss_mib": rss / 2**20,
        "cpu_seconds_sampled": sum(cpu.values()),
        "hashes": hashes,
        "workers_started": workers,
        "images": len(files),
        "url_seconds": durations,
        "heartbeat_max_ms": max((h["max_ms"] for h in heartbeats), default=None),
    }


def main():
    from test_supervised_cli import configure

    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES), default=list(CASES))
    parser.add_argument("--variants", nargs="+", choices=[*VARIANTS, "baseline_supervised"], default=VARIANTS)
    args = parser.parse_args()
    if "baseline" not in args.variants or len(set(args.variants)) != len(args.variants):
        parser.error("variants must be unique and include baseline")
    args.baseline = args.baseline.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    instrument = args.output / "instrument"
    instrument.mkdir(exist_ok=True)
    (instrument / "sitecustomize.py").write_text(HEARTBEAT, encoding="utf-8")
    output = args.output / "results.json"
    digests = {"baseline": source_digest(args.baseline), "modified": source_digest(ROOT / "src")}
    results = {
        "baseline": str(args.baseline),
        "python": sys.version,
        "pillow": PIL.__version__,
        "platform": platform.platform(),
        "logical_cpus": os.cpu_count(),
        "source_digests": digests,
        "variants": args.variants,
        "cases": {},
    }
    if output.exists():
        results = json.loads(output.read_text(encoding="utf-8"))
        if results["source_digests"] != digests:
            raise ValueError("benchmark sources changed; use a new output directory")
        if results.get("variants", VARIANTS) != args.variants:
            raise ValueError("benchmark variants changed; use a new output directory")
    for name in args.cases:
        case = CASES[name]
        data = image_bytes(case[0], case[1])
        group = results["cases"].setdefault(name, {"size": case[0], "bytes": len(data), "trials": []})
        first = len(group["trials"])
        if first >= args.repeats:
            continue

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self, case=case, data=data):
                time.sleep(case[5])
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg" if case[1] == "JPEG" else "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                from tempfile import mkdtemp

                root = Path(mkdtemp(prefix=f"{name}-{first:02d}-", dir=args.output))
                config = configure(root, origin, timeout=None, images=case[2], targets=case[3], transform=case[4])
                for variant in args.variants:
                    trial(
                        config,
                        args.baseline if variant in BASELINE_VARIANTS else ROOT / "src",
                        origin,
                        case,
                        variant,
                        "warmup-" + variant,
                        root,
                    )
                for index in range(first, args.repeats):
                    offset = index % len(args.variants)
                    variants = args.variants[offset:] + args.variants[:offset]
                    batch = {}
                    for variant in variants:
                        batch[variant] = trial(
                            config,
                            args.baseline if variant in BASELINE_VARIANTS else ROOT / "src",
                            origin,
                            case,
                            variant,
                            f"{index:02d}-{variant}",
                            root,
                        )
                    assert all(v["hashes"] == batch["baseline"]["hashes"] for v in batch.values()), name
                    group["trials"].append(batch)
                    temporary = output.with_suffix(".tmp")
                    temporary.write_text(json.dumps(results, indent=2), encoding="utf-8")
                    temporary.replace(output)
                    print(name, index + 1, {k: round(v["seconds"], 3) for k, v in batch.items()}, flush=True)
                print(
                    name,
                    "median",
                    {v: statistics.median(b[v]["seconds"] for b in group["trials"]) for v in args.variants},
                    flush=True,
                )
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
