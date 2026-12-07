# Checklist de Benchmarks na AWS EC2

## 1. Infraestrutura (Consola AWS)
Criar **3 instâncias EC2** na mesma região, **mesma VPC e mesma sub-rede**:
* **Nomes:** `bench-client`, `bench-lb`, `bench-backend`
* **AMI:** Ubuntu Server 24.04 LTS (x86_64)
* **Tipo:** `c6i.2xlarge` (8 vCPUs, 16 GB RAM, driver ENA com suporte XDP nativo) `c6i.xlarge` 
* **Placement Group:** Criar um *Cluster Placement Group* e associar as 3 instâncias (latência mínima entre nós)
* **Security Group:**
  * TCP `22` (SSH) — apenas o teu IP
  * Todo o tráfego (`All traffic`) — origem: o próprio Security Group (comunicação livre entre os 3 nós)

Anotar os **IPs privados** das 3 máquinas:
* `CLIENT_IP` (ex: `10.0.0.10`)
* `LB_IP` (ex: `10.0.0.20`)
* `BACKEND_IP` (ex: `10.0.0.30`)

---

## 2. Bootstrap (nas 3 instâncias)
```bash
git clone https://github.com/DuarteFernandes00/ProjetDevlop.git
cd ProjetDevlop
./aws/bootstrap.sh