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
            temporary = path.with_suffix('.tmp')
            temporary.write_text(json.dumps({'max_ms': max(delay, default=0) * 1000, 'samples': len(delay)}))
            temporary.replace(path)
    return _run(instrument(), *args, **kwargs)

asyncio.run = run
"""

SESSION_TELEMETRY = """\
import atexit
from image_downloader.credentials.keyring import MasterKeyStore
from image_downloader.credentials.vault import CredentialVault
from image_downloader.storage.auth_sessions import AuthSessionStore

KEYS = Path(os.environ['AUTH_BENCH_KEYS'])
def read_key(self, vault, key):
    path = KEYS / (vault + '-' + key)
    return path.read_bytes() if path.exists() else None
MasterKeyStore.get = read_key
MasterKeyStore.create = lambda self, vault, key, value: (KEYS / (vault + '-' + key)).write_bytes(value)
MasterKeyStore.delete = lambda self, vault, key: (KEYS / (vault + '-' + key)).unlink(missing_ok=True)

delta = AuthSessionStore.persist_delta
write = CredentialVault.write_locked
metrics = {'delta_calls': 0, 'delta_seconds': 0.0, 'writes': 0, 'write_seconds': 0.0}
def persist(self, *args, **kwargs):
    start = time.perf_counter()
    try:
        return delta(self, *args, **kwargs)
    finally:
        metrics['delta_calls'] += 1
        metrics['delta_seconds'] += time.perf_counter() - start
def write_session(self, profile, purpose, data):
    start = time.perf_counter()
    result = write(self, profile, purpose, data)
    if purpose == 'auth_sessions':
        metrics['writes'] += 1
        metrics['write_seconds'] += time.perf_counter() - start
    return result
AuthSessionStore.persist_delta = persist
CredentialVault.write_locked = write_session
@atexit.register
def report_sessions():
    path = Path(os.environ['SUPERVISION_HEARTBEAT']) / f'auth-{os.getpid()}.json'
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(metrics))
    temporary.replace(path)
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
AUTH_CASES = {
    "auth_stable_workflow": "stable",
    "auth_login_workflow": "login",
    "auth_rotating_workflow": "rotate",
}
for case_name in AUTH_CASES:
    CASES[case_name] = CASES["page_workflow"]
VARIANTS = ["baseline", "direct", "supervised", "timed"]
BASELINE_VARIANTS = {"baseline", "baseline_supervised"}
CHECKPOINT_VARIANTS = {"checkpoint_direct", "checkpoint_supervised"}
SUPERVISED_VARIANTS = {"supervised", "timed", "baseline_supervised", "checkpoint_supervised"}


class FileKeys:
    """Artificial keyring for reproducible multi-process benchmark sessions."""

    def __init__(self, path):
        self.path = path

    def get(self, vault, key):
        path = self.path / (vault + "-" + key)
        return path.read_bytes() if path.exists() else None

    def create(self, vault, key, value):
        (self.path / (vault + "-" + key)).write_bytes(value)

    def delete(self, vault, key):
        (self.path / (vault + "-" + key)).unlink(missing_ok=True)


def prepare_auth_trial(config, data, origin, keys, pattern):
    import httpx
    from test_supervised_cli import PLUGIN

    from image_downloader.configuration.runtime_loading import load_runtime_configuration
    from image_downloader.credentials.vault import CredentialVault
    from image_downloader.storage.auth_sessions import AuthSessionStore

    runtime = load_runtime_configuration(config)
    session_id = runtime.binding_for(PLUGIN, origin + "/a").session_id(runtime.selected_profile, PLUGIN)
    store = AuthSessionStore(CredentialVault(data, keys=FileKeys(keys)).profile(runtime.selected_profile))
    if pattern == "stable":
        cookies = httpx.Cookies()
        cookies.set("session", "seed", domain="127.0.0.1", path="/")
        store.replace(session_id, cookies.jar)
    return store, session_id


