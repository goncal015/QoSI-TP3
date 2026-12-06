from http.server import BaseHTTPRequestHandler, HTTPServer
import subprocess
import re

CLASSES = {
    "1:10": "voip",
    "1:20": "video",
    "1:30": "best_effort"
}

def recolher_metricas():
    output = subprocess.check_output(
        ["tc", "-s", "class", "show",
         "dev", "vnf_qos-eth1"],
        text=True
    )

    metricas = [
        "# TYPE qos_bytes_total counter",
        "# TYPE qos_packets_total counter",
        "# TYPE qos_dropped_total counter",
        "# TYPE qos_overlimits_total counter"
    ]

    classe = None

    for linha in output.splitlines():
        if linha.startswith("class "):
            partes = linha.split()
            classe = CLASSES.get(partes[2])

        if classe:
            m = re.search(
                r"Sent (\d+) bytes (\d+) pkt "
                r"\(dropped (\d+), overlimits (\d+)",
                linha
            )

            if m:
                for nome, valor in zip(
                    ["bytes", "packets",
                     "dropped", "overlimits"],
                    m.groups()
                ):
                    metricas.append(
                        f'qos_{nome}_total'
                        f'{{classe="{classe}"}} {valor}'
                    )

    return "\n".join(metricas) + "\n"

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return

        dados = recolher_metricas().encode()
        self.send_response(200)
        self.send_header(
            "Content-Type",
            "text/plain; version=0.0.4"
        )
        self.end_headers()
        self.wfile.write(dados)

HTTPServer(
    ("192.168.99.13", 9101), Handler
).serve_forever()
