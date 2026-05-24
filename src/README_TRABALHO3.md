# Trabalho 3 - Controlador e visualizacao de telemetria P4

Este Trabalho 3 complementa o Trabalho 2 existente no repositorio. O programa P4 `telemetria_trabalho3.p4`, a topologia `topologies/topo_trabalho3.json`, as regras `topologies/rules_trabalho3.json` e a sessao de clone em `mirror_trabalho3.txt` foram reaproveitados.

## Dependencias

- Python 3
- BMv2/simple_switch_grpc e Mininet ja usados no Trabalho 2
- Pacotes Python listados em `requirements.txt`

Instalacao sugerida:

```bash
cd src
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Compilar e subir a topologia

Use o fluxo abaixo para abrir a topologia em modo interativo:

```bash
cd src
make clean
make run
```

A topologia padrao em `src/Makefile` ja aponta para `topologies/topo_trabalho3.json`. O alvo `make run` abre o prompt `mininet>` para a demonstracao em tempo real. Para executar o teste automatico antigo baseado em `test.json`, use:

```bash
make run-test
```

## Iniciar o controlador/interface

O controlador abre uma porta UDP para telemetria e tambem pode capturar os quadros Ethernet `0x6666` exportados pelo P4 atual.

No host coletor `h3` dentro do Mininet, execute:

```bash
python3 controller_trabalho3.py --host 0.0.0.0 --web-port 8080 --udp-port 5000 --raw-iface eth0
```

Como o modo `--raw-iface` captura quadros Ethernet diretamente, ele precisa de permissao de socket raw. Se aparecer `PermissionError: Operation not permitted`, rode com `sudo` usando o Python do ambiente virtual:

```bash
sudo /home/p4/src/p4dev-python-venv/bin/python3 controller_trabalho3.py --host 0.0.0.0 --web-port 8080 --udp-port 5000 --raw-iface eth0
```

Se executar fora do namespace do host e a interface se chamar `h3-eth0`, troque `eth0` por `h3-eth0`.

Acesse a interface em:

```text
http://localhost:8080
```

Em uma VM VirtualBox, se o navegador estiver no sistema hospedeiro, acesse pelo IP exibido pelo Flask, por exemplo `http://10.0.2.15:8080`, e garanta que a rede da VM permita conexao do hospedeiro para a porta 8080.

## Gerar trafego para demonstracao

Exemplos no prompt do Mininet:

```bash
h1 ping h2
h1 ping -c 25 h2
h1 iperf -c 10.0.2.2 -u -b 1M -t 10
h1 iperf -c 10.0.2.2 -u -b 5M -t 10
h3 ping h2
```

Para `iperf`, inicie o servidor no destino:

```bash
h2 iperf -s -u
```

## Validacao

Funcionou se:

- o terminal do controlador mostrar logs de telemetria recebida;
- a tabela listar o `switch_id`, `window_id` e os valores recentes;
- os graficos de `packet_count`, `byte_count`, `min_ttl`, `udp_count` e `avg_pkt_size` forem atualizados automaticamente;
- o grafico de UDP subir quando trafego `iperf -u` for gerado;
- `packet_count` e `byte_count` mudarem quando a intensidade do trafego mudar.

## Observacao sobre o P4

O P4 nao foi modificado para o Trabalho 3. O arquivo atual ja exporta o payload esperado de 18 bytes, incluindo `switch_id` e `window_id`.
