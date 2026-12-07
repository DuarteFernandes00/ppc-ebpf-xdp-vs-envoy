import os
import re
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "resultados_aws")
OUT_DIR = os.path.join(BASE_DIR, "graficos")
os.makedirs(OUT_DIR, exist_ok=True)

plt.rcParams.update({
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "font.size": 11,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

def parse_latency_ms(val):
    s = str(val).strip()
    m = re.match(r"([0-9.]+)\s*(us|ms|s)", s)
    if not m:
        return np.nan
    num, unit = float(m.group(1)), m.group(2)
    if unit == "us":
        return num / 1000.0
    if unit == "s":
        return num * 1000.0
    return num

def load_conns_csv(filename):
    df = pd.read_csv(os.path.join(DATA_DIR, filename))
    df["Latencia_Media_ms"] = df["Latencia Media"].apply(parse_latency_ms)
    df["Latencia_P99_ms"] = df["Latencia P99"].apply(parse_latency_ms)
    return df

def load_lb_csv(filename):
    rows = []
    with open(os.path.join(DATA_DIR, filename)) as f:
        header = f.readline().strip().split(",")
        for line in f:
            line = line.strip()
            if not line or line.startswith("rx_dropped_delta"):
                continue
            parts = line.split(",")
            if len(parts) == 5:
                rows.append([parts[0]] + [float(x) for x in parts[1:]])
    df = pd.DataFrame(rows, columns=header)
    df["total_cpu"] = 100.0 - df["idle"]
    return df

envoy_conns = load_conns_csv("aws_envoy_conns.csv")
xdp_conns = load_conns_csv("aws_xdp_conns.csv")
envoy_cores = load_conns_csv("aws_envoy_cores.csv")
envoy_8c_lb = load_lb_csv("aws_envoy_8c_lb.csv")
xdp_lb = load_lb_csv("aws_xdp_lb.csv")

# ---------------------------------------------------------
# 1. Throughput (RPS) vs. connections
# ---------------------------------------------------------
fig, ax = plt.subplots(figsize=(8.2, 5.0))
x = np.arange(len(envoy_conns))
w = 0.36

b1 = ax.bar(x - w/2, envoy_conns["Requests/sec"] / 1000, width=w,
            label="Envoy (8 worker threads, userspace)", color="#3b82f6")
b2 = ax.bar(x + w/2, xdp_conns["Requests/sec"] / 1000, width=w,
            label="eBPF/XDP (kernel-space)", color="#10b981")

ax.set_xticks(x)
ax.set_xticklabels(envoy_conns["Ligacoes"].astype(str))
ax.set_ylim(0, 435)
ax.set_xlabel("Concurrent Connections (wrk)")
ax.set_ylabel("Throughput (k RPS)")
ax.set_title("Throughput (AWS EC2): Envoy (8 worker threads) vs. eBPF/XDP", pad=28)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.11), ncol=2, frameon=False)

for bars in (b1, b2):
    for bar in bars:
        h = bar.get_height()
        ax.annotate(f"{h:.1f}k", (bar.get_x() + bar.get_width()/2, h),
                    ha="center", va="bottom", fontsize=8.5,
                    xytext=(0, 3), textcoords="offset points")

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "4_throughput_envoy_vs_xdp.png"))
plt.close(fig)

# ---------------------------------------------------------
# 2. Average and P99 latency vs. connections (log scale)
# ---------------------------------------------------------
fig, ax = plt.subplots(figsize=(8.2, 4.8))
conns = envoy_conns["Ligacoes"].astype(str)

ax.plot(conns, envoy_conns["Latencia_Media_ms"], marker="o", linestyle="--", color="#3b82f6", label="Envoy — Average")
ax.plot(conns, envoy_conns["Latencia_P99_ms"],   marker="s", linestyle="-",  color="#1d4ed8", label="Envoy — P99")
ax.plot(conns, xdp_conns["Latencia_Media_ms"],   marker="o", linestyle="--", color="#10b981", label="eBPF/XDP — Average")
ax.plot(conns, xdp_conns["Latencia_P99_ms"],     marker="s", linestyle="-",  color="#047857", label="eBPF/XDP — P99")

ax.set_yscale("log")
ax.set_xlabel("Concurrent Connections (wrk)")
ax.set_ylabel("Latency (ms) — logarithmic scale")
ax.set_title("Average and P99 Latency (AWS EC2): Envoy vs. eBPF/XDP")
ax.legend(loc="upper left")

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "5_latencia_envoy_vs_xdp.png"))
plt.close(fig)

