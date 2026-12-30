# Operar o K3s no Ubuntu

Este guia pressupõe o laboratório já instalado. O cluster usa `core` para o cliente e o Storage, `analytics` para as variantes, `proxy` para o proxy e `cosign-system` para o Sigstore. O comando local identifica o ambiente Incus pelo nó `k3s-master`.

## 1. Confirmar o estado

```bash
./infra/incus/bin/incus list
```

Arranca os serviços abaixo, indicando apenas os que estiverem parados.

```bash
./infra/incus/bin/incus start oci-registry k3s-master k3s-security k3s-node1
```

Quando o K3s estiver disponível, confirma o estado dos nós, do proxy e das três variantes.

```bash
./infra/incus/bin/incus exec k3s-master -- k3s kubectl get nodes
./infra/incus/bin/incus exec k3s-master -- k3s kubectl get pods,svc -A | grep -E '^(core|analytics|proxy|cosign-system) '
```

Os nós permitem consultar a aplicação. A verificação completa também usa `prometheus-container`, `wazuh-container`, `dns-server-container` e `mail-container`. O arranque automático está desativado. Verifica a memória e o disco disponíveis antes de ligar o conjunto. O Wazuh tem um limite de 3 GiB de RAM e o indexador usa uma heap de 768 MiB.

## 2. Ver um pedido

Abre dois terminais no Ubuntu. No primeiro, segue os registos do proxy.

```bash
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n proxy logs -f -l app=proxy --tail=5
```

No segundo, faz o pedido.

```bash
curl -i --noproxy '*' http://10.171.72.74:30503/average
```

| O que queres ver | Onde procurar |
| --- | --- |
| Variante selecionada | Cabeçalho `X-MTD-Backend` e campo `backend` no JSON |
| Um pedido entre os das sondas | Cabeçalho `X-Request-ID` e campo `request_id` |
| Réplica que respondeu | `analytics_pod` e `analytics_pod_uid` no proxy |
| Leitura confirmada | `storage_pod` no proxy e evento `stats` com o mesmo ID no Storage |
| Destino interno e imagem configurada | `target`, `backend_image` e `backend_image_id` |
| Estado HTTP e duração em milissegundos | `status` e `duration_ms` |

O ID da imagem é recolhido durante a instalação. O proxy regista as consultas a `/average` e os erros do destino. Uma verificação de saúde bem-sucedida não produz uma linha de pedido. O sensor está com zero réplicas para conservar as três leituras no volume SQLite. A média é de 25,42 °C enquanto esses dados não mudarem.

Para cruzar um pedido recente, copia o ID completo de **Requests** no Grafana. Os registos locais estão sujeitos à rotação dos logs e à substituição de pods.

```bash
read -r -p "X-Request-ID: " id
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n proxy logs -l app=proxy --tail=-1 --since=15m | grep -F -- "$id"
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n core logs deploy/storage --since=15m | grep -F -- "$id"
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n core logs deploy/temperature-client --since=15m | grep -F -- "$id"
```

Só os pedidos do cliente de monitorização têm um evento `client_validation`. Compara `expected`, `observed` e `outcome` com os detalhes do mesmo pedido no Grafana.

O Storage em `core` usa a imagem local construída por `./infra/incus/storage build`. Após rever o ID produzido, `./infra/incus/storage deploy sha256:…` importa essa imagem e atualiza o Deployment no mesmo nó, com o PVC existente. Durante a troca, a réplica antiga atende pedidos até a nova ficar pronta. O comando repõe a estratégia `Recreate` no fim. As variantes e o proxy seguem a publicação assinada.

## 3. Selecionar o modo ou a variante

Na raiz do repositório, escolhe uma operação.

| Comando | Resultado |
| --- | --- |
| `./infra/incus/proxy random` | Usa as três variantes assinadas e varia o destino e o intervalo entre trocas (20 a 40 s). |
| `./infra/incus/proxy round-robin` | Percorre as três rotas saudáveis de 30 em 30 s. |
| `./infra/incus/proxy static` ou `./infra/incus/proxy flask` | Mantém o Flask fixo. |
| `./infra/incus/proxy go` | Seleciona a versão assinada de Go. |
| `./infra/incus/proxy rust` | Seleciona a versão assinada de Rust. |
| `./infra/incus/verificar` | Verifica o cliente, as quatro imagens, a rota, o Prometheus e o Wazuh. |
| `./infra/incus/integrar build` | Constrói a imagem local do cliente e apresenta o identificador para revisão. |
| `./infra/incus/integrar sha256:…` | Instala o cliente aprovado e o serviço interno de validação, atualiza as regras e verifica as versões assinadas. |
| `./infra/incus/bin/resources` | Atualiza o exportador em `core`. Em `analytics` e `proxy` permite apenas listar métricas de pods pela API `metrics.k8s.io`. |
| `./supply-chain/release check` | Atualiza as duas tabelas no Grafana e testa as rejeições. |

O comando de seleção usa apenas as [imagens verificadas](../../supply-chain/README.md). O Service `proxy/mtd` expõe a porta `30503` e o cliente continua a usar `analytics:5003` através de DNS. A mudança de modo prepara a nova configuração antes de mover o seletor do Service. A anterior fica com zero réplicas após quatro segundos. As rotações agendadas acontecem dentro do processo, sem criar pods.

## 4. Monitorização e paragem

- [Prometheus](http://10.171.72.21:9090/targets) recolhe métricas a cada 15 s. O Alertmanager só está acessível dentro do contentor de monitorização.
- O [Wazuh](https://10.171.72.186/) usa um certificado local. Os agentes de Prometheus, DNS, correio e dos dois nós têm os IDs 001 a 005. Confirma os destinos das respostas automáticas se voltares a registar agentes.
- Para desligar só a aplicação, para primeiro o nó de trabalho e depois o nó principal. Os volumes permanecem no disco.

```bash
./infra/incus/bin/incus stop k3s-node1 --timeout 150
./infra/incus/bin/incus stop k3s-security --timeout 150
./infra/incus/bin/incus stop k3s-master --timeout 150
./infra/incus/bin/incus stop oci-registry --timeout 150
```
