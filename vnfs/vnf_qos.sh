#!/bin/bash
set -e

DEV=vnf_qos-eth1
MODO=${1:-com_qos}

# Parametros ajustaveis para otimizacao HTB (Passo 3)
VIDEO_RATE=${VIDEO_RATE:-6mbit}
VIDEO_CEIL=${VIDEO_CEIL:-12mbit}
BE_RATE=${BE_RATE:-3mbit}
BE_CEIL=${BE_CEIL:-14mbit}

# Limpar configuracao anterior (garante idempotencia)
tc qdisc del dev "$DEV" root 2>/dev/null || true

if [ "$MODO" = "sem_qos" ] || [ "$MODO" = "baseline" ]; then
    tc qdisc add dev "$DEV" root handle 1: tbf rate 14mbit burst 48kbit latency 400ms
    echo "Baseline (TBF 14 Mbit/s sem QoS) configurado com sucesso."
    exit 0
fi

tc qdisc add dev "$DEV" root handle 1: htb default 300

tc class add dev "$DEV" parent 1: classid 1:1 htb rate 14mbit ceil 14mbit
tc class add dev "$DEV" parent 1:1 classid 1:100 htb rate 512kbit ceil 512kbit prio 0
tc class add dev "$DEV" parent 1:1 classid 1:200 htb rate "$VIDEO_RATE" ceil "$VIDEO_CEIL" prio 1
tc class add dev "$DEV" parent 1:1 classid 1:300 htb rate "$BE_RATE" ceil "$BE_CEIL" prio 2

tc qdisc add dev "$DEV" parent 1:100 handle 100: pfifo limit 20
tc qdisc add dev "$DEV" parent 1:200 handle 200: fq_codel
tc qdisc add dev "$DEV" parent 1:300 handle 300: fq_codel

tc filter add dev "$DEV" parent 1: protocol ip prio 1 u32 \
    match ip tos 0xb8 0xfc \
    police rate 512kbit burst 8k conform-exceed drop/ok \
    flowid 1:100

tc filter add dev "$DEV" parent 1: protocol ip prio 2 u32 \
    match ip tos 0x88 0xfc \
    flowid 1:200

echo "QoS configurada com sucesso (Gargalo=14mbit, VoIP=512kbit, Video=${VIDEO_RATE}/${VIDEO_CEIL}, BE=${BE_RATE}/${BE_CEIL})."