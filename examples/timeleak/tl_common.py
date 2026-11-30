"""Bounded offline artifact helpers. No network, native process or SDK launcher."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from datetime import datetime, timezone

VERSION = "1.1.0"
BASE_COMMIT = "72d1225c304fb2bd963a41364fbc90b06c90875a"
HERE = Path(__file__).resolve().parent
JSON_CAP = 1024 * 1024
ROW_CAP = 4096
DATA_CAP = 2 * 1024 * 1024
MAX_ROWS = 4096
SHA_RE = re.compile(r"[a-f0-9]{64}\Z")
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
TIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{6})?Z\Z")


class Problem(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def need(condition: bool, code: str) -> None:
    if not condition:
        raise Problem(code)


def fields(value: object, names: str) -> dict:
    need(type(value) is dict and set(value) == set(names.split()), "FIELDS_INVALID")
    return value


def integer(value: object, low: int = 0, high: int = 2**63 - 1) -> int:
    need(type(value) is int and low <= value <= high, "INTEGER_INVALID")
    return value


def text(value: object, maximum: int = 256) -> str:
    need(type(value) is str and 0 < len(value) <= maximum and not any(ord(c) < 32 for c in value), "TEXT_INVALID")
    return value


def identity(value: object) -> str:
    need(type(value) is str and ID_RE.fullmatch(value) is not None, "ID_INVALID")
    return value


def digest(value: object) -> str:
    need(type(value) is str and SHA_RE.fullmatch(value) is not None, "DIGEST_INVALID")
    return value


def instant(value: object, *, whole_seconds: bool = False) -> datetime:
    need(type(value) is str and TIME_RE.fullmatch(value) is not None, "TIME_INVALID")
    need(not whole_seconds or len(value) == 20, "WHOLE_SECONDS_REQUIRED")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise Problem("TIME_INVALID") from exc
    need(datetime(2000, 1, 1, tzinfo=timezone.utc) <= result <= datetime(2100, 1, 1, tzinfo=timezone.utc), "TIME_RANGE")
    return result


def normalize_time(value: str) -> str:
    return instant(value).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")


def _pairs(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        need(key not in result, "DUPLICATE_KEY")
        result[key] = value
    return result


def _constant(_: str) -> None:
    raise Problem("NONFINITE_JSON")


def parse_json(raw: bytes, cap: int = JSON_CAP) -> object:
    need(len(raw) <= cap and not raw.startswith(b"\xef\xbb\xbf"), "JSON_BYTES_OR_BOM")
    try:
        result = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_pairs, parse_constant=_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Problem("JSON_INVALID") from exc
    stack = [(result, 0)]
    while stack:
        value, depth = stack.pop()
        need(depth <= 12, "JSON_DEPTH")
        if isinstance(value, dict):
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
        elif isinstance(value, str):
            need(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), "JSON_SURROGATE")
    return result


def no_links(path: Path) -> None:
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            st = part.lstat()
            need(not stat.S_ISLNK(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & 0x400), "LINK_OR_REPARSE_POINT")


def asset(root: Path, relative: str) -> Path:
    text(relative, 240)
    name = PurePosixPath(relative)
    need(not name.is_absolute() and "\\" not in relative and ":" not in relative
         and all(p not in ("", ".", "..") for p in relative.split("/")), "ASSET_PATH_INVALID")
    root = Path(root).absolute()
    path = root.joinpath(*name.parts)
    no_links(path)
    need(path.resolve().is_relative_to(root.resolve()), "ASSET_PATH_ESCAPE")
    return path


def read_bytes(path: Path, cap: int = JSON_CAP) -> bytes:
    path = Path(path).absolute()
    no_links(path)
    before = path.stat()
    need(stat.S_ISREG(before.st_mode) and before.st_size <= cap, "FILE_TYPE_OR_CAP")
    with path.open("rb") as stream:
        raw = stream.read(cap + 1)
    after = path.stat()
    need(len(raw) <= cap and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
         == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns), "INPUT_CHANGED")
    return raw


def read_json(path: Path, cap: int = JSON_CAP) -> object:
    return parse_json(read_bytes(path, cap), cap)


def fresh_output(path: Path, inputs: tuple[Path, ...] = ()) -> Path:
    path = Path(path).absolute()
    no_links(path)
    for source in inputs:
        resolved = Path(source).resolve()
        need(path.resolve() != resolved and not resolved.is_relative_to(path.resolve()), "OUTPUT_OVERLAPS_INPUT")
    need(not path.exists(), "OUTPUT_ALREADY_EXISTS")
    path.mkdir(parents=True, exist_ok=False)
    return path


def write_new(path: Path, raw: bytes, cap: int = JSON_CAP) -> None:
    need(len(raw) <= cap, "OUTPUT_CAP")
    no_links(path)
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def write_json(path: Path, value: object, cap: int = JSON_CAP) -> None:
    write_new(path, canonical(value), cap)


def recheck(path: Path, expected: str, cap: int = JSON_CAP) -> None:
    need(sha(read_bytes(path, cap)) == expected, "INPUT_CHANGED")


def migration(value: dict, kind: str) -> tuple[dict, dict]:
    """Only a named v0 -> v1 metadata rename, no native/schema migration."""
    need(kind in ("recipe", "profile"), "MIGRATION_KIND")
    previous = f"timeleak.{kind}/v0"
    need(type(value) is dict and value.get("schema") == previous, "MIGRATION_SOURCE_UNSUPPORTED")
    result = dict(value)
    need("schemaVersion" in result and result["schemaVersion"] == 0, "MIGRATION_VERSION")
    result.pop("schemaVersion")
    result["schema"] = f"timeleak.{kind}/v1"
    return result, {"schema": "timeleak.migration/v1", "from": previous, "to": result["schema"],
                    "inputSha256": sha(canonical(value)), "outputSha256": sha(canonical(result)),
                    "policyChanged": False, "nativeSchemaMigration": "NOT_PERFORMED"}
