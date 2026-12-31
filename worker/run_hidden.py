from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
PYTHON_EXE = ROOT_DIR / "worker" / ".venv" / "Scripts" / "python.exe"
PIPELINE_SCRIPT = ROOT_DIR / "worker" / "run_pipeline.py"
LOGS_DIR = ROOT_DIR / "logs"


def main() -> int:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now()
    log_path = LOGS_DIR / f"pipeline_{started_at.strftime('%Y-%m')}.log"

    cmd = [
        str(PYTHON_EXE),
        "-u",
        str(Path("worker") / "run_pipeline.py"),
        *sys.argv[1:],
    ]

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    exit_code = 1
    with log_path.open("a", encoding="utf-8", errors="replace") as log_file:
        log_file.write(
            f"\n==================== START {started_at.strftime('%Y-%m-%d %H:%M:%S')} ====================\n"
        )
        log_file.write(f"Command: {' '.join(cmd)}\n")
        log_file.write(f"WorkingDir: {ROOT_DIR}\n")
        log_file.flush()

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT_DIR),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=env,
                creationflags=creationflags,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )

            assert proc.stdout is not None
            for line in proc.stdout:
                log_file.write(line)
                log_file.flush()

            exit_code = proc.wait()
        except Exception as exc:
            log_file.write(f"[run_hidden ERROR] {exc}\n")
            log_file.flush()
            exit_code = 1
        finally:
            ended_at = datetime.now()
            duration_s = (ended_at - started_at).total_seconds()
            log_file.write(
                f"==================== END {ended_at.strftime('%Y-%m-%d %H:%M:%S')} "
                f"| exit_code={exit_code} | duration={duration_s:.1f}s ====================\n"
            )
            log_file.flush()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
