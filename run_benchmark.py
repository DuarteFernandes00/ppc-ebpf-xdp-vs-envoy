import csv
import re
import subprocess
import time

def run_cmd(cmd):
    subprocess.run(cmd, shell=True, check=True)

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

def test_envoy(cores, conns):
    print(f"\n--- Envoy | {cores} core(s) | {conns} ligações (10s) ---")
    envoy_proc = subprocess.Popen(
        ["sudo", "ip", "netns", "exec", "ns-lb", "./envoy", "-c", "envoy-demo.yaml", "--concurrency", str(cores)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(2)

    try:
        wrk_cmd = f"ulimit -n 65535 && wrk -t4 -c{conns} -d10s --latency http://10.0.1.2:8080/"
        result = subprocess.run(
            ["sudo", "ip", "netns", "exec", "ns-client", "bash", "-c", wrk_cmd],
            capture_output=True,
            text=True,
        )
        rps, lat_avg, lat_p99, errors = parse_wrk_output(result.stdout)
        print(f"Resultado: {rps} RPS | Média: {lat_avg} | P99: {lat_p99} | Erros: {errors}")
        return rps, lat_avg, lat_p99, errors
    finally:
        envoy_proc.terminate()
        subprocess.run("sudo killall envoy 2>/dev/null", shell=True)
        time.sleep(1)

print("1. A configurar a topologia e Nginx...")
run_cmd("./setup_net.sh")
subprocess.run("sudo ip netns exec ns-backend nginx -s stop 2>/dev/null", shell=True)
run_cmd("sudo ip netns exec ns-backend nginx -c $(pwd)/nginx-backend.conf")

try:
    # Experiência A: Escalabilidade por Cores (100 ligações fixas)
    with open("resultados_envoy_cores.csv", mode="w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Cores", "Requests/sec", "Latencia Media", "Latencia P99", "Erros"])
        for cores in [1, 2, 4, 6, 8]:
            writer.writerow([cores, *test_envoy(cores, 100)])

    # Experiência B: Concorrência Envoy 8 cores (1-para-1 com XDP)
    with open("resultados_envoy_conns.csv", mode="w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Ligacoes", "Requests/sec", "Latencia Media", "Latencia P99", "Erros"])
        for conns in [100, 500, 1000, 2000]:
            writer.writerow([conns, *test_envoy(8, conns)])

finally:
    print("\nA limpar Nginx...")
    subprocess.run("sudo ip netns exec ns-backend nginx -s stop 2>/dev/null", shell=True)

print("Concluído: resultados_envoy_cores.csv e resultados_envoy_conns.csv gerados.")