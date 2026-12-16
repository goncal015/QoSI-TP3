# QoSI - Trabalho Prático 3

## Universidade do Minho - 2026/2027

### Grupo 8

- Gonçalo Soares - PG65411
- Nádia Freitas - PG65431
- Tiago Melo - PG65445

---

## Objetivo

Conceção, implementação e avaliação experimental de mecanismos de Qualidade de Serviço (QoS) utilizando Funções de Rede Virtualizadas (VNFs) encadeadas num ambiente de operador ISP emulado com Containernet.

---

## Arquitetura e Topologia

A bancada experimental separa o plano de dados do plano de gestão/monitorização (*out-of-band* na sub-rede `192.168.99.0/24`). O tráfego dos clientes (`172.20.10.0/24`) atravessa sequencialmente três VNFs antes de alcançar o núcleo (`r_isp` $\rightarrow$ `r_core`, enlace de `100 Mbit/s` e `10 ms` de atraso base) e os servidores destino (`172.20.20.0/24`):

```text
[c_voip, c_video, c_data, c_hacker] ──► s1 ──► vnf_cls ──► vnf_acl ──► vnf_qos ──► r_isp ──► r_core ──► s2 ──► [s_voip, s_video, s_data]
                                                  │           │           │
                                                  └───────────┴───────────┴──► s3 (192.168.99.0/24) ◄── vnf_mon (Prometheus :9090)
```

| VNF / Nó | IP de Gestão | Tecnologia | Função Principal |
| :--- | :--- | :--- | :--- |
| **`vnf_cls`** | `192.168.99.11` | `nftables` (`mangle`) | Classificação e marcação DSCP: VoIP UDP `10000-10099` e sondas ICMP `c_voip` (`EF`), Vídeo UDP `5004` (`AF41`), restante (`CS0`). |
| **`vnf_acl`** | `192.168.99.12` | `nftables` (`filter`) | Política *default-drop* com estado: bloqueia `c_hacker` (`172.20.10.14`) e portas não autorizadas, permitindo apenas fluxos legítimos. |
| **`vnf_qos`** | `192.168.99.13` | `tc` (`HTB` + `fq_codel` + `u32`) | Gargalo controlado a `9,5 Mbit/s`: VoIP (`1 Mbit/s`, `prio 0`, *policer* `1 Mbit/s`), Vídeo (`5/9 Mbit/s`, `prio 1`), Best Effort (`2/9,5 Mbit/s`, `prio 2`). |
| **`vnf_mon`** | `192.168.99.100` | Python + `Prometheus` | Recolha a cada `1 s` das métricas expostas na porta `9101` (bytes, pacotes, descartes das filas folha e descartes do *policer*). |

---

## Tecnologias e Dependências

