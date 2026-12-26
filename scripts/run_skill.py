"""Выполняет воспроизводимую часть локального навыка и показывает источник инструкции."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".agents" / "skills"
NAMES = ["wiki-api", "wiki-access", "wiki-export", "wiki-handoff"]


def run(name):
    folder = SKILLS / name
    skill = folder / "SKILL.md"
    content = skill.read_text(encoding="utf-8")
    if f"name: {name}\n" not in content:
        raise ValueError(f"Check {skill}")
    print(f"MiniWiki  /  {skill.relative_to(ROOT)}", flush=True)
    if name == "wiki-api":
        reference = folder / "references" / "contract.md"
        print(reference.relative_to(ROOT), flush=True)
        reference.read_text(encoding="utf-8")
        args = ["-m", "pytest", "-q", "tests/test_pages.py", "tests/test_search.py"]
    else:
        args = [str((folder / "scripts" / "check.py").relative_to(ROOT))]
    print("python", " ".join(args), flush=True)
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=[*NAMES, "all"])
    target = parser.parse_args().name
    for name in NAMES if target == "all" else [target]:
        run(name)
