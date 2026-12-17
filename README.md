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

A bancada experimental separa o plano de dados do plano de gestão/monitorização (*out-of-band* na sub-rede `192.168.99.0/24`). O tráfego dos clientes (`172.20.10.0/24`) atravessa sequencialmente três VNFs antes de alcançar a ligação de acesso (`15 Mbit/s`, `tbf`), o núcleo (`r_isp` $\rightarrow$ `r_core`, enlace de `100 Mbit/s` e `10 ms` de atraso base por sentido) e os servidores destino (`172.20.20.0/24`):

```text
[c_voip, c_video, c_data, c_hacker] ──► s1 ──► vnf_cls ──► vnf_acl ──► vnf_qos ──► r_isp ──► r_core ──► s2 ──► [s_voip, s_video, s_data]
                                                  │           │           │
                                                  └───────────┴───────────┴──► s3 (192.168.99.0/24) ◄── vnf_mon (Prometheus :9090)
```

| VNF / Nó | IP de Gestão | Tecnologia | Função Principal |
| :--- | :--- | :--- | :--- |
| **`vnf_cls`** | `192.168.99.11` | `nftables` (`mangle`) | Classificação e marcação DSCP: VoIP UDP `16384-16483` e sondas ICMP `c_voip` (`EF`), Vídeo UDP `8554` (`AF41`), restante (`CS0`). |
| **`vnf_acl`** | `192.168.99.12` | `nftables` (`filter`) | Política *default-drop* com estado: bloqueia `c_hacker` (`172.20.10.14`) e portas não autorizadas, permitindo apenas os fluxos legítimos. |
| **`vnf_qos`** | `192.168.99.13` | `tc` (`HTB` + `fq_codel` + `u32`) | Gargalo controlado a `14 Mbit/s`: VoIP `1:100` (`512 kbit/s`, `prio 0`, `pfifo` + *policer* `512 kbit/s`), Vídeo `1:200` (`6/12 Mbit/s`, `prio 1`, `fq_codel`), Best Effort `1:300` (`3/14 Mbit/s`, `prio 2`, `fq_codel`). |
| **`vnf_mon`** | `192.168.99.100` | Python + `Prometheus` | Recolha a cada `1 s` das métricas expostas na porta `9101` (bytes, pacotes, descartes das filas folha e descartes do *policer*). |

---

## Tecnologias e Dependências

### Requisitos do Sistema (Host)
- **Sistema Operativo:** Ubuntu 22.04/24.04 LTS (nativo ou WSL2 com Docker Engine local) com suporte kernel a `sch_htb`, `sch_fq_codel`, `sch_tbf`, `sch_netem` e `nf_tables`.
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
- `topologia_isp.py`: Define os nós, ligações, acesso a `15 Mbit/s` e rotas estáticas no Containernet.
- `configurar_vnfs.sh`: Aplica de forma idempotente as regras de classificação (`vnf_cls`), ACL (`vnf_acl`) e QoS (`vnf_qos`).
- `configurar_monitorizacao.sh`: Copia e arranca o exportador de métricas na `vnf_qos` (`:9101`) e o Prometheus na `vnf_mon` (`192.168.99.100:9090`).
- `vnfs/`:
  - `vnf_cls.nft`: Regras `nftables` de marcação DSCP (`EF` para VoIP UDP `16384-16483` e sondas ICMP de `c_voip`, `AF41` para vídeo UDP `8554`, `CS0` para restante tráfego).
  - `vnf_acl.nft`: Regras `nftables` de filtragem com estado (*default-drop*).
  - `vnf_qos.sh`: Configuração idempotente do `tc` nos modos `sem_qos` (TBF plano a `14 Mbit/s`) e `com_qos` (HTB hierárquico `1:100/200/300` + `pfifo`/`fq_codel` + *policer* U32 a `512 kbit/s`).
- `monitoring/`:
  - `exporter.py`: Exportador HTTP para Prometheus com débito por classe (incluindo `baseline` no modo `sem_qos`) e contadores de descartes sem dupla contagem (`max` entre classe e fila folha, ignorando o agregador raiz HTB) mais descartes do *policer*.
  - `prometheus.yml`: Configuração de *scraping* com intervalo de `1 s`.
  - `grafico_prometheus.py`: Consulta a API HTTP do Prometheus (`/api/v1/query_range`) e gera o gráfico temporal de débito e descartes (`resultados/graficos/fig5_prometheus_temporal.png`).
- `testes/`:
  - `teste_concorrente.sh`: Executa um ensaio concorrente individual (VoIP + Vídeo + TCP + sondas ICMP).
  - `campanha.sh`: Automatiza a campanha experimental:
    - **Parte A:** Carga crescente (`L1_leve` a `L4_saturada`: vídeo `3/6/9/12 Mbit/s` + `2x/4x/6x/8x` TCP) $\times$ (`sem_qos` vs. `com_qos`) $\times$ $n$ repetições;
    - **Parte B:** Saturação do *policer* VoIP (`2 Mbit/s` contra limite de `512 kbit/s`);
    - **Parte C:** Degradação WAN bidirecional (`netem` com atraso de `20 ms`, *jitter* de `5 ms` e `1%` de perda por sentido em `r_core-eth0` e `r_core-eth1`);
    - **Parte D:** Validação funcional de bloqueio na `vnf_acl` (host não autorizado `c_hacker` e tráfego TCP/UDP para a porta bloqueada `9999`);
    - **Parte E:** Comparação de 3 perfis de parametrização HTB sob carga L3 (`P1_base`, `P2_multimedia`, `P3_equilibrado`).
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

