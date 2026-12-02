-- Run in Hive after loading to HDFS (not executed by the local app)
CREATE EXTERNAL TABLE IF NOT EXISTS flights (flight_date STRING, airline STRING, origin STRING, dest STRING,
 distance INT, sched_hour INT, weather_severity DOUBLE, arr_delay DOUBLE, cancelled INT, passengers INT, is_synthetic BOOLEAN)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ',' LOCATION '/aviation/raw' TBLPROPERTIES ('skip.header.line.count'='1');
SELECT origin, AVG(CASE WHEN arr_delay>=15 THEN 1 ELSE 0 END) delay_rate, AVG(cancelled) cancel_rate FROM flights GROUP BY origin;