### Requisitos do Sistema (Host)
- **Sistema Operativo:** Ubuntu 22.04 LTS (nativo ou WSL2) com suporte kernel a `sch_htb`, `sch_fq_codel`, `sch_tbf`, `sch_netem` e `nf_tables`.
- **Virtualização e Emulação:** Docker Engine, Open vSwitch e [Containernet](https://containernet.github.io/) instalado num ambiente virtual Python (ex.: `~/.venv`).
- **Bibliotecas Python para Análise e Gráficos (Host):**
  ```bash
  pip install matplotlib numpy
  ```

### Ferramentas nos Contentores (`qosi-node:1.0`)
Pré-instaladas diretamente via `Dockerfile` (sem instalações em tempo de execução):
- `iproute2` (`tc`), `nftables`, `iperf3`, `tcpdump`, `iputils-ping`, `net-tools`, `curl`, `procps`, Python 3 (`python3-scapy`) e `prometheus`.

---

## Estrutura do Repositório

- `Dockerfile`: Constrói a imagem `qosi-node:1.0` com todas as ferramentas de rede e o servidor `prometheus` pré-instalados.
- `topologia_isp.py`: Define os nós, ligações, gargalos e rotas estáticas no Containernet.
- `configurar_vnfs.sh`: Aplica de forma idempotente as regras de classificação (`vnf_cls`), ACL (`vnf_acl`) e QoS (`vnf_qos`).
- `configurar_monitorizacao.sh`: Copia e arranca o exportador de métricas na `vnf_qos` (`:9101`) e o Prometheus na `vnf_mon` (`192.168.99.100:9090`).
- `vnfs/`:
  - `vnf_cls.nft`: Regras `nftables` de marcação DSCP (`EF` para VoIP e sondas ICMP de `c_voip`, `AF41` para vídeo, `CS0` para restante tráfego).
  - `vnf_acl.nft`: Regras `nftables` de filtragem com estado (*default-drop*).
  - `vnf_qos.sh`: Configuração idempotente do `tc` nos modos `sem_qos` (TBF plano a `9,5 Mbit/s`) e `com_qos` (HTB hierárquico + `fq_codel` + *policer* U32).
- `monitoring/`:
  - `exporter.py`: Exportador HTTP para Prometheus com débito por classe (incluindo `baseline` no modo `sem_qos`) e contadores de descartes apenas nas filas folha (excluindo o agregador raiz HTB) e no *policer*.
  - `prometheus.yml`: Configuração de *scraping* com intervalo de `1 s`.
  - `grafico_prometheus.py`: Consulta a API HTTP do Prometheus (`/api/v1/query_range`) e gera o gráfico temporal de débito e descartes (`resultados/graficos/fig5_prometheus_temporal.png`).
- `testes/`:
  - `teste_concorrente.sh`: Executa um ensaio concorrente individual (VoIP + Vídeo + TCP + sondas ICMP).
  - `campanha.sh`: Automatiza a campanha experimental:
    - **Parte A:** Carga crescente (`L1_leve` a `L4_saturada`) $\times$ (`sem_qos` vs. `com_qos`) $\times$ $n$ repetições;
    - **Parte B:** Saturação do *policer* VoIP (`3 Mbit/s` contra limite de `1 Mbit/s`);
    - **Parte C:** Degradação WAN bidirecional (`netem` com atraso de `20 ms`, *jitter* de `5 ms` e `1%` de perda por sentido em `r_core-eth0` e `r_core-eth1`);
    - **Parte D:** Validação funcional de bloqueio na `vnf_acl` (host não autorizado `c_hacker` e tráfego TCP/UDP para a porta bloqueada `9999`);
    - **Parte E:** Comparação de 3 perfis de parametrização HTB (`P1_base`, `P2_multimedia`, `P3_equilibrado`).
  - `analisar.py`: Processa os ficheiros JSON/TXT da campanha, calcula o débito efetivo recebido no destino, médias e intervalos de confiança a 95% ($\text{IC}_{95\%}$), exporta tabelas CSV (`resultados/tabelas/`) e gera os gráficos a 300 DPI (`resultados/graficos/`).
- `relatorio_final.tex`: Relatório técnico completo em LaTeX.

---

## Guia de Execução e Reprodutibilidade

### 1. Construir a imagem Docker e iniciar a topologia (Terminal 1)
```bash
sudo docker build -t qosi-node:1.0 .
source ~/.venv/bin/activate
sudo -E env "PATH=$PATH" python3 topologia_isp.py
```
*(Manter este terminal aberto no prompt `containernet>`.)*

### 2. Configurar VNFs, monitorização e servidores `iperf3` (Terminal 2)
```bash
sudo ./configurar_vnfs.sh
sudo ./configurar_monitorizacao.sh

sudo docker exec -d mn.s_voip iperf3 -s -p 10000
sudo docker exec -d mn.s_video iperf3 -s -p 5004
sudo docker exec -d mn.s_data iperf3 -s -p 5201
```

### 3. Executar testes e gerar gráficos

- **Ensaio rápido (Sem QoS vs. Com QoS) + Série Temporal Prometheus:**
  ```bash
  sudo ./testes/teste_concorrente.sh demo_sem sem_qos 15 6M 6
  sudo ./testes/teste_concorrente.sh demo_com com_qos 15 6M 6
  python3 monitoring/grafico_prometheus.py
  ```

- **Campanha experimental completa (15 s por ensaio, 5 repetições por carga) + Análise Estatística:**
  ```bash
  sudo ./testes/campanha.sh 15 5
  python3 testes/analisar.py
  ```

Os resultados brutos ficam guardados em `resultados/campanha/`, as tabelas agregadas em `resultados/tabelas/` e os gráficos em `resultados/graficos/`.

---

## Síntese dos Resultados Experimentais ($n = 5$, $\text{IC}_{95\%}$)

*(Nota: as sondas ICMP entre `c_voip` e `s_voip` são marcadas com DSCP `EF` na `vnf_cls` para refletirem o atraso da fila prioritária `1:10` no modo `com_qos`.)*

| Cenário | Modo | RTT Sondas ICMP (ms) | Jitter VoIP (ms) | Vídeo Recv (Mbit/s) | Perda Vídeo (%) | TCP Recv (Mbit/s) | Descartes Fila |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **L1 (Leve)** | Sem QoS | $305,67 \pm 0,72$ | $9,16 \pm 0,47$ | $2,00 \pm 0,00$ | $0,09 \pm 0,08$ | $6,88 \pm 0,05$ | $18,6 \pm 3,4$ |
| **L1 (Leve)** | Com QoS | $20,32 \pm 0,01$ | $0,08 \pm 0,02$ | $2,00 \pm 0,00$ | $0,00 \pm 0,00$ | $6,90 \pm 0,03$ | $69,2 \pm 0,7$ |
| **L2 (Moderada)** | Sem QoS | $333,88 \pm 16,06$ | $6,36 \pm 1,72$ | $3,99 \pm 0,00$ | $0,17 \pm 0,07$ | $4,85 \pm 0,23$ | $75,8 \pm 13,8$ |
| **L2 (Moderada)** | Com QoS | $20,35 \pm 0,11$ | $0,10 \pm 0,01$ | $4,00 \pm 0,00$ | $0,00 \pm 0,00$ | $5,00 \pm 0,01$ | $223,6 \pm 5,1$ |
| **L3 (Congestionada)** | Sem QoS | $369,81 \pm 6,77$ | $4,10 \pm 0,66$ | $5,96 \pm 0,01$ | $0,69 \pm 0,11$ | $2,57 \pm 0,13$ | $166,4 \pm 15,2$ |
| **L3 (Congestionada)** | Com QoS | $20,26 \pm 0,01$ | $0,07 \pm 0,01$ | $6,00 \pm 0,00$ | $0,00 \pm 0,00$ | $2,71 \pm 0,45$ | $513,6 \pm 14,0$ |
| **L4 (Saturada)** | Sem QoS | $394,35 \pm 3,27$ | $2,13 \pm 0,35$ | $7,90 \pm 0,02$ | $1,20 \pm 0,23$ | $0,60 \pm 0,01$ | $252,4 \pm 32,3$ |
| **L4 (Saturada)** | Com QoS | $20,26 \pm 0,02$ | $0,06 \pm 0,01$ | $7,21 \pm 0,01$ | $9,88 \pm 0,06$ | $1,46 \pm 0,29$ | $1670,2 \pm 19,1$ |

- **Policer VoIP (`3 Mbit/s` > `1 Mbit/s`):** Limita o débito efetivo recebido a `0,802 Mbit/s` (`73,27%` de descarte no *policer*, `17 168` pacotes), preservando `7,92 Mbit/s` para o tráfego TCP concorrente.
- **Degradação WAN Bidirecional (`netem` `20 ms`, *jitter* `5 ms`, perda `1%` por sentido):** Sob atraso bidirecional adicional de `40 ms` e `~2%` de perda acumulada (`0,89%–1,12%` medida nos fluxos), o RTT médio das sondas ICMP mantém-se em `52,92 ± 0,34 ms` (`com_qos`) face a `171,49 ± 56,31 ms` (`sem_qos`).
- **Controlo de Acessos (`vnf_acl`):** Bloqueio verificado tanto para o host não autorizado `c_hacker` (`172.20.10.14`, `6` pacotes bloqueados) como para tráfego destinado a portas não autorizadas (`9999` TCP/UDP, `2` pacotes bloqueados na regra final *default-drop*).

---

## Estado do Projeto

**Entrega Final — Fase 4 concluída.**
- Implementação idempotente das 4 VNFs e imagem Docker autocontida (`Prometheus` pré-instalado).
- Campanha experimental automatizada (`campanha.sh`) e análise estatística com $\text{IC}_{95\%}$ (`analisar.py`) executadas e validadas.
- Telemetria temporal Prometheus (`grafico_prometheus.py`) e relatório técnico final (`relatorio_final.tex`) concluídos.

---

## Trabalho Futuro

- Integração com dashboards visuais em **Grafana** ligados à fonte de dados Prometheus (`192.168.99.100:9090`).
- Orquestração dinâmica via controlador **SDN** (ex.: Ryu/ONOS) para ajustar automaticamente as taxas garantidas das classes HTB em função dos alertas de congestionamento.
- Classificação profunda de pacotes (DPI) baseada em **eBPF/XDP** para acelerar o encaminhamento em ligações multi-gigabit.