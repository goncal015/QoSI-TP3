FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y \
    iproute2 \
    iputils-ping \
    net-tools \
    iperf3 \
    nftables \
    tcpdump \
    python3 \
    python3-pip \
    python3-scapy \
    curl \
    procps \
    && rm -rf /var/lib/apt/lists/*

CMD ["/bin/bash"]
