from __future__ import annotations

import sys
import tarfile
import zipfile
from pathlib import Path
import re


PRIVATE_NAMES = {
    ".env",
    "local-config.json",
    "provider-key-validation.json",
    "router-state.json",
    "cooldowns.json",
    "usage.json",
    "runtime-state.json",
}
PRIVATE_PATTERNS = ("key-validation", "raw-provider-response", "debug-dump")
LOCAL_PATH_RE = re.compile("(" + "/" + "Users" + r"|/home|/private/home)/[^/\s]+/[^\s'\"]*")
TOKEN_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{20,}"),
    re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
]


def names_in_artifact(path: Path) -> list[str]:
    if path.suffix == ".whl" or path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            return zf.namelist()
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path) as tf:
            return tf.getnames()
    return []


def text_members(path: Path) -> list[tuple[str, str]]:
    members: list[tuple[str, str]] = []
    if path.suffix == ".whl" or path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                try:
                    members.append((name, zf.read(name).decode("utf-8")))
                except UnicodeDecodeError:
                    continue
    elif path.name.endswith(".tar.gz"):
        with tarfile.open(path) as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                handle = tf.extractfile(member)
                if not handle:
                    continue
                try:
                    members.append((member.name, handle.read().decode("utf-8")))
                except UnicodeDecodeError:
                    continue
    return members


def main(argv: list[str] | None = None) -> int:
    root = Path((argv or sys.argv[1:] or ["dist"])[0])
    failures: list[str] = []
    for artifact in root.glob("*"):
        for name in names_in_artifact(artifact):
            base = Path(name).name
            if base in PRIVATE_NAMES or any(pattern in base for pattern in PRIVATE_PATTERNS):
                failures.append(f"private artifact member: {artifact.name}:{name}")
        for name, text in text_members(artifact):
            if LOCAL_PATH_RE.search(text):
                failures.append(f"local absolute path in artifact member: {artifact.name}:{name}")
            for pattern in TOKEN_PATTERNS:
                if pattern.search(text):
                    failures.append(f"credential-like pattern in artifact member: {artifact.name}:{name}")
                    break
    if failures:
        for failure in failures:
            print(failure)
        return 1
    print("dist artifact check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
