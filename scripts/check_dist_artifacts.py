from __future__ import annotations

import sys
import tarfile
import zipfile
from pathlib import Path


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


def names_in_artifact(path: Path) -> list[str]:
    if path.suffix == ".whl" or path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            return zf.namelist()
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path) as tf:
            return tf.getnames()
    return []


def main(argv: list[str] | None = None) -> int:
    root = Path((argv or sys.argv[1:] or ["dist"])[0])
    failures: list[str] = []
    for artifact in root.glob("*"):
        for name in names_in_artifact(artifact):
            base = Path(name).name
            if base in PRIVATE_NAMES or any(pattern in base for pattern in PRIVATE_PATTERNS):
                failures.append(f"private artifact member: {artifact.name}:{name}")
    if failures:
        for failure in failures:
            print(failure)
        return 1
    print("dist artifact check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