def auth_measurement(telemetry, auth_trial, auth_pattern, case, variant, request_log, trial_name):
    records = [json.loads(p.read_text()) for p in telemetry.glob("auth-*.json")]
    assert records, trial_name
    result = {key: sum(r[key] for r in records) for key in records[0]}
    result["logins"] = request_log.count("/login")
    if auth_trial is None:
        assert result["writes"] == result["logins"] == 0, (trial_name, result)
        return result
    store, session_id = auth_trial
    expected_session = {"stable": "seed", "login": "login", "rotate": "target-" + case[3][-1]}[auth_pattern]
    assert {cookie.name: cookie.value for cookie in store.load(session_id)} == {"session": expected_session}
    expected_writes = 0 if auth_pattern == "stable" else 1
    if auth_pattern == "rotate" and variant in CHECKPOINT_VARIANTS:
        expected_writes = len(case[3]) + 1
    assert result["writes"] == expected_writes, (trial_name, result, expected_writes)
    assert result["logins"] == (0 if auth_pattern == "stable" else 1), (trial_name, result)
    return result


def trial_config(config, data, case, variant, trial_name):
    settings = json.loads(config.read_text(encoding="utf-8"))
    settings["storage"]["data_root"] = str(data)
    settings["output"] = {"image_format": case[7]}
    settings["media"] = {"transform_workers": case[8]}
    settings["download"]["image_concurrency_per_chapter"] = case[8]
    if variant in CHECKPOINT_VARIANTS:
        settings["storage"]["auth_session_save_timing"] = "operation_boundary"
    if variant == "baseline":
        settings["plugins"] = {"root": settings["plugins"]["root"]}
    else:
        settings["plugins"].update(
            execution_mode="supervised" if variant in SUPERVISED_VARIANTS else "in_process",
            hook_timeout_seconds=120 if variant == "timed" else None,
            transform_timeout_seconds=120 if variant == "timed" else None,
        )
    command_config = config.parent / (trial_name + ".yaml")
    command_config.write_text(json.dumps(settings), encoding="utf-8")
    return command_config


def trial_environment(
    src, root, trial_name, telemetry, config, data, origin, session_benchmark, auth_pattern, request_log
):
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join((str(root.parent / "instrument"), str(src))),
        "SUPERVISION_HEARTBEAT": str(telemetry),
    }
    auth_trial = None
    if session_benchmark:
        keys = root / (trial_name + "-keys")
        keys.mkdir()
        env["AUTH_BENCH_KEYS"] = str(keys)
        if auth_pattern is not None:
            auth_trial = prepare_auth_trial(config, data, origin, keys, auth_pattern)
        request_log.clear()
    return env, auth_trial


def trial(
    config, src, origin, case, variant, trial_name, root, *,
    session_benchmark=False, auth_pattern=None, request_log=None,
):
    data = root / trial_name
    command_config = trial_config(config, data, case, variant, trial_name)
    telemetry = root / (trial_name + "-heartbeat")
    telemetry.mkdir()
    env, auth_trial = trial_environment(
        src, root, trial_name, telemetry, command_config, data, origin, session_benchmark, auth_pattern, request_log
    )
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
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
    )
    owner = psutil.Process(process.pid)
    rss, cpu = 0, {}
    rss_components = {}
    peak_components = {}
    while True:
        try:
            processes = [owner, *owner.children(recursive=True)]
        except psutil.Error:
            processes = []
        current = {}
        for child in processes:
            try:
                memory = child.memory_info().rss
                current[child.pid] = memory
                rss_components[child.pid] = max(rss_components.get(child.pid, 0), memory)
                times = child.cpu_times()
                cpu[child.pid] = times.user + times.system
            except psutil.Error:
                continue
        if sum(current.values()) > rss:
            rss = sum(current.values())
            peak_components = current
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
    heartbeats = [json.loads(p.read_text()) for p in telemetry.glob("*.json") if not p.name.startswith("auth-")]
    authentication = (
        auth_measurement(telemetry, auth_trial, auth_pattern, case, variant, request_log, trial_name)
        if session_benchmark else {}
    )
    # These per-trial output trees are created solely for this benchmark. Keep
    # their hashes and timing evidence, and avoid retaining gigabytes of images.
    if data.resolve().parent != root.resolve():
        raise RuntimeError("benchmark output escaped its case directory")
    shutil.rmtree(data)
    return {
        "seconds": elapsed,
        "rss_mib": rss / 2**20,
        "rss_parent_mib": rss_components.get(process.pid, 0) / 2**20,
        "rss_child_peaks_mib": [v / 2**20 for pid, v in rss_components.items() if pid != process.pid],
        "rss_parent_at_peak_mib": peak_components.get(process.pid, 0) / 2**20,
        "rss_children_at_peak_mib": [v / 2**20 for pid, v in peak_components.items() if pid != process.pid],
        "cpu_seconds_sampled": sum(cpu.values()),
        "hashes": hashes,
        "workers_started": workers,
        "images": len(files),
        "url_seconds": durations,
        "heartbeat_max_ms": max((h["max_ms"] for h in heartbeats), default=None),
        **({"authentication": authentication} if session_benchmark else {}),
    }


