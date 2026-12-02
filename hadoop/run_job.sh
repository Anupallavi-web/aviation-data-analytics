#!/bin/bash
# REAL cluster run (needs Hadoop installed + HDFS running):
hdfs dfs -mkdir -p /aviation/raw && hdfs dfs -put -f data/flights.csv /aviation/raw/
hdfs dfs -rm -r -f /aviation/out
hadoop jar $HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-*.jar \
  -files hadoop/mapreduce/mapper.py,hadoop/mapreduce/reducer.py \
  -mapper mapper.py -reducer reducer.py -input /aviation/raw -output /aviation/out
hdfs dfs -ls /aviation/out
