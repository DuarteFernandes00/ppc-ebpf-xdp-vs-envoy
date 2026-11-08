import subprocess
import time

def run_cmd(cmd):
    subprocess.run(cmd, shell=True, check=True)

print("1. A configurar a topologia de rede (Namespaces)...")
run_cmd("./setup_net.sh")

print("2. A iniciar o Backend (Nginx) no ns-backend...")
# Para qualquer nginx antigo e arranca um novo silencioso
subprocess.run("sudo ip netns exec ns-backend nginx -s stop 2>/dev/null", shell=True)
run_cmd("sudo ip netns exec ns-backend nginx -c $(pwd)/nginx-backend.conf")

print("3. A iniciar o Envoy no ns-lb (1 core)...")
envoy_proc = subprocess.Popen(
    ["sudo", "ip", "netns", "exec", "ns-lb", "./envoy", "-c", "envoy-demo.yaml", "--concurrency", "1"],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL
)

# Dar 2 segundos para o Envoy arrancar
time.sleep(2)

try:
    print("4. A disparar o teste de carga com wrk (10 segundos)...")
    result = subprocess.run(
        ["sudo", "ip", "netns", "exec", "ns-client", "wrk", "-t2", "-c100", "-d10s", "http://10.0.1.2:8080/"],
        capture_output=True,
        text=True
    )
    print("\n--- RESULTADOS DO BENCHMARK ---")
    print(result.stdout)
finally:
    print("5. A limpar processos...")
    subprocess.run("sudo killall envoy 2>/dev/null", shell=True)
    subprocess.run("sudo ip netns exec ns-backend nginx -s stop 2>/dev/null", shell=True)
        