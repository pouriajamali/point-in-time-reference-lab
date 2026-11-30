"""Capture the existing TimeLeak plan against a fresh owned PostgreSQL database."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time



def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def wait_for(target, process, seconds):
    limit = time.monotonic() + seconds
    while not target.is_file():
        check(process.poll() is None, "Owned fixture exited before expected signal")
        check(time.monotonic() < limit, "Owned fixture deadline")
        time.sleep(0.05)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def capture(cli, fixtures, kit, plan_file, baseline, output):
    check(hasattr(os, "getuid") and os.getuid() != 0, "A non-root Linux lab user is required")
    sys.path.insert(0, str(kit))
    from tl_compare import compare_files, plan
    from tl_common import canonical, read_bytes, read_json, sha
    output.mkdir(mode=0o700)
    temp = output / "tmp"
    temp.mkdir(mode=0o700)
    corpus = kit / "fixtures/native-comparison-corpus.json"
    original_plan = read_bytes(plan_file)
    specification = plan(read_json(corpus), sha(read_bytes(corpus)))
    check(original_plan == canonical(specification), "Existing 37-step plan changed")
    check(len(specification["steps"]) == 37, "Unexpected capture plan size")
    env = os.environ.copy()
    for name in ("REFERENCE_LAB_DB", "REFERENCE_LAB_PAUSE", "REFERENCE_LAB_HOOK_DIR"):
        env.pop(name, None)
    env.update(TMPDIR=str(temp), DOTNET_PROCESSOR_COUNT="2", DOTNET_EnableDiagnostics="0")
    host_dir = output / "pg-host"
    api = None
    captures = []
    with (output / "postgreSQL.private.log").open("xb") as host_log, (output / "api.private.log").open("xb") as api_log:
        host = subprocess.Popen([sys.executable, str(baseline / "tools/pg_host.py"), "--fixtures", str(fixtures),
                                 "--out", str(host_dir)], env=env, cwd=baseline, stdout=host_log, stderr=subprocess.STDOUT)
        try:
            wait_for(host_dir / "ready.json", host, 90)
            env["REFERENCE_LAB_DB"] = read_json(host_dir/"connection.private.json")["connection"]
            init = subprocess.run([str(cli), "init"], cwd=cli.parent, env=env, capture_output=True, timeout=20)
            check(init.returncode == 0 and json.loads(init.stdout)["status"] == "INITIALIZED_FRESH", "Fresh native database required")
            port = free_port()
            api = subprocess.Popen([str(cli), "serve", str(port)], cwd=cli.parent, env=env,
                                   stdout=api_log, stderr=subprocess.STDOUT)
            until = time.monotonic() + 20
            while True:
                check(api.poll() is None and time.monotonic() < until, "Owned API readiness deadline")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                        break
                except OSError:
                    time.sleep(0.05)
            address = f"http://127.0.0.1:{port}"
            cli_env = env.copy()
            cli_env.pop("REFERENCE_LAB_DB")
            corrections = output / "correction-inputs"
            corrections.mkdir()
            for index, step in enumerate(specification["steps"], 1):
                request = step["request"]
                arguments = list(request["argumentsAfterUrl"])
                if request["command"] == "ingest":
                    path = corrections / f"{index:02d}.json"
                    path.write_bytes(canonical(request["correctionInput"]))
                    arguments.append(str(path))
                result = subprocess.run([str(cli), request["command"], address, *arguments], cwd=cli.parent,
                                        env=cli_env, capture_output=True, timeout=20)
                check(max(len(result.stdout), len(result.stderr)) <= 32768, "Capture frame exceeds 32 KiB")
                captures.append({"stepId": step["stepId"], "requestSha256": step["requestSha256"],
                                 "exitCode": result.returncode, "stdout": result.stdout.decode("utf-8"),
                                 "stderr": result.stderr.decode("utf-8")})
        finally:
            if api is not None:
                if api.poll() is None:
                    api.terminate()
                try:
                    api.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    api.kill()
                    api.wait(timeout=10)
            if host.poll() is None:
                command = host_dir / "shutdown.partial"
                command.write_bytes(canonical({"id": "timeleakshutdown", "action": "shutdown"}))
                command.rename(host_dir / "control.json")
                host.wait(timeout=45)
            check(host.returncode == 0, "PostgreSQL fixture cleanup did not succeed")
    capture_file = output / "capture.json"
    capture_file.write_bytes(canonical({
        "schema": "timeleak.native-capture/v1", "baselineCommit": specification["baselineCommit"],
        "planSha256": sha256(original_plan).hexdigest(),
        "producer": {"kind": "EXTERNAL_CAPTURE", "label": "reference-lab-linux-postgresql18"},
        "steps": captures,
    }))
    result = compare_files(corpus, capture_file, output / "comparison")
    if result["status"] != "MATCH":
        print(json.dumps([row for row in result["results"] if row["status"] != "MATCH"]))
    check(result["status"] == "MATCH", "Real CLI capture differed from the TimeLeak plan")
    print(json.dumps({"status": result["status"], "nativeFrames": result["stepCount"],
                      "captureSha256": result["captureSha256"], "ownedCleanup": "PASS"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kit", type=Path, required=True, help="Extracted, verified TimeLeak kit directory")
    parser.add_argument("--plan", type=Path, required=True, help="capture-plan.json from the kit")
    parser.add_argument("--baseline", type=Path, required=True, help="Exact reference-core checkout")
    args = parser.parse_args()
    capture(args.cli.resolve(strict=True), args.fixtures.resolve(strict=True), args.kit.resolve(strict=True),
            args.plan.resolve(strict=True), args.baseline.resolve(strict=True), args.out.resolve())
