# QoSI - Trabalho Pratico 3

## Universidade do Minho - 2026/2027

### Grupo 8

- Goncalo Soares - PG65411
- Nadia Freitas - PG65431
- Tiago Melo - PG65445

## Objetivo

Implementacao de mecanismos de Qualidade de
Servico utilizando Funcoes de Rede Virtualizadas
num ambiente ISP emulado.

## Tecnologias

- Ubuntu e WSL2
- Docker Engine
- Containernet
- Open vSwitch
- nftables
- Linux Traffic Control (tc)
- iperf3
- Python
- Prometheus

## Funcionalidades

- Classificacao de trafego por DSCP
- Controlo de acesso com estado
- Policiamento Token Bucket
- Escalonamento HTB e fq_codel
- Monitorizacao atraves do Prometheus

## Execucao

Construir a imagem Docker:

    docker build -t qosi-node:1.0 .

Ativar o ambiente virtual do Containernet e iniciar:

    python topologia_isp.py

Num segundo terminal:

    bash configurar_vnfs.sh
    bash configurar_monitorizacao.sh

Na CLI do Containernet, iniciar os servidores:

    s_voip iperf3 -s -p 10000 -D
    s_video iperf3 -s -p 5004 -D
    s_data iperf3 -s -p 5201 -D

Executar o teste concorrente no segundo terminal:

    bash testes/teste_concorrente.sh com_qos

## Resultados

Os resultados experimentais encontram-se
na pasta resultados/.

## Estado do projeto

Relatorio de progresso - Fase 2.
Implementacao funcional das VNFs e testes
preliminares de desempenho.

A reproducibilidade dos scripts num novo
arranque ainda necessita de validacao.

## Trabalho futuro

- Integracao com Grafana
- Variante de classificacao com Scapy
- Repeticao dos testes e analise estatistica
- Validacao adicional do policiamento
- Otimizacao das politicas de QoS