# ---------------------------------------------------------
# 3. Envoy worker thread scalability (1, 2, 4, 8 workers)
# ---------------------------------------------------------
fig, ax1 = plt.subplots(figsize=(8.2, 5.2))
workers = envoy_cores["Cores"].values
rps_k = envoy_cores["Requests/sec"].values / 1000.0
ideal_k = rps_k[0] * (workers / workers[0])

ax1.plot(workers, rps_k, marker="o", linewidth=2.2, color="#3b82f6", label="Envoy (measured)")
ax1.plot(workers, ideal_k, linestyle="--", color="#94a3b8", label="Ideal linear scalability")
ax1.set_xticks(workers)
ax1.set_ylim(0, 130)
ax1.set_xlabel("Worker Threads (--concurrency)")
ax1.set_ylabel("Throughput (k RPS)", color="#1d4ed8")
ax1.set_title("Envoy Worker Thread Scalability (AWS EC2, @ 1000 connections)", pad=30)

for c, r in zip(workers, rps_k):
    speedup = r / rps_k[0]
    if c == 4:
        ax1.annotate(f"{r:.1f}k\n({speedup:.2f}x)", (c, r),
                     ha="center", va="top", fontsize=8.5,
                     xytext=(0, -10), textcoords="offset points")
    else:
        ax1.annotate(f"{r:.1f}k\n({speedup:.2f}x)", (c, r),
                     ha="center", va="bottom", fontsize=8.5,
                     xytext=(0, 8), textcoords="offset points")

ax2 = ax1.twinx()
ax2.spines["top"].set_visible(False)
ax2.plot(workers, envoy_cores["Latencia_P99_ms"], marker="^", linestyle=":", color="#ef4444", label="P99 Latency (ms)")
ax2.set_ylim(0, 98)
ax2.set_ylabel("P99 Latency (ms)", color="#ef4444", labelpad=12)

lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2,
           loc="upper center", bbox_to_anchor=(0.5, 1.12), ncol=3, frameon=False)

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "6_escalabilidade_envoy_cores.png"))
plt.close(fig)

# ---------------------------------------------------------
# 4. Average CPU utilization on the LB under load
# ---------------------------------------------------------
envoy_active = envoy_8c_lb[envoy_8c_lb["idle"] < 99.5]
xdp_active = xdp_lb[xdp_lb["idle"] < 99.5]

labels = ["Envoy (8 worker threads)", "eBPF/XDP"]
usr_vals  = [envoy_active["usr"].mean(),  xdp_active["usr"].mean()]
sys_vals  = [envoy_active["sys"].mean(),  xdp_active["sys"].mean()]
soft_vals = [envoy_active["soft"].mean(), xdp_active["soft"].mean()]
idle_vals = [envoy_active["idle"].mean(), xdp_active["idle"].mean()]

fig, ax = plt.subplots(figsize=(8.0, 4.8))
x_cpu = np.arange(len(labels))
w_cpu = 0.42

ax.bar(x_cpu, usr_vals,  w_cpu, label="User (%usr)",    color="#3b82f6")
ax.bar(x_cpu, sys_vals,  w_cpu, bottom=usr_vals, label="Kernel (%sys)", color="#f59e0b")
bottom_soft = np.array(usr_vals) + np.array(sys_vals)
ax.bar(x_cpu, soft_vals, w_cpu, bottom=bottom_soft, label="SoftIRQ (%soft)", color="#ef4444")
bottom_idle = bottom_soft + np.array(soft_vals)
ax.bar(x_cpu, idle_vals, w_cpu, bottom=bottom_idle, label="Idle (%idle)", color="#e2e8f0")

ax.set_xticks(x_cpu)
ax.set_xticklabels(labels)
ax.set_ylim(0, 110)
ax.set_ylabel("CPU Utilization on bench-lb (%)")
ax.set_title("Average CPU Distribution on the Load Balancer (AWS EC2, under load)")
ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False)

for i in range(len(labels)):
    busy = 100.0 - idle_vals[i]
    ax.text(i, 102.5, f"Active: {busy:.1f}%", ha="center", fontweight="bold", fontsize=10)

fig.tight_layout()
fig.savefig(os.path.join(OUT_DIR, "7_cpu_lb_envoy_vs_xdp.png"))
plt.close(fig)

print("Charts updated in:", OUT_DIR)