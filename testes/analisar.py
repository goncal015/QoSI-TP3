import csv
import glob
import json
import math
import os
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = "resultados/campanha"
TAB_DIR = "resultados/tabelas"
FIG_DIR = "resultados/graficos"
os.makedirs(TAB_DIR, exist_ok=True)
os.makedirs(FIG_DIR, exist_ok=True)


def parse_iperf_udp(path):
    with open(path) as f:
        d = json.load(f)
    s = d["end"]["sum"]
    sent_mbps = s["bits_per_second"] / 1e6
    loss = s.get("lost_percent", 0.0)
    # Debito efetivamente recebido no destino (corrige sender: true)
    recv_mbps = sent_mbps * (1.0 - loss / 100.0)
    jitter = s.get("jitter_ms", 0.0)
    return {"sent_mbps": sent_mbps, "recv_mbps": recv_mbps, "jitter_ms": jitter, "loss_pct": loss}


def parse_iperf_tcp(path):
    with open(path) as f:
        d = json.load(f)
    end = d["end"]
    s = end.get("sum_received", end.get("sum_sent", {}))
    retrans = end.get("sum_sent", {}).get("retransmits", 0)
    return {"recv_mbps": s.get("bits_per_second", 0.0) / 1e6, "retransmits": retrans}


def parse_ping(path):
    with open(path) as f:
        txt = f.read()
    m = re.search(r"rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)", txt)
    if not m:
        return {"rtt_avg": 0.0, "rtt_mdev": 0.0}
    return {"rtt_avg": float(m.group(2)), "rtt_mdev": float(m.group(4))}


def parse_tc(path):
    if not os.path.exists(path):
        return {"qdisc_drops": 0, "policer_drops": 0}
    with open(path) as f:
        txt = f.read()

    qdisc_drops = 0
    in_qdisc = False
    ignorar_root_htb = False

    for line in txt.splitlines():
        if line.startswith("=== QDISCS ==="):
            in_qdisc = True
            ignorar_root_htb = False
        elif line.startswith("=== FILTERS ==="):
            in_qdisc = False
        elif in_qdisc:
            if line.startswith("qdisc "):
                # Ignora o agregador raiz HTB para nao contar os drops a dobrar
                ignorar_root_htb = "qdisc htb 1: root" in line
            elif not ignorar_root_htb:
                m = re.search(r"dropped (\d+)", line)
                if m:
                    qdisc_drops += int(m.group(1))

    policer_drops = 0
    in_filt = False
    for line in txt.splitlines():
        if line.startswith("=== FILTERS ==="):
            in_filt = True
        elif in_filt:
            m = re.search(r"dropped (\d+)", line)
            if m:
                policer_drops += int(m.group(1))

    return {"qdisc_drops": qdisc_drops, "policer_drops": policer_drops}


def stats(vals):
    n = len(vals)
    if n == 0:
        return 0.0, 0.0
    mean = sum(vals) / n
    if n < 2:
        return mean, 0.0
    sd = math.sqrt(sum((x - mean) ** 2 for x in vals) / (n - 1))
    ci95 = 1.96 * sd / math.sqrt(n)
    return mean, ci95


def agregar_grupo(prefixo):
    ping_files = sorted(glob.glob(f"{BASE}/{prefixo}_r*_ping.txt"))
    voip_files = sorted(glob.glob(f"{BASE}/{prefixo}_r*_voip.json"))
    vid_files = sorted(glob.glob(f"{BASE}/{prefixo}_r*_video.json"))
    tcp_files = sorted(glob.glob(f"{BASE}/{prefixo}_r*_dados.json"))
    tc_files = sorted(glob.glob(f"{BASE}/{prefixo}_r*_tc.txt"))

    pings = [parse_ping(p) for p in ping_files]
    voips = [parse_iperf_udp(p) for p in voip_files]
    vids = [parse_iperf_udp(p) for p in vid_files]
    tcps = [parse_iperf_tcp(p) for p in tcp_files]
    tcs = [parse_tc(p) for p in tc_files]

    res = {}
    for k, arr in [
        ("rtt_ms", [x["rtt_avg"] for x in pings]),
        ("rtt_mdev_ms", [x["rtt_mdev"] for x in pings]),
        ("voip_mbps", [x["recv_mbps"] for x in voips]),
        ("voip_sent_mbps", [x["sent_mbps"] for x in voips]),
        ("voip_jitter_ms", [x["jitter_ms"] for x in voips]),
        ("voip_loss_pct", [x["loss_pct"] for x in voips]),
        ("video_mbps", [x["recv_mbps"] for x in vids]),
        ("video_jitter_ms", [x["jitter_ms"] for x in vids]),
        ("video_loss_pct", [x["loss_pct"] for x in vids]),
        ("tcp_mbps", [x["recv_mbps"] for x in tcps]),
        ("qdisc_drops", [x["qdisc_drops"] for x in tcs]),
        ("policer_drops", [x["policer_drops"] for x in tcs]),
    ]:
        m, ci = stats(arr)
        res[k] = round(m, 3)
        res[f"{k}_ci"] = round(ci, 3)
    return res


