"""Поддерживать совместимые копии правил и навыков в .gigacode."""

from pathlib import Path
from shutil import copytree, ignore_patterns

base = Path(__file__).resolve().parents[1]
for folder in ("skills", "rules"):
    copytree(
        base / ".agents" / folder,
        base / ".gigacode" / folder,
        dirs_exist_ok=True,
        ignore=ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
    )
