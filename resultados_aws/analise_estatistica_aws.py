import re
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib.pyplot as plt

def parse_lat_ms(val):
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    m = re.match(r"^([0-9.]+)\s*(ns|us|µs|ms|s)$", s)
    if not m:
        return np.nan
    num, unit = float(m.group(1)), m.group(2)
    factors = {"ns": 1e-6, "us": 1e-3, "µs": 1e-3, "ms": 1.0, "s": 1000.0}
    return num * factors[unit]

def cliffs_delta(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    gt = sum(xi > yj for xi in x for yj in y)
    lt = sum(xi < yj for xi in x for yj in y)
    d = (gt - lt) / (len(x) * len(y))
    ad = abs(d)
    if ad < 0.147:
        mag = "negligible"
    elif ad < 0.33:
        mag = "small"
    elif ad < 0.474:
        mag = "medium"
    else:
        mag = "large"
    return d, mag

def shapiro_info(arr):
    arr = np.asarray(arr, dtype=float)
    if len(arr) < 3 or np.allclose(arr, arr[0]):
        return np.nan, np.nan, False
    w, p = stats.shapiro(arr)
    return w, p, (p > 0.05)

def add_jittered_points(ax, datasets, positions, color, seed=42):
    rng = np.random.default_rng(seed)
    for position, values in zip(positions, datasets):
        jitter = rng.uniform(-0.06, 0.06, size=len(values))
        ax.scatter(position + jitter, values, s=24, color=color, alpha=0.85,
                   edgecolors="white", linewidths=0.4, zorder=3)

def annotate_medians(ax, datasets, positions, color, formatter, offset=(0, 7), valign="bottom"):
    for position, values in zip(positions, datasets):
        median = np.median(values)
        ax.annotate(formatter(median), (position, median), textcoords="offset points",
                    xytext=offset, ha="center", va=valign, color=color,
                    fontsize=8, fontweight="bold")

def load_conns(path, label):
    df = pd.read_csv(path)
    df["Sistema"] = label
    df["rps"] = df["Requests/sec"].astype(float)
    df["avg_ms"] = df["Latencia Media"].apply(parse_lat_ms)
    df["p99_ms"] = df["Latencia P99"].apply(parse_lat_ms)
    df["Ligacoes"] = df["Ligacoes"].astype(int)
    return df

envoy_df = load_conns("aws_envoy_conns_stats.csv", "Envoy (L7)")
xdp_df = load_conns("aws_xdp_conns_stats.csv", "eBPF/XDP (L4)")
cores_df = pd.read_csv("aws_envoy_cores_stats.csv")
cores_df["rps"] = cores_df["Requests/sec"].astype(float)
cores_df["avg_ms"] = cores_df["Latencia Media"].apply(parse_lat_ms)
cores_df["p99_ms"] = cores_df["Latencia P99"].apply(parse_lat_ms)
cores_df["Workers"] = cores_df["Workers"].astype(int)

conns_levels = sorted(envoy_df["Ligacoes"].unique())
rows = []

print("\n=== ANALISE ESTATISTICA: eBPF/XDP vs ENVOY (n=10 por nivel) ===\n")
for c in conns_levels:
    e_sub = envoy_df[envoy_df["Ligacoes"] == c]
    x_sub = xdp_df[xdp_df["Ligacoes"] == c]

    for metric, col in [("RPS", "rps"), ("Lat_Avg_ms", "avg_ms"), ("Lat_P99_ms", "p99_ms")]:
        ea = e_sub[col].to_numpy()
        xa = x_sub[col].to_numpy()

        _, p_sw_e, norm_e = shapiro_info(ea)
        _, p_sw_x, norm_x = shapiro_info(xa)
        u_stat, p_mw = stats.mannwhitneyu(xa, ea, alternative="two-sided")
        delta, mag = cliffs_delta(xa, ea)

        med_e, iqr_e = np.median(ea), np.percentile(ea, 75) - np.percentile(ea, 25)
        med_x, iqr_x = np.median(xa), np.percentile(xa, 75) - np.percentile(xa, 25)
        ratio = (np.median(xa) / np.median(ea)) if metric == "RPS" else (np.median(ea) / np.median(xa))

        rows.append({
            "Ligacoes": c,
            "Metrica": metric,
            "Envoy_Mediana": med_e,
            "Envoy_IQR": iqr_e,
            "XDP_Mediana": med_x,
            "XDP_IQR": iqr_x,
            "Razao_Melhoria": ratio,
            "Shapiro_p_Envoy": p_sw_e,
            "Shapiro_p_XDP": p_sw_x,
            "Normal_Ambos": norm_e and norm_x,
            "MannWhitney_U": u_stat,
            "p_value": p_mw,
            "Cliffs_delta": delta,
            "Effect_size": mag,
        })

        print(
            f"c={c:>5} | {metric:<10} | "
            f"Envoy med={med_e:9.2f} (IQR={iqr_e:7.2f}) | "
            f"XDP med={med_x:9.2f} (IQR={iqr_x:7.2f}) | "
            f"p={p_mw:.2e} | delta={delta:+.2f} ({mag})"
        )

res_df = pd.DataFrame(rows)
res_df.to_csv("resumo_estatistico_aws.csv", index=False)
print("\nGuardado: resumo_estatistico_aws.csv")

# --- Graficos ---
plt.rcParams.update({
    "font.size": 10,
    "axes.titlesize": 13,
    "axes.labelsize": 11,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 9,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.alpha": 0.3,
})

# 1. Boxplot RPS
fig, ax = plt.subplots(figsize=(10, 5.2))
positions = np.arange(len(conns_levels), dtype=float)
group_offset = 0.25
envoy_positions = positions - group_offset
xdp_positions = positions + group_offset
width = 0.42
e_rps_data = [envoy_df[envoy_df["Ligacoes"] == c]["rps"].values for c in conns_levels]
x_rps_data = [xdp_df[xdp_df["Ligacoes"] == c]["rps"].values for c in conns_levels]

medianprops = {"color": "#d62728", "linewidth": 1.8}
flierprops = {
    "marker": "D",
    "markerfacecolor": "none",
    "markeredgecolor": "#222222",
    "markeredgewidth": 1.1,
    "markersize": 6,
    "linestyle": "none",
}
bp1 = ax.boxplot(e_rps_data, positions=envoy_positions, widths=width, patch_artist=True,
                 medianprops=medianprops, flierprops=flierprops, showfliers=True)
bp2 = ax.boxplot(x_rps_data, positions=xdp_positions, widths=width, patch_artist=True,
                 medianprops=medianprops, flierprops=flierprops, showfliers=True)

for box in bp1["boxes"]:
    box.set(facecolor="#9ecae1", edgecolor="#08519c")
for box in bp2["boxes"]:
    box.set(facecolor="#a1d99b", edgecolor="#006d2c")

add_jittered_points(ax, e_rps_data, envoy_positions, "#08519c", seed=42)
add_jittered_points(ax, x_rps_data, xdp_positions, "#006d2c", seed=43)
annotate_medians(ax, e_rps_data, envoy_positions, "#08519c",
                 lambda value: f"{value / 1000:.1f}k")
annotate_medians(ax, x_rps_data, xdp_positions, "#006d2c",
                 lambda value: f"{value / 1000:.1f}k")
ax.set_xticks(positions)
ax.set_xticklabels([str(c) for c in conns_levels])
ax.set_xlim(-0.65, len(positions) - 0.35)
ax.set_xlabel("Concurrent Connections")
ax.set_ylabel("Requests / sec (RPS)")
ax.set_title("AWS c6i Throughput Distribution (n = 10 runs after warm-up)")
ax.margins(y=0.12)
ax.legend([bp1["boxes"][0], bp2["boxes"][0]], ["Envoy (L7)", "eBPF/XDP (L4)"],
          loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False)
fig.tight_layout(rect=(0, 0, 0.82, 1))
plt.savefig("stats_boxplot_rps.png", dpi=300)
plt.close()

# 2. Boxplot P99 Latency (ms)
fig, ax = plt.subplots(figsize=(10, 5.2))
e_p99_data = [envoy_df[envoy_df["Ligacoes"] == c]["p99_ms"].values for c in conns_levels]
x_p99_data = [xdp_df[xdp_df["Ligacoes"] == c]["p99_ms"].values for c in conns_levels]

bp1 = ax.boxplot(e_p99_data, positions=envoy_positions, widths=width, patch_artist=True,
                 medianprops=medianprops, flierprops=flierprops, showfliers=True)
bp2 = ax.boxplot(x_p99_data, positions=xdp_positions, widths=width, patch_artist=True,
                 medianprops=medianprops, flierprops=flierprops, showfliers=True)

for box in bp1["boxes"]:
    box.set(facecolor="#9ecae1", edgecolor="#08519c")
for box in bp2["boxes"]:
    box.set(facecolor="#a1d99b", edgecolor="#006d2c")

add_jittered_points(ax, e_p99_data, envoy_positions, "#08519c", seed=42)
add_jittered_points(ax, x_p99_data, xdp_positions, "#006d2c", seed=43)
annotate_medians(ax, e_p99_data, envoy_positions, "#08519c",
                 lambda value: f"{value:.2f}ms" if value < 1 else f"{value:.1f}ms",
                 offset=(0, -8), valign="top")
annotate_medians(ax, x_p99_data, xdp_positions, "#006d2c",
                 lambda value: f"{value:.2f}ms" if value < 1 else f"{value:.1f}ms",
                 offset=(0, -8), valign="top")
ax.set_yscale("log")
ax.set_xticks(positions)
ax.set_xticklabels([str(c) for c in conns_levels])
ax.set_xlim(-0.65, len(positions) - 0.35)
ax.set_xlabel("Concurrent Connections")
ax.set_ylabel("P99 Latency (ms, log scale)")
ax.set_title("AWS c6i P99 Latency Distribution (n = 10 runs after warm-up)")
ax.margins(y=0.12)
ax.legend([bp1["boxes"][0], bp2["boxes"][0]], ["Envoy (L7)", "eBPF/XDP (L4)"],
          loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False)
fig.tight_layout(rect=(0, 0, 0.82, 1))
plt.savefig("stats_boxplot_p99.png", dpi=300)
plt.close()

# 3. Escalabilidade de workers do Envoy (1, 2, 4, 8)
w_levels = sorted(cores_df["Workers"].unique())
fig, ax = plt.subplots(figsize=(10, 5.2))
worker_positions = np.arange(len(w_levels), dtype=float)
w_data = [cores_df[cores_df["Workers"] == w]["rps"].values for w in w_levels]
bp = ax.boxplot(w_data, positions=worker_positions, widths=0.45, patch_artist=True,
                medianprops=medianprops, flierprops=flierprops, showfliers=True)
for box in bp["boxes"]:
    box.set(facecolor="#c6dbef", edgecolor="#08519c")

add_jittered_points(ax, w_data, worker_positions, "#08519c", seed=44)
medians = [np.median(d) for d in w_data]
ax.plot(worker_positions, medians, marker="o", color="#d62728", markerfacecolor="white",
        markeredgecolor="#d62728", linewidth=1.2, label="Median RPS", zorder=4)
ax.margins(y=0.12)
for position, median in zip(worker_positions, medians):
    ax.annotate(f"{median / 1000:.1f}k", (position, median), textcoords="offset points",
                xytext=(0, 7), ha="center", va="bottom", color="#d62728",
                fontsize=8, fontweight="bold")
ax.set_xticks(worker_positions)
ax.set_xticklabels([str(w) for w in w_levels])
ax.set_xlabel("Envoy Worker Threads")
ax.set_ylabel("Requests / sec (RPS) @ 1000 conns")
ax.set_title("Envoy Worker Scaling on AWS c6i.2xlarge (n = 10 runs)")
ax.legend()
fig.tight_layout()
plt.savefig("stats_envoy_workers.png", dpi=300)
plt.close()

print("Gerados: stats_boxplot_rps.png, stats_boxplot_p99.png, stats_envoy_workers.png")
