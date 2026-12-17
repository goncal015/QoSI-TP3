from http.server import BaseHTTPRequestHandler, HTTPServer
import subprocess
import re

DEV = "vnf_qos-eth1"
CLASSES = {"1:100": "voip", "1:200": "video", "1:300": "best_effort"}
QDISCS = {"100:": "voip", "200:": "video", "300:": "best_effort"}
STAT_RE = re.compile(r"Sent (\d+) bytes (\d+) pkt \(dropped (\d+), overlimits (\d+)")


def run_tc(args):
    return subprocess.check_output(["tc", "-s"] + args + ["dev", DEV], text=True)


def recolher_metricas():
    qdisc_stats = {}
    qdisc_alvo = None
    for linha in run_tc(["qdisc", "show"]).splitlines():
        if linha.startswith("qdisc "):
            p = linha.split()
            qdisc_alvo = "baseline" if p[1] == "tbf" else QDISCS.get(p[2])
        elif qdisc_alvo:
            m = STAT_RE.search(linha)
            if m:
                qdisc_stats[qdisc_alvo] = tuple(map(int, m.groups()))
                qdisc_alvo = None

    policer_drops = 0
    for linha in run_tc(["filter", "show", "parent", "1:"]).splitlines():
        m = STAT_RE.search(linha)
        if m:
            policer_drops += int(m.group(3))

    metricas = [
        "# TYPE qos_bytes_total counter",
        "# TYPE qos_packets_total counter",
        "# TYPE qos_dropped_total counter",
        "# TYPE qos_qdisc_dropped_total counter",
        "# TYPE qos_overlimits_total counter",
        "# TYPE qos_policer_dropped_total counter",
    ]

    classe = None
    classes_vistas = set()
    for linha in run_tc(["class", "show"]).splitlines():
        if linha.startswith("class "):
            classe = CLASSES.get(linha.split()[2])
        elif classe:
            m = STAT_RE.search(linha)
            if m:
                b, pkt, c_drop, over = map(int, m.groups())
                q_drop = qdisc_stats.get(classe, (0, 0, 0, 0))[2]
                drops_reais = max(c_drop, q_drop)
                classes_vistas.add(classe)
                metricas.extend([
                    f'qos_bytes_total{{classe="{classe}"}} {b}',
                    f'qos_packets_total{{classe="{classe}"}} {pkt}',
                    f'qos_dropped_total{{classe="{classe}"}} {drops_reais}',
                    f'qos_qdisc_dropped_total{{classe="{classe}"}} {q_drop}',
                    f'qos_overlimits_total{{classe="{classe}"}} {over}',
                ])
                classe = None

    if "baseline" in qdisc_stats and not classes_vistas:
        b, pkt, q_drop, over = qdisc_stats["baseline"]
        metricas.extend([
            f'qos_bytes_total{{classe="baseline"}} {b}',
            f'qos_packets_total{{classe="baseline"}} {pkt}',
            f'qos_dropped_total{{classe="baseline"}} {q_drop}',
            f'qos_qdisc_dropped_total{{classe="baseline"}} {q_drop}',
            f'qos_overlimits_total{{classe="baseline"}} {over}',
        ])

    metricas.append(f'qos_policer_dropped_total{{classe="voip"}} {policer_drops}')
    return "\n".join(metricas) + "\n"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return
        dados = recolher_metricas().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, format, *args):
        return


HTTPServer(("0.0.0.0", 9101), Handler).serve_forever()