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
| **`vnf_cls`** | `192.168.99.11` | `nftables` (`mangle`) | Classificação e marcação DSCP: VoIP UDP `10000-10099` (`EF`), Vídeo UDP `5004` (`AF41`), restante (`CS0`). |
| **`vnf_acl`** | `192.168.99.12` | `nftables` (`filter`) | Política *default-drop* com estado: bloqueia o nó não autorizado `c_hacker` (`172.20.10.14`) e autoriza apenas fluxos legítimos. |
| **`vnf_qos`** | `192.168.99.13` | `tc` (`HTB` + `fq_codel` + `u32`) | Gargalo controlado a `9,5 Mbit/s`: VoIP (`1 Mbit/s`, `prio 0`, *policer* `1 Mbit/s`), Vídeo (`5/9 Mbit/s`, `prio 1`), Best Effort (`2/9,5 Mbit/s`, `prio 2`). |
| **`vnf_mon`** | `192.168.99.10` | Python + `Prometheus` | Recolha a cada `1 s` das métricas expostas na porta `9101` (bytes, pacotes, descartes `fq_codel` e descartes do *policer*). |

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
- `configurar_monitorizacao.sh`: Copia e arranca o exportador de métricas na `vnf_qos` (`:9101`) e o Prometheus na `vnf_mon` (`:9090`).
- `vnfs/`:
  - `vnf_cls.nft`: Regras `nftables` de marcação DSCP.
  - `vnf_acl.nft`: Regras `nftables` de filtragem com estado.
  - `vnf_qos.sh`: Configuração idempotente do `tc` nos modos `sem_qos` (TBF plano a `9,5 Mbit/s`) e `com_qos` (HTB hierárquico + `fq_codel` + *policer* U32).
- `monitoring/`:
  - `exporter.py`: Exportador HTTP para Prometheus com métricas por classe e contadores de descartes em fila e *policer*.
  - `prometheus.yml`: Configuração de *scraping* com intervalo de `1 s`.
  - `grafico_prometheus.py`: Consulta a API HTTP do Prometheus (`/api/v1/query_range`) e gera o gráfico temporal de débito e descartes (`resultados/graficos/fig5_prometheus_temporal.png`).
- `testes/`:
  - `teste_concorrente.sh`: Executa um ensaio concorrente individual (VoIP + Vídeo + TCP + sondas ICMP de RTT).
  - `campanha.sh`: Automatiza toda a campanha experimental:
    - **Parte A:** Carga crescente (`L1_leve` a `L4_saturada`) $\times$ (`sem_qos` vs. `com_qos`) $\times$ $n$ repetições;
    - **Parte B:** Saturação do *policer* VoIP (`3 Mbit/s` contra limite de `1 Mbit/s`);
    - **Parte C:** Degradação WAN (`netem` com atraso de `40 ms`, *jitter* de `10 ms` e `2%` de perda no `r_core`);
    - **Parte D:** Validação funcional de bloqueio na `vnf_acl`;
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

| Cenário | Modo | RTT VoIP (ms) | Jitter VoIP (ms) | Vídeo Recv (Mbit/s) | Perda Vídeo (%) | TCP Recv (Mbit/s) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **L1 (Leve)** | Sem QoS | $299,42 \pm 6,62$ | $9,27 \pm 1,00$ | $2,00 \pm 0,00$ | $0,16 \pm 0,04$ | $6,79 \pm 0,13$ |
| **L1 (Leve)** | Com QoS | $22,19 \pm 0,07$ | $0,08 \pm 0,02$ | $2,00 \pm 0,00$ | $0,00 \pm 0,00$ | $6,91 \pm 0,02$ |
| **L2 (Moderada)** | Sem QoS | $341,17 \pm 19,91$ | $6,90 \pm 3,22$ | $3,99 \pm 0,00$ | $0,18 \pm 0,05$ | $4,72 \pm 0,21$ |
| **L2 (Moderada)** | Com QoS | $22,78 \pm 0,38$ | $0,09 \pm 0,03$ | $4,00 \pm 0,00$ | $0,00 \pm 0,00$ | $5,00 \pm 0,01$ |
| **L3 (Congestionada)** | Sem QoS | $371,94 \pm 3,23$ | $4,56 \pm 0,69$ | $5,96 \pm 0,01$ | $0,63 \pm 0,08$ | $2,71 \pm 0,17$ |
| **L3 (Congestionada)** | Com QoS | $23,68 \pm 0,18$ | $0,08 \pm 0,02$ | $6,00 \pm 0,00$ | $0,00 \pm 0,00$ | $2,96 \pm 0,00$ |
| **L4 (Saturada)** | Sem QoS | $392,04 \pm 2,99$ | $2,33 \pm 0,57$ | $7,91 \pm 0,01$ | $1,14 \pm 0,15$ | $0,60 \pm 0,00$ |
| **L4 (Saturada)** | Com QoS | $23,86 \pm 0,21$ | $0,06 \pm 0,01$ | $7,21 \pm 0,00$ | $9,87 \pm 0,01$ | $1,69 \pm 0,01$ |

- **Policer VoIP (`3 Mbit/s` > `1 Mbit/s`):** Descartou `73,26%` dos pacotes excedentes, limitando o débito efetivo recebido a `0,802 Mbit/s` e preservando `7,90 Mbit/s` para o tráfego TCP concorrente.
- **Resiliência WAN (`netem` `40 ms`, *jitter* `10 ms`, perda `2%`):** Redução do RTT médio de `348,11 ms` (`sem_qos`) para `54,02 ms` (`com_qos`), eliminando o atraso em fila.

---

## Estado do Projeto

**Entrega Final — Fase 4 concluída.**
- Implementação idempotente das 4 VNFs e imagem Docker autocontida (`Prometheus` pré-instalado).
- Campanha experimental automatizada (`campanha.sh`) e análise estatística com $\text{IC}_{95\%}$ (`analisar.py`) executadas e validadas.
- Telemetria temporal Prometheus (`grafico_prometheus.py`) e relatório técnico final (`relatorio_final.tex`) concluídos.

---

## Trabalho Futuro

- Integração com dashboards visuais em **Grafana** ligados à fonte de dados Prometheus.
- Orquestração dinâmica via controlador **SDN** (ex.: Ryu/ONOS) para ajustar automaticamente as taxas garantidas das classes HTB em função dos alertas de congestionamento.
- Classificação profunda de pacotes (DPI) baseada em **eBPF/XDP** para acelerar o encaminhamento em ligações multi-gigabit.