import csv
import os
import re
import subprocess
import sys
import time

TARGET = "http://172.31.24.201:8080/"
WARMUP_SECS = 5
RUN_SECS = 6
REPS = 10
CONNS_LIST = [100, 500, 1000, 2000, 5000, 10000]

def parse_wrk(output):
    rps = re.search(r"Requests/sec:\s+([0-9.]+)", output)
    lat_avg = re.search(r"Latency\s+([0-9.]+[a-z]+)", output)
    lat_p99 = re.search(r"99%\s+([0-9.]+[a-z]+)", output)
    non2xx = re.search(r"Non-2xx or 3xx responses:\s+(\d+)", output)
    sock = re.search(r"Socket errors: connect (\d+), read (\d+), write (\d+), timeout (\d+)", output)
    errs = int(non2xx.group(1)) if non2xx else 0
    if sock:
        errs += sum(int(x) for x in sock.groups())
    return (
        rps.group(1) if rps else "0",
        lat_avg.group(1) if lat_avg else "0",
        lat_p99.group(1) if lat_p99 else "0",
        errs,
    )

def run_wrk(conns, secs):
    cmd = f"ulimit -n 65535 && wrk -t8 -c{conns} -d{secs}s --latency {TARGET}"
    res = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)
    return parse_wrk(res.stdout)

if len(sys.argv) < 3:
    print("Uso:")
    print("  python3 run_aws_bench_stats.py <ficheiro.csv> conns")
    print("  python3 run_aws_bench_stats.py <ficheiro.csv> worker <num_workers>")
    sys.exit(1)

csv_file = sys.argv[1]
mode = sys.argv[2]

if mode == "conns":
    with open(csv_file, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Ligacoes", "Rep", "Requests/sec", "Latencia Media", "Latencia P99", "Erros"])
        for conns in CONNS_LIST:
            print(f"\n=== Warm-up {conns} ligacoes ({WARMUP_SECS}s, descartado) ===", flush=True)
            run_wrk(conns, WARMUP_SECS)
            time.sleep(1)
            for rep in range(1, REPS + 1):
                rps, avg, p99, errs = run_wrk(conns, RUN_SECS)
                print(f"  c={conns:>5} | rep {rep:>2}/{REPS} | {rps:>10} RPS | avg {avg:>8} | p99 {p99:>8} | errs={errs}", flush=True)
                w.writerow([conns, rep, rps, avg, p99, errs])
                f.flush()
                time.sleep(1)
elif mode == "worker":
    workers = sys.argv[3]
    conns = 1000
    exists = os.path.exists(csv_file) and os.path.getsize(csv_file) > 0
    with open(csv_file, "a", newline="") as f:
        w = csv.writer(f)
        if not exists:
            w.writerow(["Workers", "Rep", "Requests/sec", "Latencia Media", "Latencia P99", "Erros"])
        print(f"\n=== Warm-up {workers} workers @ {conns} ligacoes ({WARMUP_SECS}s, descartado) ===", flush=True)
        run_wrk(conns, WARMUP_SECS)
        time.sleep(1)
        for rep in range(1, REPS + 1):
            rps, avg, p99, errs = run_wrk(conns, RUN_SECS)
            print(f"  w={workers} | rep {rep:>2}/{REPS} | {rps:>10} RPS | avg {avg:>8} | p99 {p99:>8} | errs={errs}", flush=True)
            w.writerow([workers, rep, rps, avg, p99, errs])
            f.flush()
            time.sleep(1)

print(f"\nConcluido: {csv_file}")
