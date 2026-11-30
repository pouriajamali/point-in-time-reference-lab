"""Check the sealed TimeLeak kit and reproduce its fixed offline references."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile


KIT_SHA256 = "011fc84f72566d5160272d895bd5eec04fb608a91eea572780ee3bfe19d71435"
CAPTURE_SHA256 = "37b81c8aa8c35fc818832f1adab8f43d1c90299bb2ee2094fbae61dec19cbe6d"
RECIPES = {
    "pipeline": "10df290d21b01cfff814d02a274879b835bb573ff998778a28c829cc3b7bf773",
    "temporal": "08ef24fe9580225de4e74fbc7748cbda90c9057ed50de557112f298e879cf19b",
    "pipeline-null": "67b1d194eaf9da7408278dbd2c0d62022cd6657536c2bcd1a1e02abfce3e3588",
}
ADMISSION = {
    "valid": ("ADMIT", 0, "87f092ec5ee5adec0944d5d7a17dac7ae6d95e74c6c24c9218e0d0ff155d3143"),
    "unknown-rights": ("HOLD", 2, "3a06945d835649ad17cdaf72bbd681c00f49ea374fa274f4c1d8a4f0a99c1edb"),
    "unknown-grid": ("HOLD", 2, "bfa7967a800bbb5efa111a210bbbf1133ef12f95ca20dc161999352bbc1d0133"),
    "reorg-unknown-grid": ("REJECT", 2, "454b865f7a3cbb870d9647f28b594055c351c91223df035c080d61bd44db3914"),
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reproduce(archive, recorded_capture, output):
    require(sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 13), "Use CPython 3.13.")
    require(digest(archive) == KIT_SHA256, "TimeLeak kit SHA-256 mismatch.")
    require(digest(recorded_capture) == CAPTURE_SHA256, "Recorded native capture SHA-256 mismatch.")
    output.mkdir(parents=True)
    temp = output / "tmp"
    temp.mkdir()
    environment = dict(os.environ, TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp))
    # Extract only the exact, hash-pinned release bytes.
    with zipfile.ZipFile(archive) as sealed:
        sealed.extractall(output / "source")
    kit = output / "source/timeleak"

    def run(*arguments, code=0):
        command = [sys.executable, "-I", "-S", "-B", str(kit / "timeleak.py"), *map(str, arguments)]
        proc = subprocess.run(command, cwd=kit, env=environment, capture_output=True, timeout=45)
        require(proc.returncode == code, f"{arguments[0]} returned {proc.returncode}: {proc.stderr.decode(errors='replace')}")
        return json.loads(proc.stdout)

    recipes = {}
    for name, expected in RECIPES.items():
        recipe = kit / f"fixtures/{name}.recipe.json"
        result = output / name
        repeated = output / f"{name}-reproduced"
        run("run", "--recipe", recipe, "--out", result)
        verified = run("verify", "--recipe", recipe, "--run", result)
        reproduction = run("reproduce", "--recipe", recipe, "--run", result, "--out", repeated)
        actual = digest(result / "result.json")
        require(verified["status"] == reproduction["status"] == "MATCH", f"{name}: verification or replay mismatch.")
        require(actual == expected == digest(repeated / "result.json"), f"{name}: output digest mismatch.")
        recipes[name] = {"expectedSha256": expected, "actualSha256": actual, "reproduction": "MATCH"}

    admission = {}
    for name, (outcome, code, expected) in ADMISSION.items():
        fixtures = kit / "fixtures/admission"
        result = output / f"admission-{name}"
        observed = run("admit", "--dataset", fixtures / f"{name}.jsonl", "--profile", fixtures / f"{name}.profile.json",
                       "--ack-declaration", "--out", result, code=code)
        actual = digest(result / "assessment.json")
        require(observed["outcome"] == outcome and actual == expected, f"{name}: admission mismatch.")
        admission[name] = {"expectedOutcome": outcome, "actualOutcome": observed["outcome"], "exitCode": code,
                           "expectedSha256": expected, "actualSha256": actual}

    comparison = run("compare-native", "--capture", recorded_capture, "--out", output / "comparison")
    require(comparison["status"] == "MATCH" and comparison["stepCount"] == 37, "Recorded frames mismatched the oracle.")
    receipt = {"state": "MATCH", "kitSha256": KIT_SHA256, "recipes": recipes, "admission": admission,
               "recordedNativeComparison": {"matchedFrames": 37, "captureSha256": CAPTURE_SHA256,
                                            "nativeExecutionInThisReplay": False}}
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("MATCH: 3 recipes, 4 admission cases, 37 recorded native frames.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, required=True)
    parser.add_argument("--capture", type=Path, default=Path(__file__).with_name("native-capture.json"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reproduce(args.kit.resolve(strict=True), args.capture.resolve(strict=True), args.out.resolve())
