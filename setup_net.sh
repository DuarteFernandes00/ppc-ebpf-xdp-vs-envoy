#!/bin/bash
set -e

# Limpar configuração anterior se existir
sudo ip netns del ns-client 2>/dev/null || true
sudo ip netns del ns-lb 2>/dev/null || true
sudo ip netns del ns-backend 2>/dev/null || true

# 1. Criar os 3 namespaces
sudo ip netns add ns-client
sudo ip netns add ns-lb
sudo ip netns add ns-backend

# 2. Criar cabos virtuais (veth pairs)
sudo ip link add veth-c type veth peer name veth-lb-c
sudo ip link add veth-b type veth peer name veth-lb-b

# 3. Ligar os cabos aos namespaces respetivos
sudo ip link set veth-c netns ns-client
sudo ip link set veth-lb-c netns ns-lb
sudo ip link set veth-lb-b netns ns-lb
sudo ip link set veth-b netns ns-backend

# 4. Configurar IPs e levantar interfaces no Cliente (10.0.1.0/24)
sudo ip netns exec ns-client ip addr add 10.0.1.1/24 dev veth-c
sudo ip netns exec ns-client ip link set veth-c up
sudo ip netns exec ns-client ip link set lo up

# 5. Configurar IPs e levantar interfaces no Load Balancer
sudo ip netns exec ns-lb ip addr add 10.0.1.2/24 dev veth-lb-c
sudo ip netns exec ns-lb ip addr add 10.0.2.2/24 dev veth-lb-b
sudo ip netns exec ns-lb ip link set veth-lb-c up
sudo ip netns exec ns-lb ip link set veth-lb-b up
sudo ip netns exec ns-lb ip link set lo up
sudo ip netns exec ns-lb sysctl -w net.ipv4.ip_forward=1 >/dev/null

# 6. Configurar IPs e levantar interfaces no Backend (10.0.2.0/24)
sudo ip netns exec ns-backend ip addr add 10.0.2.1/24 dev veth-b
sudo ip netns exec ns-backend ip link set veth-b up
sudo ip netns exec ns-backend ip link set lo up

# 7. Adicionar rotas para o Cliente e Backend saberem falar através do LB
sudo ip netns exec ns-client ip route add 10.0.2.0/24 via 10.0.1.2
sudo ip netns exec ns-backend ip route add 10.0.1.0/24 via 10.0.2.2

echo "Topologia criada com sucesso!"
