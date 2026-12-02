#!/usr/bin/env bash
set -euo pipefail

HADOOP_HOME="${HADOOP_HOME:-$HOME/hadoop-3.5.0}"
export HADOOP_HOME
export PATH="$HADOOP_HOME/bin:$PATH"

if [[ ! -x "$HADOOP_HOME/bin/hadoop" ]]; then
    echo "Hadoop is missing. Run: bash hadoop/setup_wsl.sh" >&2
    exit 1
fi
if ! command -v java >/dev/null 2>&1; then
    echo "Java is missing. Run: bash hadoop/setup_wsl.sh" >&2
    exit 1
fi

JAVA_HOME="${JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")}"
export JAVA_HOME
hadoop_env="$HADOOP_HOME/etc/hadoop/hadoop-env.sh"
if ! grep -Fqx "export JAVA_HOME=$JAVA_HOME" "$hadoop_env"; then
    printf '\nexport JAVA_HOME=%q\n' "$JAVA_HOME" >> "$hadoop_env"
fi

data_dir="$HOME/hadoop-data"
mkdir -p "$data_dir/dfs/name" "$data_dir/dfs/data" "$data_dir/tmp"

cat > "$HADOOP_HOME/etc/hadoop/core-site.xml" <<EOF
<?xml version="1.0"?>
<?xml-stylesheet type="text/xsl" href="configuration.xsl"?>
<configuration>
  <property>
    <name>fs.defaultFS</name>
    <value>hdfs://localhost:9000</value>
  </property>
  <property>
    <name>hadoop.tmp.dir</name>
    <value>file://${data_dir}/tmp</value>
  </property>
</configuration>
EOF

cat > "$HADOOP_HOME/etc/hadoop/hdfs-site.xml" <<EOF
<?xml version="1.0"?>
<?xml-stylesheet type="text/xsl" href="configuration.xsl"?>
<configuration>
  <property>
    <name>dfs.replication</name>
    <value>1</value>
  </property>
  <property>
    <name>dfs.namenode.name.dir</name>
    <value>file://${data_dir}/dfs/name</value>
  </property>
  <property>
    <name>dfs.datanode.data.dir</name>
    <value>file://${data_dir}/dfs/data</value>
  </property>
</configuration>
EOF

cat > "$HADOOP_HOME/etc/hadoop/mapred-site.xml" <<EOF
<?xml version="1.0"?>
<?xml-stylesheet type="text/xsl" href="configuration.xsl"?>
<configuration>
  <property>
    <name>mapreduce.framework.name</name>
    <value>yarn</value>
  </property>
  <property>
    <name>mapreduce.map.memory.mb</name>
    <value>512</value>
  </property>
  <property>
    <name>mapreduce.reduce.memory.mb</name>
    <value>512</value>
  </property>
  <property>
    <name>yarn.app.mapreduce.am.resource.mb</name>
    <value>512</value>
  </property>
  <property>
    <name>yarn.app.mapreduce.am.env</name>
    <value>HADOOP_MAPRED_HOME=${HADOOP_HOME}</value>
  </property>
  <property>
    <name>mapreduce.map.env</name>
    <value>HADOOP_MAPRED_HOME=${HADOOP_HOME}</value>
  </property>
  <property>
    <name>mapreduce.reduce.env</name>
    <value>HADOOP_MAPRED_HOME=${HADOOP_HOME}</value>
  </property>
  <property>
    <name>mapreduce.application.classpath</name>
    <value>${HADOOP_HOME}/share/hadoop/mapreduce/*,${HADOOP_HOME}/share/hadoop/mapreduce/lib/*</value>
  </property>
</configuration>
EOF

cat > "$HADOOP_HOME/etc/hadoop/yarn-site.xml" <<'EOF'
<?xml version="1.0"?>
<?xml-stylesheet type="text/xsl" href="configuration.xsl"?>
<configuration>
  <property>
    <name>yarn.resourcemanager.hostname</name>
    <value>localhost</value>
  </property>
  <property>
    <name>yarn.nodemanager.aux-services</name>
    <value>mapreduce_shuffle</value>
  </property>
  <property>
    <name>yarn.nodemanager.resource.memory-mb</name>
    <value>2048</value>
  </property>
  <property>
    <name>yarn.scheduler.minimum-allocation-mb</name>
    <value>256</value>
  </property>
  <property>
    <name>yarn.nodemanager.vmem-check-enabled</name>
    <value>false</value>
  </property>
</configuration>
EOF

if [[ "$EUID" -eq 0 ]]; then
    export HDFS_NAMENODE_USER=root
    export HDFS_DATANODE_USER=root
    export YARN_RESOURCEMANAGER_USER=root
    export YARN_NODEMANAGER_USER=root
fi

if [[ ! -f "$data_dir/dfs/name/current/VERSION" ]]; then
    if [[ -n "$(find "$data_dir/dfs/name" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
        echo "NameNode data exists but is not formatted; refusing to overwrite it." >&2
        exit 1
    fi
    hdfs namenode -format -nonInteractive
fi

hdfs --daemon start namenode
hdfs --daemon start datanode
yarn --daemon start resourcemanager
yarn --daemon start nodemanager

ready=false
for _ in $(seq 1 30); do
    if hdfs dfs -test -d / 2>/dev/null; then
        ready=true
        break
    fi
    sleep 1
done
if [[ "$ready" != true ]]; then
    echo "HDFS did not become ready; inspect logs under $HADOOP_HOME/logs." >&2
    exit 1
fi

hdfs dfs -mkdir -p /aviation/runs

ready=false
for _ in $(seq 1 30); do
    if yarn node -list 2>/dev/null | grep -q RUNNING; then
        ready=true
        break
    fi
    sleep 2
done
if [[ "$ready" != true ]]; then
    echo "YARN NodeManager did not become ready; inspect logs under $HADOOP_HOME/logs." >&2
    exit 1
fi

echo "Hadoop pseudo-distributed mode is ready: HDFS and YARN are running."
echo "HDFS web UI: http://localhost:9870"
echo "YARN web UI: http://localhost:8088"
