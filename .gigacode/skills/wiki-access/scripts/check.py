import subprocess
import sys

print("wiki-access | login, roles, navigation, Markdown", flush=True)
sys.exit(
    subprocess.call(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/test_roles.py",
            "tests/test_markdown.py",
        ]
    )
)
