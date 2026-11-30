#!/bin/bash
set -e

echo "=== A instalar dependências base e eBPF/XDP ==="
sudo apt-get update
sudo apt-get install -y \
    clang llvm libbpf-dev gcc-multilib build-essential \
    linux-headers-$(uname -r) linux-tools-common linux-tools-$(uname -r) \
    ethtool nginx wrk curl python3 iproute2

echo "=== A transferir binário do Envoy (v1.31.0) ==="
if [ ! -f ./envoy ]; then
    curl -sL https://github.com/envoyproxy/envoy/releases/download/v1.31.0/envoy-1.31.0-linux-x86_64 -o envoy
    chmod +x envoy
fi

echo "=== A aumentar limites de sockets e file descriptors ==="
sudo sysctl -w net.core.somaxconn=65535 >/dev/null
sudo sysctl -w net.ipv4.ip_local_port_range="1024 65535" >/dev/null
sudo sysctl -w net.ipv4.tcp_tw_reuse=1 >/dev/null

echo "=== Bootstrap concluído! ==="