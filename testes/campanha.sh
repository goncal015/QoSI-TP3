#!/bin/bash
set -e

cd "$(dirname "$0")/.."

DURACAO=${1:-15}
REPS=${2:-5}
OUT="resultados/campanha"
mkdir -p "$OUT"

echo "=== Campanha Experimental QoSI-TP3 (Duracao=${DURACAO}s | Reps=${REPS}) ==="

# Garantir servidores iperf3 ativos
for pair in "mn.s_voip:10000" "mn.s_video:5004" "mn.s_data:5201"; do
    c="${pair%%:*}"
    p="${pair##*:}"
    docker exec "$c" bash -c "ss -tln | grep -q ':${p} ' || iperf3 -s -p ${p} -D"
done

guardar_tc() {
    local destino="$1"
    {
        echo "=== CLASSES ==="
        docker exec mn.vnf_qos tc -s class show dev vnf_qos-eth1
        echo "=== QDISCS ==="
        docker exec mn.vnf_qos tc -s qdisc show dev vnf_qos-eth1
        echo "=== FILTERS ==="
        docker exec mn.vnf_qos tc -s filter show dev vnf_qos-eth1 parent 1:
    } > "$destino"
}

# ---------------------------------------------------------
# PARTE A: Carga Variavel (L1 a L4) x (sem_qos vs com_qos)
# ---------------------------------------------------------
CENARIOS=(
    "L1_leve:2M:2"
    "L2_moderada:4M:4"
    "L3_congestionada:6M:6"
    "L4_saturada:8M:8"
)

for item in "${CENARIOS[@]}"; do
    IFS=":" read -r nome vid_bw tcp_p <<< "$item"
    for modo in sem_qos com_qos; do
        for r in $(seq 1 "$REPS"); do
            tag="${nome}_${modo}_r${r}"
            echo "[Parte A] $tag (Video=$vid_bw, TCP=${tcp_p}x)"

            docker exec -i mn.vnf_qos bash -s -- "$modo" < vnfs/vnf_qos.sh >/dev/null

            docker exec mn.c_voip ping -i 0.2 -w "$DURACAO" 172.20.20.11 > "${OUT}/${tag}_ping.txt" 2>&1 &
            P_PING=$!
            docker exec mn.c_data iperf3 -c 172.20.20.13 -p 5201 -P "$tcp_p" -t "$DURACAO" -J > "${OUT}/${tag}_dados.json" &
            P1=$!
            docker exec mn.c_video iperf3 -c 172.20.20.12 -u -p 5004 -b "$vid_bw" -t "$DURACAO" -J > "${OUT}/${tag}_video.json" &
            P2=$!
            docker exec mn.c_voip iperf3 -c 172.20.20.11 -u -p 10000 -b 80K -l 160 -t "$DURACAO" -J > "${OUT}/${tag}_voip.json" &
            P3=$!

            wait "$P1" "$P2" "$P3"
            wait "$P_PING" || true
            guardar_tc "${OUT}/${tag}_tc.txt"
        done
    done
done

# ---------------------------------------------------------
# PARTE B: Validacao do Policer VoIP (3 Mbit/s > limite 1 Mbit/s)
# ---------------------------------------------------------
for r in $(seq 1 3); do
    tag="policer_voip_r${r}"
    echo "[Parte B] $tag (VoIP a 3M vs limite 1M)"
    docker exec -i mn.vnf_qos bash -s -- com_qos < vnfs/vnf_qos.sh >/dev/null

    docker exec mn.c_data iperf3 -c 172.20.20.13 -p 5201 -P 4 -t 10 -J > "${OUT}/${tag}_dados.json" &
    P1=$!
    docker exec mn.c_voip iperf3 -c 172.20.20.11 -u -p 10000 -b 3M -l 160 -t 10 -J > "${OUT}/${tag}_voip.json" &
    P2=$!
    wait "$P1" "$P2"
    guardar_tc "${OUT}/${tag}_tc.txt"
done

# ---------------------------------------------------------
# PARTE C: Degradacao WAN Bidirecional (r_core-eth0 e r_core-eth1)
# ---------------------------------------------------------
echo "[Parte C] A aplicar degradacao WAN bidirecional em mn.r_core (20ms + 5ms jitter + 1% loss por sentido)"
docker exec mn.r_core tc qdisc replace dev r_core-eth0 root netem delay 20ms 5ms loss 1% rate 100mbit
docker exec mn.r_core tc qdisc replace dev r_core-eth1 root netem delay 20ms 5ms loss 1% rate 100mbit