def escrever_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


# 1. Tabela Carga Variavel
cenarios = ["L1_leve", "L2_moderada", "L3_congestionada", "L4_saturada"]
rows_carga = []
for c in cenarios:
    for m in ["sem_qos", "com_qos"]:
        r = agregar_grupo(f"{c}_{m}")
        rows_carga.append({"cenario": c, "modo": m, **r})
escrever_csv(f"{TAB_DIR}/tabela_carga.csv", rows_carga)

# 2. Tabela Policer
r_pol = agregar_grupo("policer_voip")
escrever_csv(f"{TAB_DIR}/tabela_policer.csv", [{"teste": "voip_3M_vs_1M", **r_pol}])

# 3. Tabela WAN
rows_wan = []
for m in ["sem_qos", "com_qos"]:
    r = agregar_grupo(f"wan_{m}")
    rows_wan.append({"cenario": "WAN_bidirecional_netem", "modo": m, **r})
escrever_csv(f"{TAB_DIR}/tabela_wan.csv", rows_wan)

# 4. Tabela Otimizacao HTB
perfis = ["P1_base", "P2_multimedia", "P3_equilibrado"]
rows_htb = []
for p in perfis:
    r = agregar_grupo(f"htb_{p}")
    rows_htb.append({"perfil": p, **r})
escrever_csv(f"{TAB_DIR}/tabela_htb_otimizacao.csv", rows_htb)

# --- GRAFICOS ---
labels_c = ["L1 (Leve)", "L2 (Moderada)", "L3 (Congest.)", "L4 (Saturada)"]
x = np.arange(len(cenarios))

# Fig 1: Latencia RTT vs Carga
sem_rtt = [next(r["rtt_ms"] for r in rows_carga if r["cenario"] == c and r["modo"] == "sem_qos") for c in cenarios]
sem_ci = [next(r["rtt_ms_ci"] for r in rows_carga if r["cenario"] == c and r["modo"] == "sem_qos") for c in cenarios]
com_rtt = [next(r["rtt_ms"] for r in rows_carga if r["cenario"] == c and r["modo"] == "com_qos") for c in cenarios]
com_ci = [next(r["rtt_ms_ci"] for r in rows_carga if r["cenario"] == c and r["modo"] == "com_qos") for c in cenarios]

plt.figure(figsize=(7.5, 4.5))
plt.errorbar(x - 0.05, sem_rtt, yerr=sem_ci, fmt="-o", capsize=4, label="Sem QoS (TBF 9.5 Mbit/s)", color="#d62728")
plt.errorbar(x + 0.05, com_rtt, yerr=com_ci, fmt="-s", capsize=4, label="Com QoS (HTB + DiffServ)", color="#1f77b4")
plt.xticks(x, labels_c)
plt.ylabel("Latencia RTT Media (ms)")
plt.title("Latencia RTT das Sondas ICMP sob Carga Crescente (IC 95%)")
plt.grid(True, linestyle="--", alpha=0.5)
plt.legend()
plt.tight_layout()
plt.savefig(f"{FIG_DIR}/fig1_latencia_vs_carga.png", dpi=300)
plt.close()

