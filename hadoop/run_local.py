"""Run real local-mode Hadoop Streaming when available; otherwise use the local pipe."""
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

from hadoop import run_hdfs_yarn


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _wsl_hadoop(csv_path):
    wsl = shutil.which("wsl.exe") or shutil.which("wsl")
    if not wsl:
        return None

    setup = (
        'if [ -x "$HOME/hadoop-3.5.0/bin/hadoop" ]; then '
        'export HADOOP_HOME="$HOME/hadoop-3.5.0"; '
        'export PATH="$HADOOP_HOME/bin:$PATH"; fi; command -v hadoop'
    )
    probe = subprocess.run(
        [wsl, "--exec", "bash", "-lc", setup], capture_output=True, text=True
    )
    if probe.returncode:
        return None

    def to_wsl_path(path):
        converted = subprocess.run(
            [wsl, "--exec", "wslpath", "-a", os.path.abspath(path)],
            capture_output=True, text=True, check=True,
        )
        return converted.stdout.strip()

    project_dir = to_wsl_path(ROOT)
    input_path = to_wsl_path(csv_path if os.path.isabs(csv_path) else os.path.join(ROOT, csv_path))
    command = (
        f"{setup.split('; command -v hadoop')[0]}; "
        f"cd {shlex.quote(project_dir)} && "
        f"python3 hadoop/run_hdfs_yarn.py {shlex.quote(input_path)}"
    )
    try:
        result = subprocess.run(
            [wsl, "--exec", "bash", "-lc", command],
            capture_output=True, text=True, cwd=ROOT, timeout=600,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Hadoop HDFS/YARN job timed out after 600 seconds.") from exc
    if result.returncode:
        raise RuntimeError(f"WSL Hadoop Streaming failed:\n{result.stderr[-4000:]}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"WSL Hadoop returned invalid output: {result.stdout[-1000:]}") from exc


def run(csv_path="data/flights.csv"):
    if os.name == "nt":
        result = _wsl_hadoop(csv_path)
        if result is not None:
            return result
    elif os.environ.get("HADOOP_HOME") or shutil.which("hadoop"):
        return run_hdfs_yarn.run(csv_path)

    started = time.time()
    csv_path = csv_path if os.path.isabs(csv_path) else os.path.join(ROOT, csv_path)
    mapper = os.path.join(ROOT, "hadoop", "mapreduce", "mapper.py")
    reducer = os.path.join(ROOT, "hadoop", "mapreduce", "reducer.py")
    with open(csv_path, encoding="utf-8", newline="") as source:
        mapped = subprocess.run(
            [sys.executable, mapper], stdin=source, capture_output=True, text=True, check=True
        )
    sorted_rows = sorted(mapped.stdout.splitlines())
    reduced = subprocess.run(
        [sys.executable, reducer], input="\n".join(sorted_rows) + "\n",
        capture_output=True, text=True, check=True,
    )
    rows = [line.split("\t") for line in reduced.stdout.splitlines()]
    return {
        "mode": "SIMULATED (local pipe, no Hadoop installation)",
        "hadoop_binary_found": False,
        "seconds": round(time.time() - started, 2),
        "output_groups": len(rows),
        "sample": rows[:8],
        "stderr": (mapped.stderr + reduced.stderr)[-300:],
    }


if __name__ == "__main__": print(run())
