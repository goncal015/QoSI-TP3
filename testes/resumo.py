import json

for cenario in ["sem_qos", "com_qos"]:
    print("\n=== " + cenario.upper() + " ===")

    for fluxo in ["voip", "video", "dados"]:
        caminho = f"resultados/{cenario}_{fluxo}.json"

        with open(caminho) as f:
            dados = json.load(f)

        if "error" in dados:
            print(fluxo, dados["error"])
            continue

        fim = dados["end"]
        m = fim.get("sum_received") or fim.get("sum", {})

        print(f"\nFluxo: {fluxo}")
        print(f"Debito: {m['bits_per_second']/1e6:.4f} Mbit/s")

        if "jitter_ms" in m:
            print(f"Jitter: {m['jitter_ms']:.4f} ms")

        if "lost_percent" in m:
            print(f"Perdas: {m['lost_percent']:.4f}%")
