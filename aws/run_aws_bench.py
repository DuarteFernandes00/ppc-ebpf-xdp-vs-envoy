import csv
import re
import subprocess
import sys
import time

if len(sys.argv) < 3:
    print("Uso: python3 run_aws_bench.py <LB_PRIVATE_IP> <nome_csv>")
    print("Ex:  python3 run_aws_bench.py 10.0.0.20 aws_xdp.csv")
    sys.exit(1)

lb_ip = sys.argv[1]
csv_filename = sys.argv[2]
target = f"http://{lb_ip}:8080/"
connections_to_test = [100, 500, 1000, 2000, 5000, 10000]

def parse_wrk_output(output):
    rps = re.search(r"Requests/sec:\s+([\d.]+)", output)
    lat_avg = re.search(r"Latency\s+([\d.]+[a-zA-Z]+)", output)
    lat_p99 = re.search(r"99%\s+([\d.]+[a-zA-Z]+)", output)
    errors = re.search(r"Non-2xx or 3xx responses:\s+(\d+)", output)

    return (
        rps.group(1) if rps else "0",
        lat_avg.group(1) if lat_avg else "0",
        lat_p99.group(1) if lat_p99 else "0",
        errors.group(1) if errors else "0",
    )

with open(csv_filename, mode="w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["Ligacoes", "Requests/sec", "Latencia Media", "Latencia P99", "Erros"])

    for conns in connections_to_test:
        print(f"\n--- A testar {target} com {conns} ligações (15s) ---")
        cmd = f"ulimit -n 65535 && wrk -t8 -c{conns} -d15s --latency {target}"
        res = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True)

        rps, lat_avg, lat_p99, errors = parse_wrk_output(res.stdout)
        print(f"Resultado: {rps} RPS | Média: {lat_avg} | P99: {lat_p99} | Erros: {errors}")
        writer.writerow([conns, rps, lat_avg, lat_p99, errors])
        time.sleep(2)

print(f"\nGuardado em {csv_filename}.")