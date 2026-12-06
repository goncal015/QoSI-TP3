from mininet.net import Containernet
from mininet.node import OVSSwitch
from mininet.log import setLogLevel

setLogLevel('info')

net = Containernet(controller=None)

try:
    h1 = net.addDocker(
        'qosi_t1',
        ip='10.200.0.1/24',
        dimage='qosi-node:1.0'
    )

    h2 = net.addDocker(
        'qosi_t2',
        ip='10.200.0.2/24',
        dimage='qosi-node:1.0'
    )

    s1 = net.addSwitch(
        's1',
        cls=OVSSwitch,
        failMode='standalone'
    )

    net.addLink(h1, s1)
    net.addLink(h2, s1)

    net.start()

    print('\n=== TESTE DE CONECTIVIDADE ===')
    net.pingAll()

finally:
    net.stop()
