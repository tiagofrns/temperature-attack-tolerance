# Projeto 2 de SSLE no Ubuntu com Incus e K3s

O laboratório usa o projeto Incus `ssle-p1`, a rede `ssle-p1br` e o armazenamento `dir` do Ubuntu. Não há uma VM Debian. O Incus guarda os ficheiros no disco do anfitrião à medida que são criados. Desligar o laboratório liberta RAM. As bases de dados e as imagens ficam guardadas.

## Utilização

Executa os comandos a partir da [raiz de proj2](../../README.md). O nome interno `ssle-p1` identifica o projeto Incus que já contém os nove contentores e o volume SQLite. A pasta do repositório não determina o nome do projeto Incus.

| Comando | Resultado |
| --- | --- |
| `./lab estado` | Lista os contentores, nós, agentes e endereços, mesmo quando parte do laboratório está desligada. |
| `./lab verificar` | Verifica o laboratório completo e compara a média do Analytics com a referência calculada pelo cliente. |
| `./lab integrar` | Atualiza o Analytics, o cliente e as quatro regras adicionais do Prometheus a partir do projeto 2. |

O comando `./lab integrar` pressupõe que os nós do cluster e o Prometheus estão ligados. Usa a imagem local do Compose após conferir [analytics.py](../../apps/analytics.py), [resource_exporter.py](../../apps/resource_exporter.py) e [client.py](../../monitoring/client.py). Se algum destes ficheiros diferir, reconstrói a imagem. Se mudares o Dockerfile ou as dependências, executa também `docker compose build storage` antes de integrar. O identificador da imagem serve para distinguir versões locais. A assinatura com Cosign continua por implementar.

O [cliente](../../monitoring/client.py) consulta o Storage no cluster antes e depois de cada pedido ao Analytics. Nas três leituras recuperadas, a média esperada e a observada foram 25,42 °C. O modo de referência de 24 °C usa uma base separada em Docker Compose.

### Arranque e paragem

| Comando | O que liga |
| --- | --- |
| `./lab app` | Cluster K3s, aplicação, cliente e exporters |
| `./lab monitor` | Prometheus, Alertmanager, Pushgateway, publicador e ponte de alertas |
| `./lab wazuh` | Gestor, indexador, Filebeat e painel Wazuh |
| `./lab dns` | DNS e cliente que valida o destino de Analytics |
| `./lab correio` | Postfix, Dovecot, SpamAssassin, gateway e monitorização de correio |
| `./lab smtp` | Cliente SMTP auxiliar |
| `./lab pagina` | Página estática isolada do exercício de DNS |
| `./lab docker` | Contentor de compilação |
| `./lab parar` | Desliga ordenadamente os contentores do laboratório |

Usa apenas os componentes necessários. Para trabalhar na aplicação basta `./lab app`. Acrescenta `./lab monitor` para ver as métricas. Para recuperar a configuração completa de monitorização após reiniciar o Ubuntu, liga também `./lab wazuh`, `./lab dns` e `./lab correio`. O painel do Wazuh pode demorar alguns minutos a ficar disponível. Os agentes voltam a ligar-se ao gestor. O Prometheus assinala como indisponíveis os alvos desligados.

O arranque automático está desativado. O comando de arranque verifica a RAM disponível antes de iniciar cada contentor e reserva uma margem de 1,5 GiB. Os nós podem demorar cerca de dois minutos a desligar. O comando de paragem não apaga volumes. A opção `boot.autostart=false` evita que o laboratório arranque com o Ubuntu.

## Acesso a partir do Ubuntu

