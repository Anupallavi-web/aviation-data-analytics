#!/usr/bin/env python3
import sys
cur, a = None, [0, 0, 0]
def flush():
    if cur: print(f"{cur}\t{a[0]},{a[1]},{a[2]}")
for line in sys.stdin:
    k, v = line.rstrip("\n").split("\t"); x = list(map(int, v.split(",")))
    if k != cur: flush(); cur, a = k, [0, 0, 0]
    a = [a[i]+x[i] for i in range(3)]
flush()
