#!/usr/bin/env python3
# Hadoop Streaming mapper: CSV rows -> key=airline|origin|month  value=delayed,cancelled,1
import sys, csv
rd = csv.DictReader(sys.stdin)
for r in rd:
    try:
        m = r["flight_date"][5:7]; c = int(float(r["cancelled"])); d = 1 if (r["arr_delay"] and float(r["arr_delay"]) >= 15) else 0
        print(f"{r['airline']}|{r['origin']}|{m}\t{d},{c},1")
    except Exception:
        sys.stderr.write("reporter:counter:quality,bad_rows,1\n")
