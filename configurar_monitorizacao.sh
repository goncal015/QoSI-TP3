#!/bin/bash
set -e

cd "$(dirname "$0")"

echo "=== Exportador de metricas ==="

docker cp monitoring/exporter.py mn.vnf_qos:/tmp/exporter.py
docker exec -d mn.vnf_qos python3 /tmp/exporter.py

echo "=== Prometheus ==="

docker exec mn.vnf_mon apt-get update
docker exec mn.vnf_mon apt-get install -y prometheus

docker cp monitoring/prometheus.yml mn.vnf_mon:/tmp/prometheus.yml

docker exec -d mn.vnf_mon prometheus \
    --config.file=/tmp/prometheus.yml \
    --storage.tsdb.path=/tmp/prometheus-data \
    --web.listen-address=127.0.0.1:9091

echo "=== Monitorizacao iniciada ==="
