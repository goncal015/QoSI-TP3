#!/bin/bash
set -e

cd "$(dirname "$0")/.."

CENARIO=${1:?Indicar nome do cenario}
mkdir -p resultados

echo "=== Cenario: $CENARIO ==="

docker exec mn.c_data iperf3 \
    -c 172.20.20.13 -p 5201 \
    -t 20 -J \
    > "resultados/${CENARIO}_dados.json" &
P1=$!

docker exec mn.c_video iperf3 \
    -c 172.20.20.12 -u -p 5004 \
    -b 4M -t 20 -J \
    > "resultados/${CENARIO}_video.json" &
P2=$!

docker exec mn.c_voip iperf3 \
    -c 172.20.20.11 -u -p 10000 \
    -b 80K -l 160 -t 20 -J \
    > "resultados/${CENARIO}_voip.json" &
P3=$!

wait "$P1"
wait "$P2"
wait "$P3"

echo "=== Teste terminado ==="
