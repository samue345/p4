# 1. Descricao geral da solucao

O Trabalho 3 foi implementado como complemento do Trabalho 2. O plano de dados P4 ja existente foi reaproveitado, pois ele ja exporta as quatro metricas pedidas e tambem inclui `switch_id` e `window_id` no payload de telemetria.

A nova solucao adiciona o controlador `controller_trabalho3.py`, uma interface web em Flask + Socket.IO e graficos em Chart.js. O controlador recebe as amostras, decodifica os campos, guarda historico temporal por switch e envia cada nova amostra para a pagina em tempo real.

![Interface em execucao](prints/interface_execucao.png)

# 2. Topologia utilizada

A topologia utilizada e a mesma do Trabalho 2, definida em `topologies/topo_trabalho2.json`. Ela possui um switch P4 `s1` conectado aos hosts `h1`, `h2` e `h3`.

O host `h3` atua como coletor/controlador. No programa P4, a constante `CPU_PORT` aponta para a porta 3, que e a porta ligada ao coletor. A sessao de clone usada para enviar os relatorios esta configurada em `mirror_trabalho2.txt`.

# 3. Recepcao das mensagens de telemetria

O controlador abre um socket UDP na porta configurada, por padrao `5000`, e fica recebendo mensagens continuamente. Pacotes invalidos sao ignorados com log de aviso, sem derrubar o processo.

Como o Trabalho 2 deste projeto exporta os relatorios como quadros Ethernet com EtherType `0x6666`, o controlador tambem oferece a opcao `--raw-iface`. Essa opcao usa Scapy para capturar os quadros na interface do coletor e reaproveita exatamente a mesma funcao de decodificacao do payload.

# 4. Campos decodificados

O payload esperado tem 18 bytes:

| Campo | Tamanho |
| --- | --- |
| `switch_id` | 1 byte |
| `window_id` | 4 bytes |
| `packet_count` | 4 bytes |
| `byte_count` | 4 bytes |
| `min_ttl` | 1 byte |
| `udp_count` | 4 bytes |

A funcao `decode_telemetry(payload: bytes)` valida o tamanho do payload e decodifica os campos em ordem de rede. Alem disso, calcula:

```python
avg_pkt_size = byte_count / packet_count if packet_count else 0
```

# 5. Identificacao do switch de origem

O switch de origem e identificado pelo campo `switch_id`, que ja e preenchido no P4 do Trabalho 2 pela constante `SWITCH_ID`. A interface nao agrega todos os switches em um unico valor: cada linha da tabela e cada serie dos graficos mostram explicitamente o switch que gerou a amostra.

Neste projeto, a topologia base usa um switch (`s1`) com `SWITCH_ID = 1`. Se a topologia for expandida para mais switches, cada programa/instancia P4 deve usar um `SWITCH_ID` distinto para que a interface separe corretamente as series.

# 6. Interface de visualizacao em tempo real

A interface web fica em `templates/index.html`, `static/app.js` e `static/style.css`. Ela se conecta ao backend por Socket.IO.

A pagina exibe:

- tabela com os valores mais recentes por switch;
- grafico de linha para `packet_count`;
- grafico de linha para `byte_count`;
- grafico de linha para `min_ttl`;
- grafico de linha para `udp_count`;
- grafico adicional para `avg_pkt_size`.

Quando uma nova amostra chega, o backend executa `socketio.emit("telemetry", sample)`. O JavaScript recebe o evento, atualiza a tabela e redesenha os graficos sem recarregar a pagina.

# 7. Comandos para compilar e executar

Instalar dependencias:

```bash
cd src
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Compilar e iniciar a topologia do Trabalho 2:

```bash
cd src
make clean
make
```

Executar o controlador no host coletor `h3`:

```bash
python3 controller_trabalho3.py --host 0.0.0.0 --web-port 8080 --udp-port 5000 --raw-iface eth0
```

Abrir a interface:

```text
http://localhost:8080
```

# 8. Demonstracao e analise dos resultados

Para demonstrar a reacao da interface, gere trafego no Mininet:

```bash
h1 ping h2
h2 iperf -s -u
h1 iperf -c 10.0.2.2 -u -b 1M -t 10
h1 iperf -c 10.0.2.2 -u -b 5M -t 10
h3 ping h2
```

Com trafego ICMP, os graficos de `packet_count` e `byte_count` devem receber novas amostras a cada janela de pacotes observada. Com trafego UDP via `iperf -u`, o campo `udp_count` deve aumentar. Ao mudar a banda de `1M` para `5M`, os valores de bytes e a frequencia de novas janelas tendem a crescer. O `avg_pkt_size` tambem pode mudar conforme o tamanho dos pacotes gerados.

![Mudanca de trafego](prints/mudanca_trafego.png)

# 9. Conclusao

O Trabalho 3 complementa o Trabalho 2 sem refazer a arquitetura P4. O controlador recebe as mensagens exportadas, valida e decodifica o payload de 18 bytes, identifica a origem pelo `switch_id`, mantem historico limitado em memoria e disponibiliza uma interface em tempo real.

A solucao permite observar as quatro metricas obrigatorias (`packet_count`, `byte_count`, `min_ttl` e `udp_count`) e a metrica calculada `avg_pkt_size`, demonstrando visualmente o impacto de mudancas no trafego da rede.
