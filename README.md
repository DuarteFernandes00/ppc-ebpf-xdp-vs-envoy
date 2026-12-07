# Evaluating eBPF/XDP vs. Userspace Proxies for High-Concurrency Load Balancing

Empirical study comparing a userspace Layer 7 reverse proxy (**Envoy v1.31.0**) against a custom kernel-space Layer 4 stateless load balancer (**eBPF/XDP**) under high concurrency.

**Author:** Duarte Fernandes (`fc55327@alunos.ciencias.ulisboa.pt`)  
**Course:** Programação Paralela e Concorrente — MSc in Computer Science (MEI), Faculdade de Ciências, Universidade de Lisboa (2026/2027)

---

## Key Findings (AWS EC2 `c6i`, n = 10 runs after 5s warm-up)

| Metric | Envoy (8 workers, L7) | eBPF/XDP (Native, L4) | Improvement |
| :--- | :---: | :---: | :---: |
| **Peak Median Throughput** (500 conns) | 71,666 RPS | **390,005 RPS** | **5.44×** (up to **6.44×** at 5,000 conns) |
| **Median P99 Latency** (10,000 conns) | 230.77 ms | **44.45 ms** | **5.19× lower** (4.32×–5.81× across tiers) |
| **Load Balancer Active CPU** (sweep avg) | 94.2% (100% plateau) | **3.1%** (SoftIRQ only) | **~30× lower CPU** |
| **HTTP Errors / NIC Drops** | 0 / 0 | 0 / 0 | 100% clean runs |

* **Statistical Validation:** Two-sided Mann–Whitney U tests confirm significance across all concurrency levels ($p < 0.001$, Cliff's $\vert{}\delta\vert{} = 1.00$ for 500–10,000 connections; $p = 0.0028$, $\delta = -0.80$ for P99 at 100 connections).
* **Envoy Multi-Core Scaling (1,000 conns):** Scales near-linearly from 1 to 4 workers (`3.89×` speedup, `97.4%` efficiency), dropping to `4.78×` (`59.7%` efficiency) at 8 workers due to SMT/Hyper-Threading contention across `c6i.2xlarge`'s 4 physical cores.

---

## Repository Structure

```text
.
├── paper/                          # LaTeX source (main.tex, references.bib, figures/) and compiled PDF
├── aws/                            # Distributed AWS EC2 setup & benchmarking scripts
│   ├── xdp_lb_aws.c                # Native eBPF/XDP L4 TCP NAT load balancer (XDP_TX)
│   ├── envoy-aws.yaml              # Envoy v1.31.0 configuration (circuit breakers > 10k)
│   ├── bootstrap.sh                # Instance provisioning helper
│   ├── run_aws_bench_stats.py      # Replicated benchmark harness (5s warm-up + 10x6s runs)
│   ├── run_aws_bench.py            # 15s steady-state sweep harness (used with CPU profiling)
│   └── README.md                   # AWS-specific deployment notes
├── resultados_aws/                 # Raw AWS CSV datasets, statistical summary & boxplots
│   ├── aws_envoy_conns_stats.csv   # Envoy concurrency sweep (n = 10)
│   ├── aws_xdp_conns_stats.csv     # eBPF/XDP concurrency sweep (n = 10)
│   ├── aws_envoy_cores_stats.csv   # Envoy worker scaling 1–8 threads (n = 10)
│   ├── aws_*_lb.csv                # mpstat CPU & NIC drop profiling logs
│   ├── analise_estatistica_aws.py  # Shapiro-Wilk, Mann-Whitney U, Cliff's delta & boxplots
│   └── resumo_estatistico_aws.csv  # Generated statistical summary table
├── graficos/                       # Local & CPU profiling figures
├── xdp_lb.c                        # Local namespace eBPF/XDP load balancer
├── setup_net.sh                    # Local Linux Network Namespaces topology setup
├── run_benchmark.py                # Local Envoy benchmark orchestration
├── run_xdp_benchmark.py            # Local eBPF/XDP benchmark orchestration
├── gerar_graficos.py               # Local & CPU chart generator
└── resultados_*.csv                # Raw local benchmark CSVs
```

---

## Reproducing the Statistical Analysis & Figures (Offline)

All tables, statistical tests, and primary figures in the paper can be regenerated directly from the included raw CSV datasets without spinning up AWS instances.

### Prerequisites
```bash
pip install numpy pandas scipy matplotlib
```

### Run Statistical Analysis & Boxplots (AWS n = 10)
```bash
cd resultados_aws
python3 analise_estatistica_aws.py
```
This regenerates `resumo_estatistico_aws.csv`, `stats_boxplot_rps.png`, `stats_boxplot_p99.png`, and `stats_envoy_workers.png`.

### Regenerate Local & CPU Profiling Figures
From the repository root:
```bash
python3 gerar_graficos.py
```

---

## Reproducing the Experiments

### Phase 1: Local Linux Network Namespaces
Requires Linux with `iproute2`, `clang`, `nginx`, `wrk`, and `envoy` (`v1.31.0`):
```bash
clang -O2 -g -target bpf -c xdp_lb.c -o xdp_lb.o
sudo ./setup_net.sh
sudo python3 run_benchmark.py
sudo python3 run_xdp_benchmark.py
```

### Phase 2: Distributed AWS EC2 Topology (`eu-north-1a`)
* **Instances:** `bench-client` (`c6i.xlarge`), `bench-lb` (`c6i.2xlarge`), `bench-backend` (`c6i.xlarge`) running Ubuntu 24.04.5 LTS (`Linux 7.0.0-1021-aws`).
* **Compile & Attach Native XDP on `bench-lb`** (update IPs/MACs in `aws/xdp_lb_aws.c` via `ip neigh show dev ens5`):
  ```bash
  clang -O2 -g -target bpf -c aws/xdp_lb_aws.c -o aws/xdp_lb_aws.o
  sudo ip link set dev ens5 mtu 1500
  sudo ethtool -L ens5 combined 4
  sudo ip link set dev ens5 xdp obj aws/xdp_lb_aws.o sec xdp/lb
  ```
* **Run Envoy on `bench-lb`** (replace `8` with `1`, `2`, `4`, or `8` for worker scaling):
  ```bash
  ulimit -n 65535
  envoy -c aws/envoy-aws.yaml --concurrency 8
  ```
* **Execute Statistical Sweeps on `bench-client`:**
  ```bash
  python3 aws/run_aws_bench_stats.py aws_envoy_conns_stats.csv conns
  python3 aws/run_aws_bench_stats.py aws_envoy_cores_stats.csv worker 8
  python3 aws/run_aws_bench_stats.py aws_xdp_conns_stats.csv conns
  ```

---

## Academic Integrity & AI Tools Disclosure
In accordance with course guidelines, Google Gemini and GitHub Copilot were used to assist with Python analysis/plotting scripts, Linux/AWS ENA troubleshooting, and English phrasing. All experiments, deployments, raw measurements, and statistical validations were executed and verified by the author.