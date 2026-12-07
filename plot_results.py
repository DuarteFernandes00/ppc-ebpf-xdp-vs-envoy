import argparse
import csv
import os
import re
import matplotlib.pyplot as plt


def parse_latency_ms(val):
    """Converte strings do wrk ('486.58us', '10.74ms', '1.20s') para ms."""
    m = re.match(r"([\d.]+)\s*(us|ms|s)", val.strip().lower())
    if not m:
        return 0.0
    num, unit = float(m.group(1)), m.group(2)
    if unit == "us":
        return num / 1000.0
    if unit == "s":
        return num * 1000.0
    return num


def load_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def fmt_rps(v):
    return f"{v/1000:.1f}k" if v >= 1000 else f"{v:.0f}"


def plot_envoy_cores(rows, out_dir):
    cores = [int(r["Cores"]) for r in rows]
    rps = [float(r["Requests/sec"]) for r in rows]
    ideal = [rps[0] * (c / cores[0]) for c in cores]

    plt.figure(figsize=(8, 5))
    plt.plot(cores, rps, marker="o", linewidth=2.2, color="#1f77b4", label="Envoy (measured)")
    plt.plot(cores, ideal, linestyle="--", linewidth=1.5, color="#888888", label="Ideal linear scalability")

    for c, v in zip(cores, rps):
        plt.annotate(fmt_rps(v), (c, v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9)

    plt.title("Envoy Scalability by Number of CPU Cores (100 Connections)")
    plt.xlabel("CPU Cores (--concurrency)")
    plt.ylabel("Throughput (Requests/sec)")
    plt.xticks(cores)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, "1_envoy_escalabilidade.png"), dpi=300)
    plt.close()


def plot_throughput(envoy_rows, xdp_rows, out_dir):
    labels = [r["Ligacoes"] for r in envoy_rows]
    x = list(range(len(labels)))
    envoy_rps = [float(r["Requests/sec"]) for r in envoy_rows]
    xdp_rps = [float(r["Requests/sec"]) for r in xdp_rows]

    plt.figure(figsize=(8, 5))
    plt.plot(x, xdp_rps, marker="s", linewidth=2.2, color="#2ca02c", label="eBPF/XDP (L4 Kernel)")
    plt.plot(x, envoy_rps, marker="o", linewidth=2.2, color="#1f77b4", label="Envoy 8 cores (L7 Userspace)")

    for i, v in enumerate(xdp_rps):
        plt.annotate(fmt_rps(v), (i, v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9, color="#2ca02c")
    for i, v in enumerate(envoy_rps):
        plt.annotate(fmt_rps(v), (i, v), textcoords="offset points", xytext=(0, -14), ha="center", fontsize=9, color="#1f77b4")

    plt.title("Throughput: Envoy (8 cores) vs. eBPF/XDP")
    plt.xlabel("Concurrent Connections")
    plt.ylabel("Throughput (Requests/sec)")
    plt.xticks(x, labels)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.legend()
    plt.margins(y=0.15)
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, "2_throughput_envoy_vs_xdp.png"), dpi=300)
    plt.close()


def plot_p99(envoy_rows, xdp_rows, out_dir):
    labels = [r["Ligacoes"] for r in envoy_rows]
    x = list(range(len(labels)))
    envoy_p99 = [parse_latency_ms(r["Latencia P99"]) for r in envoy_rows]
    xdp_p99 = [parse_latency_ms(r["Latencia P99"]) for r in xdp_rows]
    envoy_err = [int(r["Erros"]) for r in envoy_rows]
    xdp_err = [int(r["Erros"]) for r in xdp_rows]

    plt.figure(figsize=(8, 5))
    plt.plot(x, xdp_p99, marker="s", linewidth=2.2, color="#2ca02c", label="eBPF/XDP P99")
    plt.plot(x, envoy_p99, marker="o", linewidth=2.2, color="#1f77b4", label="Envoy 8 cores P99")

    for i, (v, err) in enumerate(zip(xdp_p99, xdp_err)):
        txt = f"{v:.1f}ms" + (f"\n({err} err)" if err > 0 else "")
        plt.annotate(txt, (i, v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8.5,
                     color="#d62728" if err > 0 else "#2ca02c")

    for i, (v, err) in enumerate(zip(envoy_p99, envoy_err)):
        txt = f"{v:.1f}ms" + (f"\n(Errors: {err}!)" if err > 0 else "")
        plt.annotate(txt, (i, v), textcoords="offset points", xytext=(0, -18 if err == 0 else 10), ha="center", fontsize=8.5,
                     color="#d62728" if err > 0 else "#1f77b4", fontweight="bold" if err > 0 else "normal")

    plt.title("HTTP P99 Latency and Errors: Envoy (8 CPU Cores) vs. eBPF/XDP")
    plt.xlabel("Concurrent Connections")
    plt.ylabel("P99 Latency (ms)")
    plt.xticks(x, labels)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.legend()
    plt.margins(y=0.15)
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, "3_latencia_p99_e_erros.png"), dpi=300)
    plt.close()


def main():
    parser = argparse.ArgumentParser(description="Generate charts from benchmark CSV files.")
    parser.add_argument("--envoy-cores", default="resultados_envoy_cores.csv")
    parser.add_argument("--envoy-conns", default="resultados_envoy_conns.csv")
    parser.add_argument("--xdp-conns", default="resultados_xdp.csv")
    parser.add_argument("--out-dir", default="graficos")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    if os.path.exists(args.envoy_cores):
        plot_envoy_cores(load_csv(args.envoy_cores), args.out_dir)

    if os.path.exists(args.envoy_conns) and os.path.exists(args.xdp_conns):
        envoy_rows = load_csv(args.envoy_conns)
        xdp_rows = load_csv(args.xdp_conns)
        plot_throughput(envoy_rows, xdp_rows, args.out_dir)
        plot_p99(envoy_rows, xdp_rows, args.out_dir)

    print(f"Charts generated in '{args.out_dir}/'.")


if __name__ == "__main__":
    main()