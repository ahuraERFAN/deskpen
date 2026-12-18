from pathlib import Path
import sys, os, subprocess

root = Path(__file__).resolve().parents[1]
for path in sorted((root / "tests").glob("test_*.py")):
    print(path.name, flush=True)
    subprocess.run(
        [sys.executable, str(path)],
        cwd=root,
        env={
            **os.environ,
            "PYTHONPATH": str(root),
            "QT_QPA_PLATFORM": "offscreen",
            "PYTHONUTF8": "1",
        },
        check=True,
    )