# Fig 2: Debito Recebido por Classe (Barras Empilhadas)
w = 0.35
fig, ax = plt.subplots(figsize=(8.5, 4.8))
for idx, (modo, offset, hatch) in enumerate([("sem_qos", -w / 2, "//"), ("com_qos", w / 2, "")]):
    voip_v = np.array([next(r["voip_mbps"] for r in rows_carga if r["cenario"] == c and r["modo"] == modo) for c in cenarios])
    vid_v = np.array([next(r["video_mbps"] for r in rows_carga if r["cenario"] == c and r["modo"] == modo) for c in cenarios])
    tcp_v = np.array([next(r["tcp_mbps"] for r in rows_carga if r["cenario"] == c and r["modo"] == modo) for c in cenarios])
    lbl_suf = "Sem QoS" if modo == "sem_qos" else "Com QoS"
    ax.bar(x + offset, voip_v, w, label=f"VoIP ({lbl_suf})", color="#2ca02c", hatch=hatch, edgecolor="black")
    ax.bar(x + offset, vid_v, w, bottom=voip_v, label=f"Video ({lbl_suf})", color="#ff7f0e", hatch=hatch, edgecolor="black")
    ax.bar(x + offset, tcp_v, w, bottom=voip_v + vid_v, label=f"Dados TCP ({lbl_suf})", color="#1f77b4", hatch=hatch, edgecolor="black")

ax.axhline(9.5, color="red", linestyle=":", linewidth=1.2, label="Capacidade Gargalo (9.5 Mbit/s)")
ax.set_xticks(x)
ax.set_xticklabels(labels_c)
ax.set_ylabel("Debito Efetivo Recebido (Mbit/s)")
ax.set_title("Partilha de Largura de Banda por Classe (Sem QoS vs. Com QoS)")
ax.legend(ncol=2, fontsize=8)
ax.grid(True, axis="y", linestyle="--", alpha=0.5)
plt.tight_layout()
plt.savefig(f"{FIG_DIR}/fig2_throughput_classes.png", dpi=300)
plt.close()

# Fig 3: Perdas de Video vs Carga
sem_loss = [next(r["video_loss_pct"] for r in rows_carga if r["cenario"] == c and r["modo"] == "sem_qos") for c in cenarios]
com_loss = [next(r["video_loss_pct"] for r in rows_carga if r["cenario"] == c and r["modo"] == "com_qos") for c in cenarios]
plt.figure(figsize=(7.5, 4.5))
plt.bar(x - w / 2, sem_loss, w, label="Sem QoS", color="#d62728")
plt.bar(x + w / 2, com_loss, w, label="Com QoS", color="#1f77b4")
plt.xticks(x, labels_c)
plt.ylabel("Perda de Pacotes Video (%)")
plt.title("Perda de Pacotes no Fluxo de Video (AF41) por Nivel de Carga")
plt.grid(True, axis="y", linestyle="--", alpha=0.5)
plt.legend()
plt.tight_layout()
plt.savefig(f"{FIG_DIR}/fig3_perdas_video.png", dpi=300)
plt.close()

# Fig 4: Otimizacao HTB (Trade-off Video vs TCP vs RTT)
xp = np.arange(len(perfis))
labels_p = ["P1 Base\n(5M/2M)", "P2 Multimedia\n(6M/1.5M)", "P3 Equilibrado\n(4M/3.5M)"]
vid_p = [r["video_mbps"] for r in rows_htb]
tcp_p = [r["tcp_mbps"] for r in rows_htb]
rtt_p = [r["rtt_ms"] for r in rows_htb]

fig, ax1 = plt.subplots(figsize=(7.5, 4.5))
ax1.bar(xp - w / 2, vid_p, w, label="Video Recebido (Mbit/s)", color="#ff7f0e")
ax1.bar(xp + w / 2, tcp_p, w, label="Dados TCP Recebido (Mbit/s)", color="#1f77b4")
ax1.set_xticks(xp)
ax1.set_xticklabels(labels_p)
ax1.set_ylabel("Debito Recebido (Mbit/s)")
ax1.set_ylim(0, 8)
ax2 = ax1.twinx()
ax2.plot(xp, rtt_p, "-o", color="#2ca02c", linewidth=2, label="RTT Sondas ICMP (ms)")
ax2.set_ylabel("RTT Sondas ICMP (ms)", color="#2ca02c")
ax2.set_ylim(0, 50)
lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=8)
plt.title("Otimizacao HTB sob Congestionamento (Carga L3)")
plt.tight_layout()
plt.savefig(f"{FIG_DIR}/fig4_otimizacao_htb.png", dpi=300)
plt.close()

print("Analise concluida! Tabelas em resultados/tabelas/ e graficos em resultados/graficos/.")