sudo docker exec -d mn.s_voip iperf3 -s -p 16384
sudo docker exec -d mn.s_video iperf3 -s -p 8554
sudo docker exec -d mn.s_data iperf3 -s -p 5201
```

### 3. Executar testes e gerar gráficos

- **Ensaio rápido (Sem QoS vs. Com QoS) + Série Temporal Prometheus:**
  ```bash
  sudo ./testes/teste_concorrente.sh demo_sem sem_qos 15 9M 6
  sudo ./testes/teste_concorrente.sh demo_com com_qos 15 9M 6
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

*(Nota: as sondas ICMP entre `c_voip` e `s_voip` são marcadas com DSCP `EF` na `vnf_cls` para refletirem o atraso da fila prioritária `1:100` no modo `com_qos`.)*

| Cenário | Modo | RTT Sondas ICMP (ms) | Jitter VoIP (ms) | Vídeo Recv (Mbit/s) | Perda Vídeo (%) | TCP Recv (Mbit/s) | Descartes Fila |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **L1 (Leve)** | Sem QoS | $286,49 \pm 11,33$ | $7,20 \pm 3,21$ | $3,00 \pm 0,00$ | $0,09 \pm 0,03$ | $9,79 \pm 0,67$ | $37,0 \pm 13,5$ |
| **L1 (Leve)** | Com QoS | $20,27 \pm 0,01$ | $0,09 \pm 0,03$ | $3,00 \pm 0,00$ | $0,00 \pm 0,00$ | $10,13 \pm 0,05$ | $86,2 \pm 10,6$ |
| **L2 (Moderada)** | Sem QoS | $331,92 \pm 5,33$ | $5,69 \pm 1,88$ | $5,99 \pm 0,00$ | $0,10 \pm 0,05$ | $6,87 \pm 0,27$ | $63,8 \pm 7,8$ |
| **L2 (Moderada)** | Com QoS | $20,26 \pm 0,03$ | $0,12 \pm 0,04$ | $6,00 \pm 0,00$ | $0,00 \pm 0,00$ | $7,27 \pm 0,03$ | $187,8 \pm 3,5$ |
| **L3 (Congestionada)** | Sem QoS | $358,95 \pm 4,46$ | $4,35 \pm 0,43$ | $8,98 \pm 0,00$ | $0,20 \pm 0,04$ | $4,05 \pm 0,16$ | $127,8 \pm 17,2$ |
| **L3 (Congestionada)** | Com QoS | $20,25 \pm 0,03$ | $0,09 \pm 0,02$ | $9,00 \pm 0,00$ | $0,00 \pm 0,00$ | $4,23 \pm 0,01$ | $427,6 \pm 4,1$ |
| **L4 (Saturada)** | Sem QoS | $391,46 \pm 1,04$ | $1,70 \pm 0,24$ | $11,94 \pm 0,02$ | $0,49 \pm 0,14$ | $0,92 \pm 0,41$ | $211,0 \pm 30,8$ |
| **L4 (Saturada)** | Com QoS | $20,24 \pm 0,02$ | $0,08 \pm 0,02$ | $10,64 \pm 0,01$ | $11,36 \pm 0,08$ | $2,47 \pm 0,23$ | $2427,2 \pm 19,7$ |

### Otimização HTB sob Carga L3 ($n = 3$, $\text{IC}_{95\%}$)

| Perfil (Vídeo ; BE) | RTT ICMP (ms) | Vídeo Recv (Mbit/s) | Perda Vídeo (%) | TCP Recv (Mbit/s) | Descartes Fila |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`P1_base` (6/12 ; 3/14)** | $20,21 \pm 0,03$ | $9,00 \pm 0,00$ | $0,00 \pm 0,00$ | $3,49 \pm 1,47$ | $421,3 \pm 6,2$ |
| **`P2_multimedia` (9/12 ; 2/12)** | $20,19 \pm 0,02$ | $9,00 \pm 0,00$ | $0,00 \pm 0,00$ | $4,21 \pm 0,03$ | $422,0 \pm 4,9$ |
| **`P3_equilibrado` (5/10 ; 5/14)** | $20,19 \pm 0,02$ | $8,66 \pm 0,00$ | $3,80 \pm 0,04$ | $4,65 \pm 0,01$ | $827,7 \pm 9,9$ |

- **Policer VoIP (`2 Mbit/s` > `512 kbit/s`, $n = 3$):** Descartou `79,05%` dos pacotes excedentes (`12 416,3 ± 0,7` pacotes), limitando o débito útil recebido a `0,419 Mbit/s` (ligeiramente abaixo de `512 kbit/s`, devido ao *overhead* dos cabeçalhos IP/UDP contabilizado pelo `tc police`) e preservando `12,43 ± 0,03 Mbit/s` para o tráfego TCP concorrente.
- **Degradação WAN Bidirecional (`netem` `20 ms`, *jitter* `5 ms`, perda `1%` por sentido, $n = 3$):** Sob perda simétrica de `1%` por sentido (afetando tanto os fluxos diretos VoIP/vídeo como os ACKs TCP), o RTT médio das sondas ICMP manteve-se em `53,14 ± 0,25 ms` (`com_qos`) face a `105,84 ± 32,27 ms` (`sem_qos`), com *jitter* VoIP de `1,87 ± 0,29 ms` vs. `7,14 ± 1,50 ms`.
- **Controlo de Acessos (`vnf_acl`):** Bloqueio confirmado tanto para o host não autorizado `c_hacker` (`172.20.10.14`: `3` pacotes / `252` bytes rejeitados) como para tráfego destinado a portas não autorizadas (`9999` TCP/UDP: `2` pacotes / `93` bytes rejeitados na regra final *default-drop*).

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