"""Run the project mapper/reducer with Apache Hadoop's local MapReduce runner."""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPPER = os.path.join(ROOT, "hadoop", "mapreduce", "mapper.py")
REDUCER = os.path.join(ROOT, "hadoop", "mapreduce", "reducer.py")


def run(input_csv="data/flights.csv"):
    hadoop_home = os.environ.get("HADOOP_HOME")
    if hadoop_home:
        binary = os.path.join(hadoop_home, "bin", "hadoop")
        if not os.path.isfile(binary):
            raise FileNotFoundError(f"Hadoop executable not found at {binary}.")
    else:
        binary = shutil.which("hadoop")
        if not binary:
            raise FileNotFoundError("Hadoop was not found. Set HADOOP_HOME or add hadoop to PATH.")
        hadoop_home = os.path.dirname(os.path.dirname(os.path.realpath(binary)))

    streaming_jars = glob.glob(os.path.join(
        hadoop_home, "share", "hadoop", "tools", "lib", "hadoop-streaming-*.jar"
    ))
    if not streaming_jars:
        raise FileNotFoundError(f"No Hadoop Streaming JAR found under {hadoop_home}.")

    csv_path = input_csv if os.path.isabs(input_csv) else os.path.join(ROOT, input_csv)
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"Flight data file not found: {csv_path}")

    started = time.time()
    with tempfile.TemporaryDirectory(prefix="aviation-hadoop-") as workdir:
        output_dir = os.path.join(workdir, "output")
        command = [
            binary, "jar", streaming_jars[0],
            "-D", "mapreduce.framework.name=local",
            "-D", "fs.defaultFS=file:///",
            "-files", f"{MAPPER},{REDUCER}",
            "-mapper", "python3 mapper.py",
            "-reducer", "python3 reducer.py",
            "-input", os.path.abspath(csv_path),
            "-output", output_dir,
        ]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(f"Hadoop Streaming failed:\n{result.stderr[-4000:]}")
        part_files = glob.glob(os.path.join(output_dir, "part-*"))
        rows = []
        for part_file in part_files:
            with open(part_file, encoding="utf-8") as output:
                rows.extend(line.rstrip("\n").split("\t") for line in output if line.strip())

    return {
        "mode": "REAL HADOOP (standalone local MapReduce runner)",
        "hadoop_binary_found": True,
        "seconds": round(time.time() - started, 2),
        "output_groups": len(rows),
        "sample": rows[:8],
        "stderr": "",
    }


if __name__ == "__main__":
    import json

    path = sys.argv[1] if len(sys.argv) > 1 else "data/flights.csv"
    print(json.dumps(run(path)))
