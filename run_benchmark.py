import subprocess
import time
import csv
import re

def run_cmd(cmd, check=True):
    return subprocess.run(cmd, shell=True, check=check, text=True, capture_output=True)

def parse_wrk_output(output):
    """Extrai RPS, Latência Média, Latência P99 e Erros do output do wrk."""
    rps = "0"
    lat_avg = "0"
    lat_p99 = "0"
    errors = "0"

    rps_match = re.search(r"Requests/sec:\s+([\d.]+)", output)
    if rps_match:
        rps = rps_match.group(1)

    lat_match = re.search(r"Latency\s+([\d.]+[a-z]+)", output)
    if lat_match:
        lat_avg = lat_match.group(1)

    p99_match = re.search(r"99%\s+([\d.]+[a-z]+)", output)
    if p99_match:
        lat_p99 = p99_match.group(1)

    err_match = re.search(r"Non-2xx or 3xx responses:\s+(\d+)", output)
    if err_match:
        errors = err_match.group(1)

    return rps, lat_avg, lat_p99, errors

print("1. A configurar a topologia de rede...")
run_cmd("./setup_net.sh")

print("2. A desativar checksum offload nas interfaces veth...")
for cmd in [
    "sudo ip netns exec ns-client ethtool -K veth-c rx off tx off",
    "sudo ip netns exec ns-lb ethtool -K veth-lb-c rx off tx off",
    "sudo ip netns exec ns-lb ethtool -K veth-lb-b rx off tx off",
    "sudo ip netns exec ns-backend ethtool -K veth-b rx off tx off",
]:
    run_cmd(cmd, check=False)

print("3. A aquecer a tabela ARP...")
run_cmd("sudo ip netns exec ns-lb ping -c 1 -W 1 10.0.1.1", check=False)
run_cmd("sudo ip netns exec ns-lb ping -c 1 -W 1 10.0.2.1", check=False)

print("4. A iniciar o Backend (Nginx) no ns-backend...")
run_cmd("sudo ip netns exec ns-backend nginx -s stop", check=False)
run_cmd("sudo ip netns exec ns-backend nginx -c $(pwd)/nginx-backend.conf")

csv_filename = "resultados_xdp.csv"
connections_to_test = [100, 500, 1000, 2000]

print("5. A carregar o programa eBPF/XDP nas interfaces...")
try:
    run_cmd("sudo ip netns exec ns-client ip link set dev veth-c xdp obj xdp_lb.o sec xdp/pass")
    run_cmd("sudo ip netns exec ns-backend ip link set dev veth-b xdp obj xdp_lb.o sec xdp/pass")
    run_cmd("sudo ip netns exec ns-lb ip link set dev veth-lb-c xdp obj xdp_lb.o sec xdp/lb")
    run_cmd("sudo ip netns exec ns-lb ip link set dev veth-lb-b xdp obj xdp_lb.o sec xdp/lb")

    test = run_cmd("sudo ip netns exec ns-client curl -s --max-time 2 http://10.0.1.2:8080/", check=False)
    if test.stdout.strip() != "OK":
        print(f"ERRO no teste curl! Resposta: '{test.stdout}' | Stderr: '{test.stderr}'")
    else:
        print("Conectividade XDP validada (200 OK)!")
        with open(csv_filename, mode="w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["Ligacoes", "Requests/sec", "Latencia Media", "Latencia P99", "Erros"])

            for conns in connections_to_test:
                print(f"\n--- A testar eBPF/XDP com {conns} ligações (10s) ---")
                wrk_cmd = (
                    f"sudo ip netns exec ns-client bash -c "
                    f"'ulimit -n 65535 && wrk -t4 -c{conns} -d10s --latency http://10.0.1.2:8080/'"
                )
                result = run_cmd(wrk_cmd, check=False)

                rps, lat_avg, lat_p99, errors = parse_wrk_output(result.stdout)
                print(f"Resultado: {rps} RPS | Média: {lat_avg} | P99: {lat_p99} | Erros: {errors}")
                writer.writerow([conns, rps, lat_avg, lat_p99, errors])
                time.sleep(1)

        print(f"\nResultados guardados de forma limpa em {csv_filename}.")

except subprocess.CalledProcessError as e:
    print(f"Erro ao executar comando: {e.cmd}")
    print(f"Stderr: {e.stderr}")

finally:
    print("6. A remover programas XDP e a limpar processos...")
    run_cmd("sudo ip netns exec ns-client ip link set dev veth-c xdp off", check=False)
    run_cmd("sudo ip netns exec ns-backend ip link set dev veth-b xdp off", check=False)
    run_cmd("sudo ip netns exec ns-lb ip link set dev veth-lb-c xdp off", check=False)
    run_cmd("sudo ip netns exec ns-lb ip link set dev veth-lb-b xdp off", check=False)
    run_cmd("sudo ip netns exec ns-backend nginx -s stop", check=False)