#!/bin/bash
set -e

DEV=vnf_qos-eth1

tc qdisc replace dev "$DEV" root handle 1: htb default 30

tc class add dev "$DEV" parent 1: classid 1:1 htb rate 9500kbit ceil 9500kbit

tc class add dev "$DEV" parent 1:1 classid 1:10 htb rate 1mbit ceil 1mbit prio 0

tc class add dev "$DEV" parent 1:1 classid 1:20 htb rate 5mbit ceil 9mbit prio 1

tc class add dev "$DEV" parent 1:1 classid 1:30 htb rate 2mbit ceil 9500kbit prio 2

tc qdisc add dev "$DEV" parent 1:10 handle 10: pfifo limit 20

tc qdisc add dev "$DEV" parent 1:20 handle 20: fq_codel

tc qdisc add dev "$DEV" parent 1:30 handle 30: fq_codel

tc filter add dev "$DEV" parent 1: protocol ip prio 1 u32 match ip tos 0xb8 0xfc police rate 1mbit burst 16k conform-exceed drop/ok flowid 1:10

tc filter add dev "$DEV" parent 1: protocol ip prio 2 u32 match ip tos 0x88 0xfc flowid 1:20

echo "QoS configurada com sucesso."
