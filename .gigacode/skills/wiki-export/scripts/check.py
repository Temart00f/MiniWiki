import subprocess
import sys

print("wiki-export | ZIP, UTF-8, nested paths, permissions", flush=True)
sys.exit(
    subprocess.call([sys.executable, "-m", "pytest", "-q", "tests/test_export.py"])
)
