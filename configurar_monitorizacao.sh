#!/bin/bash
set -e

echo "=== Exportador de metricas (vnf_qos) ==="
docker cp monitoring/exporter.py mn.vnf_qos:/tmp/exporter.py
docker exec mn.vnf_qos bash -c "pkill -f '[/]tmp/exporter.py' || true"
docker exec -d mn.vnf_qos python3 /tmp/exporter.py

echo "=== Prometheus (vnf_mon) ==="
docker cp monitoring/prometheus.yml mn.vnf_mon:/tmp/prometheus.yml
docker exec mn.vnf_mon bash -c "pkill -f '[p]rometheus' || true"
docker exec -d mn.vnf_mon prometheus --config.file=/tmp/prometheus.yml --storage.tsdb.path=/tmp/prometheus_data

sleep 2
docker exec mn.vnf_mon curl -sf http://127.0.0.1:9090/-/ready >/dev/null && echo "Prometheus ativo em :9090"
docker exec mn.vnf_mon curl -sf http://192.168.99.13:9101/metrics >/dev/null && echo "Exporter ativo em :9101"
echo "=== Monitorizacao iniciada ==="
