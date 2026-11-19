import subprocess
import time
import csv
import re

def run_cmd(cmd):
    subprocess.run(cmd, shell=True, check=True)

def parse_wrk_output(output):
    """Extrai os Request/sec e Latency do output texto do wrk."""
    rps = "0"
    lat = "0"
    
    # Procurar Requests/sec
    rps_match = re.search(r"Requests/sec:\s+([\d.]+)", output)
    if rps_match:
        rps = rps_match.group(1)
        
    # Procurar Latência Média (linha que começa com Latency)
    lat_match = re.search(r"Latency\s+([\d.]+[mu]?s)", output)
    if lat_match:
        lat = lat_match.group(1)
        
    return rps, lat

# 1. Configurar Rede e Nginx
print("1. A configurar a topologia e Nginx...")
run_cmd("./setup_net.sh")
subprocess.run("sudo ip netns exec ns-backend nginx -s stop 2>/dev/null", shell=True)
run_cmd("sudo ip netns exec ns-backend nginx -c $(pwd)/nginx-backend.conf")

# 2. Preparar ficheiro CSV para resultados
csv_filename = "resultados_envoy.csv"
cores_to_test = [1, 2, 4, 6, 8]

with open(csv_filename, mode='w', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(["Cores", "Requests/sec", "Latencia Media"])
    
    # 3. Testar Envoy para cada configuração de Cores
    for cores in cores_to_test:
        print(f"\n--- A testar Envoy com {cores} core(s) ---")
        
        # Arrancar Envoy
        envoy_proc = subprocess.Popen(
            ["sudo", "ip", "netns", "exec", "ns-lb", "./envoy", "-c", "envoy-demo.yaml", "--concurrency", str(cores)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        time.sleep(2) # Dar tempo para iniciar
        
        try:
            print("A bombardear com tráfego (10 segundos)...")
            result = subprocess.run(
                ["sudo", "ip", "netns", "exec", "ns-client", "wrk", "-t4", "-c100", "-d10s", "http://10.0.1.2:8080/"],
                capture_output=True,
                text=True
            )
            
            rps, lat = parse_wrk_output(result.stdout)
            print(f"Resultado: {rps} RPS | Latência: {lat}")
            
            # Guardar no Excel/CSV
            writer.writerow([cores, rps, lat])
            
        finally:
            print("A desligar Envoy...")
            subprocess.run("sudo killall envoy 2>/dev/null", shell=True)
            time.sleep(1) # Tempo para matar o processo antes do próximo loop

# 4. Limpeza Final
print("\nTestes concluídos! A limpar recursos finais...")
subprocess.run("sudo ip netns exec ns-backend nginx -s stop 2>/dev/null", shell=True)
print(f"Resultados guardados de forma limpa em {csv_filename}.")