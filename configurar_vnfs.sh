#!/bin/bash
set -e

cd "$(dirname "$0")"

echo "=== Classificacao DSCP ==="

docker cp vnfs/vnf_cls.nft mn.vnf_cls:/tmp/cls.nft
docker exec mn.vnf_cls nft delete table ip classificacao 2>/dev/null || true
docker exec mn.vnf_cls nft -f /tmp/cls.nft

echo "=== Controlo de acesso ==="

docker cp vnfs/vnf_acl.nft mn.vnf_acl:/tmp/acl.nft
docker exec mn.vnf_acl nft delete table inet acl 2>/dev/null || true
docker exec mn.vnf_acl nft -f /tmp/acl.nft

echo "=== Policiamento e escalonamento ==="

docker cp vnfs/vnf_qos.sh mn.vnf_qos:/tmp/qos.sh
docker exec mn.vnf_qos bash /tmp/qos.sh

echo "=== VNFs configuradas ==="