def main():
    from test_supervised_cli import configure

    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES), default=[n for n in CASES if n not in AUTH_CASES])
    parser.add_argument(
        "--variants", nargs="+", choices=[*VARIANTS, "baseline_supervised", *sorted(CHECKPOINT_VARIANTS)],
        default=VARIANTS,
    )
    args = parser.parse_args()
    if "baseline" not in args.variants or len(set(args.variants)) != len(args.variants):
        parser.error("variants must be unique and include baseline")
    args.baseline = args.baseline.resolve()
    args.output = args.output.resolve()
    session_benchmark = bool(CHECKPOINT_VARIANTS.intersection(args.variants) or AUTH_CASES.keys() & set(args.cases))
    args.output.mkdir(parents=True, exist_ok=True)
    instrument = args.output / "instrument"
    instrument.mkdir(exist_ok=True)
    (instrument / "sitecustomize.py").write_text(
        HEARTBEAT + (SESSION_TELEMETRY if session_benchmark else ""), encoding="utf-8"
    )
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
        auth_pattern = AUTH_CASES.get(name)
        data = image_bytes(case[0], case[1])
        group = results["cases"].setdefault(name, {"size": case[0], "bytes": len(data), "trials": []})
        first = len(group["trials"])
        if first >= args.repeats:
            continue

        request_log = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self, case=case, data=data, auth_pattern=auth_pattern, request_log=request_log):
                request_log.append(self.path)
                time.sleep(case[5])
                is_auth = auth_pattern is not None and (self.path == "/login" or self.path.endswith("/session"))
                body = b"ok" if is_auth else data
                self.send_response(200)
                content_type = "text/plain" if is_auth else ("image/jpeg" if case[1] == "JPEG" else "image/png")
                self.send_header("Content-Type", content_type)
                if self.path == "/login" and auth_pattern is not None:
                    self.send_header("Set-Cookie", "session=login; Path=/")
                elif auth_pattern == "rotate" and self.path.endswith("/session"):
                    self.send_header("Set-Cookie", f"session=target-{self.path.split('/')[1]}; Path=/")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                from tempfile import mkdtemp

                root = Path(mkdtemp(prefix=f"{name}-{first:02d}-", dir=args.output))
                config = configure(
                    root, origin, timeout=None, images=case[2], targets=case[3], transform=case[4],
                    sessions=auth_pattern is not None, persistence="persistent", login_once=auth_pattern is not None,
                    feed_session=auth_pattern == "rotate",
                )
                for variant in args.variants:
                    trial(
                        config,
                        args.baseline if variant in BASELINE_VARIANTS else ROOT / "src",
                        origin,
                        case,
                        variant,
                        "warmup-" + variant,
                        root,
                        session_benchmark=session_benchmark,
                        auth_pattern=auth_pattern,
                        request_log=request_log,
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
                            session_benchmark=session_benchmark,
                            auth_pattern=auth_pattern,
                            request_log=request_log,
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
