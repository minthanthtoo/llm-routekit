from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist", "htmlcov", "*.egg-info"}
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
KEY_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{20,}"),
    re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
]
LOCAL_PATH_RE = re.compile("/" + "Users" + r"/[^/\s]+/")


def tracked_files() -> list[Path]:
    try:
        output = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL)
        files = [ROOT / line for line in output.splitlines() if line.strip()]
        if files:
            return files
    except Exception:
        pass
    return [path for path in ROOT.rglob("*") if path.is_file() and not _skip(path)]


def _skip(path: Path) -> bool:
    parts = set(path.relative_to(ROOT).parts)
    if parts & {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist", "htmlcov"}:
        return True
    return any(part.endswith(".egg-info") for part in parts)


def main() -> int:
    failures: list[str] = []
    for path in tracked_files():
        rel = path.relative_to(ROOT)
        name = path.name
        if name in PRIVATE_NAMES or any(pattern in name for pattern in PRIVATE_PATTERNS):
            failures.append(f"private file pattern tracked: {rel}")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if LOCAL_PATH_RE.search(text):
            failures.append(f"local absolute path found: {rel}")
        for pattern in KEY_PATTERNS:
            if pattern.search(text):
                failures.append(f"credential-like pattern found: {rel}")
                break
    if failures:
        for failure in failures:
            print(failure)
        return 1
    print("public release check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

