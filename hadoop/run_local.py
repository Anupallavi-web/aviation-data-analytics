"""Runs the SAME mapper/reducer used by Hadoop Streaming locally (cat | map | sort | reduce).
This is a SIMULATION of MapReduce, not a cluster run. With a real cluster use hadoop/run_job.sh."""
import shutil, subprocess, sys, time
def run(csv_path="data/flights.csv"):
    t = time.time(); cmd = f"python hadoop/mapreduce/mapper.py < {csv_path} | sort | python hadoop/mapreduce/reducer.py"
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    rows = [l.split("\t") for l in p.stdout.splitlines()]
    return {"mode": "SIMULATED (local pipe, not a Hadoop cluster)", "hadoop_binary_found": shutil.which("hadoop") is not None,
            "seconds": round(time.time()-t, 2), "output_groups": len(rows), "sample": rows[:8], "stderr": p.stderr[-300:]}
if __name__ == "__main__": print(run())
