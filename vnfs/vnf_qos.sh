#!/bin/bash
set -e

DEV=vnf_qos-eth1
MODO=${1:-com_qos}

# Parametros ajustaveis para otimizacao HTB (Passo 3)
VIDEO_RATE=${VIDEO_RATE:-5mbit}
VIDEO_CEIL=${VIDEO_CEIL:-9mbit}
BE_RATE=${BE_RATE:-2mbit}
BE_CEIL=${BE_CEIL:-9500kbit}

# Limpar configuracao anterior (garante idempotencia)
tc qdisc del dev "$DEV" root 2>/dev/null || true

if [ "$MODO" = "sem_qos" ] || [ "$MODO" = "baseline" ]; then
    tc qdisc add dev "$DEV" root handle 1: tbf rate 9500kbit burst 32kbit latency 400ms
    echo "Baseline (TBF 9.5 Mbit/s sem QoS) configurado com sucesso."
    exit 0
fi

tc qdisc add dev "$DEV" root handle 1: htb default 30

tc class add dev "$DEV" parent 1: classid 1:1 htb rate 9500kbit ceil 9500kbit
tc class add dev "$DEV" parent 1:1 classid 1:10 htb rate 1mbit ceil 1mbit prio 0
tc class add dev "$DEV" parent 1:1 classid 1:20 htb rate "$VIDEO_RATE" ceil "$VIDEO_CEIL" prio 1
tc class add dev "$DEV" parent 1:1 classid 1:30 htb rate "$BE_RATE" ceil "$BE_CEIL" prio 2

tc qdisc add dev "$DEV" parent 1:10 handle 10: pfifo limit 20
tc qdisc add dev "$DEV" parent 1:20 handle 20: fq_codel
tc qdisc add dev "$DEV" parent 1:30 handle 30: fq_codel

tc filter add dev "$DEV" parent 1: protocol ip prio 1 u32 \
    match ip tos 0xb8 0xfc \
    police rate 1mbit burst 16k conform-exceed drop/ok \
    flowid 1:10

tc filter add dev "$DEV" parent 1: protocol ip prio 2 u32 \
    match ip tos 0x88 0xfc \
    flowid 1:20

echo "QoS configurada com sucesso (Video=${VIDEO_RATE}/${VIDEO_CEIL}, BE=${BE_RATE}/${BE_CEIL})."