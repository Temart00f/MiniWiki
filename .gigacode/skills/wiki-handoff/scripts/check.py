from pathlib import Path

for name in ("PROJECT", "PROGRESS", "DECISIONS", "GOTCHAS"):
    data = Path(f"docs/ai/{name}.md").read_text(encoding="utf-8").strip()
    if not data or (name == "PROJECT" and len(data.splitlines()) > 100):
        raise SystemExit(f"Check {name}.md")
    if name == "PROGRESS" and "Следующий шаг" not in data:
        raise SystemExit("Missing next step")
    print(f"wiki-handoff | {name}.md OK ({len(data.splitlines())} lines)")
