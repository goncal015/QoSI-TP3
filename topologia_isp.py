from mininet.net import Containernet
from mininet.node import OVSSwitch
from mininet.cli import CLI
from mininet.log import setLogLevel

setLogLevel('info')

IMAGE = 'qosi-node:1.0'

net = Containernet(controller=None)


def criar_no(nome):
    return net.addDocker(nome, dimage=IMAGE)


def configurar_ip(no, interface, endereco):
    no.cmd(f'ip addr flush dev {interface}')
    no.cmd(f'ip addr add {endereco} dev {interface}')
    no.cmd(f'ip link set {interface} up')


def rota(no, rede, gateway):
    no.cmd(f'ip route replace {rede} via {gateway}')


try:
    # Clientes
    c_voip = criar_no('c_voip')
    c_video = criar_no('c_video')
    c_data = criar_no('c_data')
    c_hacker = criar_no('c_hacker')

    # Servidores
    s_voip = criar_no('s_voip')
    s_video = criar_no('s_video')
    s_data = criar_no('s_data')

    # Funcoes de rede virtualizadas
    vnf_cls = criar_no('vnf_cls')
    vnf_acl = criar_no('vnf_acl')
    vnf_qos = criar_no('vnf_qos')
    vnf_mon = criar_no('vnf_mon')

    # Routers
    r_isp = criar_no('r_isp')
    r_core = criar_no('r_core')

    # Switches
    s1 = net.addSwitch('s1', cls=OVSSwitch,
                       failMode='standalone')
    s2 = net.addSwitch('s2', cls=OVSSwitch,
                       failMode='standalone')
    s3 = net.addSwitch('s3', cls=OVSSwitch,
                       failMode='standalone')

    # LAN dos clientes
    clientes = [c_voip, c_video, c_data, c_hacker]

    for cliente in clientes:
        net.addLink(cliente, s1)

    # Cadeia de VNFs e routers
    net.addLink(s1, vnf_cls)
    net.addLink(vnf_cls, vnf_acl)
    net.addLink(vnf_acl, vnf_qos)
    net.addLink(vnf_qos, r_isp)
    net.addLink(r_isp, r_core)
    net.addLink(r_core, s2)

    # LAN dos servidores
    servidores = [s_voip, s_video, s_data]

    for servidor in servidores:
        net.addLink(s2, servidor)

    # Rede de gestao
    net.addLink(vnf_cls, s3)
    net.addLink(vnf_acl, s3)
    net.addLink(vnf_qos, s3)
    net.addLink(vnf_mon, s3)

    net.start()

    print('\n=== CONFIGURACAO DOS ENDERECOS ===')

    # Clientes
    for i, no in enumerate(clientes, 11):
        configurar_ip(
            no, f'{no.name}-eth0',
            f'172.20.10.{i}/24'
        )
        rota(no, 'default', '172.20.10.1')

    # Servidores
    for i, no in enumerate(servidores, 11):
        configurar_ip(
            no, f'{no.name}-eth0',
            f'172.20.20.{i}/24'
        )
        rota(no, 'default', '172.20.20.1')

    # VNF de classificacao
    configurar_ip(vnf_cls, 'vnf_cls-eth0',
                  '172.20.10.1/24')
    configurar_ip(vnf_cls, 'vnf_cls-eth1',
                  '10.10.1.1/30')
    configurar_ip(vnf_cls, 'vnf_cls-eth2',
                  '192.168.99.11/24')

    # VNF de controlo de acesso
    configurar_ip(vnf_acl, 'vnf_acl-eth0',
                  '10.10.1.2/30')
    configurar_ip(vnf_acl, 'vnf_acl-eth1',
                  '10.10.2.1/30')
    configurar_ip(vnf_acl, 'vnf_acl-eth2',
                  '192.168.99.12/24')

    # VNF de QoS
    configurar_ip(vnf_qos, 'vnf_qos-eth0',
                  '10.10.2.2/30')
    configurar_ip(vnf_qos, 'vnf_qos-eth1',
                  '10.10.3.1/30')
    configurar_ip(vnf_qos, 'vnf_qos-eth2',
                  '192.168.99.13/24')

    # Router ISP
    configurar_ip(r_isp, 'r_isp-eth0',
                  '10.10.3.2/30')
    configurar_ip(r_isp, 'r_isp-eth1',
                  '10.10.4.1/30')

    # Router Core
    configurar_ip(r_core, 'r_core-eth0',
                  '10.10.4.2/30')
    configurar_ip(r_core, 'r_core-eth1',
                  '172.20.20.1/24')

    # Monitorizacao
    configurar_ip(vnf_mon, 'vnf_mon-eth0',
                  '192.168.99.100/24')

    # Ativar encaminhamento IPv4
    encaminhadores = [
        vnf_cls, vnf_acl, vnf_qos,
        r_isp, r_core
    ]

    for no in encaminhadores:
        no.cmd('sysctl -w net.ipv4.ip_forward=1')

    # Rotas para a rede dos servidores
    rota(vnf_cls, '172.20.20.0/24', '10.10.1.2')
    rota(vnf_acl, '172.20.20.0/24', '10.10.2.2')
    rota(vnf_qos, '172.20.20.0/24', '10.10.3.2')
    rota(r_isp, '172.20.20.0/24', '10.10.4.2')

    # Rotas de retorno
    rota(vnf_acl, '172.20.10.0/24', '10.10.1.1')
    rota(vnf_qos, '172.20.10.0/24', '10.10.2.1')
    rota(r_isp, '172.20.10.0/24', '10.10.3.1')
    rota(r_core, '172.20.10.0/24', '10.10.4.1')

    # Ligacao de acesso: 15 Mbit/s (vnf_qos limita a 14 Mbit/s)
    for no, interface in [
        (vnf_qos, 'vnf_qos-eth1'),
        (r_isp, 'r_isp-eth0')
    ]:
        no.cmd(
            f'tc qdisc replace dev {interface} '
            'root tbf rate 15mbit '
            'burst 48kbit latency 50ms'
        )

    # Rede de nucleo: 100 Mbit/s e 10 ms
    for no, interface in [
        (r_isp, 'r_isp-eth1'),
        (r_core, 'r_core-eth0')
    ]:
        no.cmd(
            f'tc qdisc replace dev {interface} '
            'root netem delay 10ms rate 100mbit'
        )

    print('\n=== TESTES DE CONECTIVIDADE ===')

    for cliente in clientes:
        for i, servidor in enumerate(servidores, 11):
            print(f'\n{cliente.name} -> {servidor.name}')
            print(cliente.cmd(
                f'ping -c 2 -W 2 172.20.20.{i}'
            ))

    print('\n=== TESTES DA REDE DE GESTAO ===')

    for i in [11, 12, 13]:
        print(vnf_mon.cmd(
            f'ping -c 2 -W 2 192.168.99.{i}'
        ))

    print('\n=== TOPOLOGIA ISP INICIADA ===')

    CLI(net)

finally:
    net.stop()