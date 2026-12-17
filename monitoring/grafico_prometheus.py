import json
import subprocess
import time
import urllib.parse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

JANELA_SEG = 60
PASSO_SEG = 1
OUT_PNG = "resultados/graficos/fig5_prometheus_temporal.png"


def query_range(promql, start, end, step=1):
    params = urllib.parse.urlencode({
        "query": promql,
        "start": f"{start:.0f}",
        "end": f"{end:.0f}",
        "step": f"{step}s",
    })
    url = f"http://127.0.0.1:9090/api/v1/query_range?{params}"
    raw = subprocess.check_output(
        ["sudo", "docker", "exec", "mn.vnf_mon", "curl", "-s", url],
        text=True,
    )
    payload = json.loads(raw)
    if payload.get("status") != "success":
        raise RuntimeError(f"Erro Prometheus: {payload}")
    return payload["data"]["result"]


end_ts = time.time()
start_ts = end_ts - JANELA_SEG

bw_series = query_range("rate(qos_bytes_total[3s]) * 8 / 1e6", start_ts, end_ts, PASSO_SEG)
qdisc_drop_series = query_range("rate(qos_qdisc_dropped_total[3s])", start_ts, end_ts, PASSO_SEG)
pol_drop_series = query_range("rate(qos_policer_dropped_total[3s])", start_ts, end_ts, PASSO_SEG)

cores = {
    "voip": "#2ca02c",
    "video": "#ff7f0e",
    "best_effort": "#1f77b4",
    "baseline": "#7f7f7f",
}
nomes = {
    "voip": "VoIP (EF - 1:100)",
    "video": "Video (AF41 - 1:200)",
    "best_effort": "Best Effort (1:300)",
    "baseline": "Sem QoS (TBF 14M)",
}

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.2), sharex=True)

for s in bw_series:
    cls = s["metric"].get("classe", "desconhecida")
    vals = s.get("values", [])
    if not vals:
        continue
    t = [float(v[0]) - start_ts for v in vals]
    y = [float(v[1]) for v in vals]
    ax1.plot(t, y, linewidth=2, label=nomes.get(cls, cls), color=cores.get(cls))

ax1.axhline(14, color="red", linestyle=":", linewidth=1.1, label="Capacidade Gargalo (14 Mbit/s)")
ax1.set_ylabel("Debito Instantaneo (Mbit/s)")
ax1.set_title("Telemetria Temporal Prometheus — Transicao Sem QoS vs. Com QoS")
ax1.grid(True, linestyle="--", alpha=0.5)
ax1.legend(loc="upper right", fontsize=8, ncol=2)

for s in qdisc_drop_series:
    cls = s["metric"].get("classe", "desconhecida")
    vals = s.get("values", [])
    if not vals:
        continue
    t = [float(v[0]) - start_ts for v in vals]
    y = [float(v[1]) for v in vals]
    ax2.plot(t, y, linewidth=1.8, label=f"Descartes Fila ({cls})", color=cores.get(cls))

for s in pol_drop_series:
    vals = s.get("values", [])
    if not vals:
        continue
    t = [float(v[0]) - start_ts for v in vals]
    y = [float(v[1]) for v in vals]
    ax2.plot(t, y, linewidth=1.8, linestyle="--", color="#d62728", label="Descartes Policer (VoIP > 512k)")

ax2.set_xlabel("Tempo (s)")
ax2.set_ylabel("Taxa de Descartes (pkt/s)")
ax2.grid(True, linestyle="--", alpha=0.5)
ax2.legend(loc="upper right", fontsize=8, ncol=2)

plt.tight_layout()
plt.savefig(OUT_PNG, dpi=300)
print(f"Grafico temporal gerado em {OUT_PNG}")