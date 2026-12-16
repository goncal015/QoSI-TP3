#!/bin/bash
set -e

cd "$(dirname "$0")/.."

# Uso: sudo ./scripts/teste_concorrente.sh <cenario> [com_qos|sem_qos] [duracao_s] [video_bw] [tcp_streams]
CENARIO=${1:?Indicar nome do cenario}
MODO=${2:-com_qos}
DURACAO=${3:-20}
VIDEO_BW=${4:-4M}
TCP_STREAMS=${5:-4}

# Ajustar caminho se o vnf_qos.sh estiver noutra pasta
VNF_QOS_SH="vnfs/vnf_qos.sh"

mkdir -p resultados

echo "=== Cenario: $CENARIO | Modo: $MODO | Video: $VIDEO_BW | TCP: ${TCP_STREAMS}x ==="

# Aplicar configuracao real na vnf_qos (passa variaveis HTB se definidas)
docker exec -i \
    -e VIDEO_RATE="${VIDEO_RATE:-5mbit}" \
    -e VIDEO_CEIL="${VIDEO_CEIL:-9mbit}" \
    -e BE_RATE="${BE_RATE:-2mbit}" \
    -e BE_CEIL="${BE_CEIL:-9500kbit}" \
    mn.vnf_qos bash -s -- "$MODO" < "$VNF_QOS_SH"

# Latencia sob carga (RTT desde c_voip)
docker exec mn.c_voip ping -i 0.2 -w "$DURACAO" 172.20.20.11 \
    > "resultados/${CENARIO}_ping.txt" 2>&1 &
P_PING=$!

docker exec mn.c_data iperf3 \
    -c 172.20.20.13 -p 5201 -P "$TCP_STREAMS" \
    -t "$DURACAO" -J \
    > "resultados/${CENARIO}_dados.json" &
P1=$!

docker exec mn.c_video iperf3 \
    -c 172.20.20.12 -u -p 5004 \
    -b "$VIDEO_BW" -t "$DURACAO" -J \
    > "resultados/${CENARIO}_video.json" &
P2=$!

docker exec mn.c_voip iperf3 \
    -c 172.20.20.11 -u -p 10000 \
    -b 80K -l 160 -t "$DURACAO" -J \
    > "resultados/${CENARIO}_voip.json" &
P3=$!

wait "$P1" "$P2" "$P3"
wait "$P_PING" || true

# Registar estatisticas finais das filas e policer
{
    echo "=== CLASSES ==="
    docker exec mn.vnf_qos tc -s class show dev vnf_qos-eth1
    echo "=== QDISCS ==="
    docker exec mn.vnf_qos tc -s qdisc show dev vnf_qos-eth1
    echo "=== FILTERS (POLICER) ==="
    docker exec mn.vnf_qos tc -s filter show dev vnf_qos-eth1 parent 1:
} > "resultados/${CENARIO}_tc.txt"

echo "=== Teste terminado ==="