| Serviço | Endereço |
| --- | --- |
| Wazuh | [Painel](https://10.171.72.186/) |
| Prometheus | [Alvos](http://10.171.72.21:9090/targets) e [Consultas](http://10.171.72.21:9090/graph) |
| Analytics | [Média das temperaturas](http://10.171.72.74:30503/average) |
| Ingestion | `http://10.171.72.74:30501/ingest` aceita POST |
| Exporters de saúde, recursos e cliente | `10.171.72.74` nas portas `30800`, `30801` e `30802` |
| Cliente DNS | `10.171.72.8:8004` |
| Gateway de correio | `10.171.72.142:9096` |

O certificado HTTPS do Wazuh foi gerado para o laboratório. O navegador pode apresentar um aviso. A instalação criou uma nova palavra-passe de `admin`. Podes consultá-la num terminal privado, sem a guardar no repositório, com o comando seguinte.

```bash
incus --project ssle-p1 exec wazuh-container -- grep -m1 'Password:' /root/ssle-install.log
```

O Alertmanager só escuta dentro do contentor de monitorização. Para consultar o estado dos serviços e dos nós, usa os comandos abaixo.

```bash
incus --project ssle-p1 list
incus --project ssle-p1 exec prometheus-container -- curl -fsS http://127.0.0.1:9093/-/ready
incus --project ssle-p1 exec k3s-master -- k3s kubectl -n ssle get pods,svc,pvc
incus --project ssle-p1 exec wazuh-container -- /var/ossec/bin/agent_control -l
```

## Recuperação de 26 de dezembro de 2026

- A pasta `source/` preserva os ficheiros adaptados do projeto 1 para recuperação. Os arquivos de imagens e dados originais ficam em `../../../ssle-recovery` relativamente a este guia. A aplicação em desenvolvimento fica em [apps](../../apps/) e o cliente em [monitoring](../../monitoring/).
- Os dois nós K3s v1.36.5+k3s1 usam contentores Debian 13 sem privilégios, OverlayFS e o modo de utilizador do kubelet. A rede dos serviços Kubernetes e o SNAT do kube-proxy estão configurados nos nós. As ligações a um serviço podem apresentar o IP do nó como origem.
- A rede do projeto é `10.171.72.0/24`. O nó principal, o segundo nó e o Prometheus usam os sufixos `.74`, `.254` e `.21`. O nome `analytics.lab.test` resolve para `10.171.72.74`. As imagens antigas usam o prefixo `ssle_` nas métricas. O Prometheus retira esse prefixo ao recolhê-las para manter compatibilidade com as regras do repositório.
- As duas cópias SQLite tinham os mesmos três registos. Foram importados uma única vez para o volume `storage-data`. O sensor ficou a zero réplicas, como no manifesto original, para conservar as três medições. A média inicial é 25,42 °C. O histórico de eventos do Wazuh e as séries temporais do Prometheus começaram de novo.
- O Wazuh 4.14.12 tem cinco agentes registados. Os identificadores de Prometheus, DNS, correio, nó principal e segundo nó são, respetivamente, `001`, `002`, `003`, `004` e `005`. As respostas da ponte usam estes identificadores. Se voltares a registar agentes, verifica os destinos antes de usar as respostas automáticas.
- A deteção de vulnerabilidades está ativa com o catálogo local. Os contentores ficaram sem rota predefinida para a Internet. A atualização automática do catálogo falhou por falta de resolução externa. O envio de correio para fora do laboratório está desativado. Os acessos temporários aos repositórios de pacotes foram retirados.
- O Wazuh tem um limite de 3 GiB de RAM e o indexador usa uma heap de 768 MiB. É uma configuração reduzida de laboratório. A primeira importação do catálogo ocupou cerca de 11 GiB temporários, além da base de dados. Convém verificar o espaço livre antes de uma nova importação. O Prometheus conserva até dois dias de métricas com o limite de 256 MB para os blocos.
- A pasta `install/` contém os passos usados nesta recuperação. São auxiliares de instalação para este ambiente. Reaplicar os manifestos históricos pode repor as imagens antigas. Nesse caso, executa `./lab integrar` a partir da raiz para voltar ao projeto 2. Para uso diário usa `./lab`. O comando `incus` sem o argumento `--project ssle-p1` pode atuar noutro laboratório. Os scripts antigos da VM podem pressupor outros endereços e identificadores.

## Verificações efetuadas

Os dois nós ficaram prontos e os sete serviços previstos estavam disponíveis. Os oito alvos do Prometheus responderam, os quatro serviços da aplicação passaram as sondas e os dois conjuntos de testes de regras passaram. O cliente DNS recebeu HTTP 200 e a média de 25,42 °C. O indexador apresentou estado verde, os cinco agentes ficaram ativos e o painel apresentou a página de início de sessão. A integração reutilizou a imagem local do projeto 2. As demonstrações dos três cenários do projeto 1 não foram repetidas.