for modo in sem_qos com_qos; do
    for r in $(seq 1 3); do
        tag="wan_${modo}_r${r}"
        echo "[Parte C] $tag"
        docker exec -i mn.vnf_qos bash -s -- "$modo" < vnfs/vnf_qos.sh >/dev/null

        docker exec mn.c_voip ping -i 0.2 -w "$DURACAO" 172.20.20.11 > "${OUT}/${tag}_ping.txt" 2>&1 &
        P_PING=$!
        docker exec mn.c_data iperf3 -c 172.20.20.13 -p 5201 -P 4 -t "$DURACAO" -J > "${OUT}/${tag}_dados.json" &
        P1=$!
        docker exec mn.c_video iperf3 -c 172.20.20.12 -u -p 5004 -b 4M -t "$DURACAO" -J > "${OUT}/${tag}_video.json" &
        P2=$!
        docker exec mn.c_voip iperf3 -c 172.20.20.11 -u -p 10000 -b 80K -l 160 -t "$DURACAO" -J > "${OUT}/${tag}_voip.json" &
        P3=$!

        wait "$P1" "$P2" "$P3"
        wait "$P_PING" || true
        guardar_tc "${OUT}/${tag}_tc.txt"
    done
done

# Restaurar topologia base no r_core
docker exec mn.r_core tc qdisc replace dev r_core-eth0 root netem delay 10ms rate 100mbit
docker exec mn.r_core tc qdisc del dev r_core-eth1 root 2>/dev/null || true

# ---------------------------------------------------------
# PARTE D: Validacao Funcional da ACL (vnf_acl)
# ---------------------------------------------------------
echo "[Parte D] Validacao ACL"
{
    echo "=== ANTES ==="
    docker exec mn.vnf_acl nft list ruleset

    # Trafego de host bloqueado (c_hacker) e porta nao autorizada (9999 UDP/TCP)
    docker exec mn.c_data ping -c 3 -W 1 172.20.20.13 >/dev/null 2>&1 || true
    docker exec mn.c_data python3 -c "import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sendto(b'teste', ('172.20.20.13', 9999)); s.close()" >/dev/null 2>&1 || true
    docker exec mn.c_data python3 -c "import socket; s=socket.socket(); s.settimeout(1); s.connect_ex(('172.20.20.13', 9999)); s.close()" >/dev/null 2>&1 || true
    if docker ps --format '{{.Names}}' | grep -q '^mn\.c_hacker$'; then
        docker exec mn.c_hacker ping -c 3 -W 1 172.20.20.11 >/dev/null 2>&1 || true
    fi

    echo "=== DEPOIS ==="
    docker exec mn.vnf_acl nft list ruleset
} > "${OUT}/acl_validacao.txt"

# ---------------------------------------------------------
# PARTE E: Otimizacao HTB (3 perfis sob carga L3: Video 6M + TCP 6x)
# ---------------------------------------------------------
PERFIS=(
    "P1_base:5mbit:9mbit:2mbit:9500kbit"
    "P2_multimedia:6mbit:8500kbit:1500kbit:8500kbit"
    "P3_equilibrado:4mbit:7500kbit:3500kbit:9500kbit"
)

for perf in "${PERFIS[@]}"; do
    IFS=":" read -r pnome vrate vceil brate bceil <<< "$perf"
    for r in $(seq 1 3); do
        tag="htb_${pnome}_r${r}"
        echo "[Parte E] $tag (Video=${vrate}/${vceil}, BE=${brate}/${bceil})"
        docker exec -i \
            -e VIDEO_RATE="$vrate" -e VIDEO_CEIL="$vceil" \
            -e BE_RATE="$brate" -e BE_CEIL="$bceil" \
            mn.vnf_qos bash -s -- com_qos < vnfs/vnf_qos.sh >/dev/null

        docker exec mn.c_voip ping -i 0.2 -w "$DURACAO" 172.20.20.11 > "${OUT}/${tag}_ping.txt" 2>&1 &
        P_PING=$!
        docker exec mn.c_data iperf3 -c 172.20.20.13 -p 5201 -P 6 -t "$DURACAO" -J > "${OUT}/${tag}_dados.json" &
        P1=$!
        docker exec mn.c_video iperf3 -c 172.20.20.12 -u -p 5004 -b 6M -t "$DURACAO" -J > "${OUT}/${tag}_video.json" &
        P2=$!
        docker exec mn.c_voip iperf3 -c 172.20.20.11 -u -p 10000 -b 80K -l 160 -t "$DURACAO" -J > "${OUT}/${tag}_voip.json" &
        P3=$!

        wait "$P1" "$P2" "$P3"
        wait "$P_PING" || true
        guardar_tc "${OUT}/${tag}_tc.txt"
    done
done

# Repor perfil padrao com_qos
docker exec -i mn.vnf_qos bash -s -- com_qos < vnfs/vnf_qos.sh >/dev/null

echo "=== Campanha concluida! Resultados em $OUT ==="