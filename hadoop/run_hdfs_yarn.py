"""Run the project mapper/reducer with HDFS input/output and YARN MapReduce."""
import glob
import os
import re
import shutil
import subprocess
import sys
import time
import uuid


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPPER = os.path.join(ROOT, "hadoop", "mapreduce", "mapper.py")
REDUCER = os.path.join(ROOT, "hadoop", "mapreduce", "reducer.py")


def _run(command, timeout=600):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Command timed out after {timeout} seconds: {' '.join(command)}") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout)[-4000:]
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(command)}\n{detail}")
    return result.stdout.strip()


def run(input_csv="data/flights.csv"):
    hadoop_home = os.environ.get("HADOOP_HOME")
    if hadoop_home:
        hadoop = os.path.join(hadoop_home, "bin", "hadoop")
        hdfs = os.path.join(hadoop_home, "bin", "hdfs")
        yarn = os.path.join(hadoop_home, "bin", "yarn")
    else:
        hadoop = shutil.which("hadoop")
        hdfs = shutil.which("hdfs")
        yarn = shutil.which("yarn")
        if hadoop:
            hadoop_home = os.path.dirname(os.path.dirname(os.path.realpath(hadoop)))

    if not hadoop or not hdfs or not yarn:
        raise FileNotFoundError("Hadoop, HDFS, or YARN executable is missing from PATH.")
    streaming_jars = glob.glob(os.path.join(
        hadoop_home, "share", "hadoop", "tools", "lib", "hadoop-streaming-*.jar"
    ))
    if not streaming_jars:
        raise FileNotFoundError(f"No Hadoop Streaming JAR found under {hadoop_home}.")

    csv_path = input_csv if os.path.isabs(input_csv) else os.path.join(ROOT, input_csv)
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"Flight data file not found: {csv_path}")

    fs_default = _run([hdfs, "getconf", "-confKey", "fs.defaultFS"], timeout=30)
    if not fs_default.startswith("hdfs://"):
        raise RuntimeError(
            "Hadoop is not configured to use HDFS. In WSL, initialize the cluster with "
            "`bash hadoop/start_pseudo_distributed.sh`."
        )

    try:
        _run([hdfs, "dfs", "-mkdir", "-p", "/aviation/runs"], timeout=30)
    except (OSError, RuntimeError) as exc:
        raise RuntimeError(
            "HDFS is unavailable. In WSL, start the single-node cluster with "
            "`bash hadoop/start_pseudo_distributed.sh`.\n" + str(exc)
        ) from exc

    try:
        nodes = _run([yarn, "node", "-list"], timeout=60)
    except (OSError, RuntimeError) as exc:
        raise RuntimeError(
            "YARN is unavailable. In WSL, start the single-node cluster with "
            "`bash hadoop/start_pseudo_distributed.sh`.\n" + str(exc)
        ) from exc
    if not re.search(r"\bRUNNING\b", nodes):
        raise RuntimeError(
            "No YARN NodeManager is RUNNING. In WSL, start the cluster with "
            "`bash hadoop/start_pseudo_distributed.sh`."
        )

    run_id = f"run-{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}-{uuid.uuid4().hex[:8]}"
    hdfs_root = f"/aviation/runs/{run_id}"
    hdfs_input = f"{hdfs_root}/input"
    hdfs_output = f"{hdfs_root}/output"
    _run([hdfs, "dfs", "-mkdir", "-p", hdfs_input])
    _run([hdfs, "dfs", "-put", "-f", os.path.abspath(csv_path), f"{hdfs_input}/flights.csv"])

    started = time.time()
    _run([
        hadoop, "jar", streaming_jars[0],
        "-D", "mapreduce.framework.name=yarn",
        "-D", "mapreduce.job.reduces=1",
        "-files", f"{MAPPER},{REDUCER}",
        "-mapper", "python3 mapper.py",
        "-reducer", "python3 reducer.py",
        "-input", f"{hdfs_input}/flights.csv",
        "-output", hdfs_output,
    ])

    part_files = _run([hdfs, "dfs", "-ls", "-C", hdfs_output]).splitlines()
    rows = []
    for part_file in part_files:
        content = _run([hdfs, "dfs", "-cat", part_file])
        rows.extend(line.split("\t", 1) for line in content.splitlines() if line)

    return {
        "mode": "REAL HADOOP (HDFS + YARN pseudo-distributed)",
        "hadoop_binary_found": True,
        "seconds": round(time.time() - started, 2),
        "output_groups": len(rows),
        "sample": rows[:8],
        "stderr": "",
        "hdfs_input_path": f"{hdfs_input}/flights.csv",
        "hdfs_output_path": hdfs_output,
    }


if __name__ == "__main__":
    import json

    path = sys.argv[1] if len(sys.argv) > 1 else "data/flights.csv"
    print(json.dumps(run(path)))
