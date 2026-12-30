# Monitoring and verification

## Grafana no Ubuntu

O [painel do proxy](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light) usa o K3s do Incus. É independente do Compose de testes. Com os nós e o proxy ativos, executa na raiz do repositório:

```sh
./monitoring/grafana/start
```

O arranque lê a credencial de `proxy/mtd-dashboard` criada na instalação e verifica o acesso ao proxy assinado na porta `30503`. Requer as ferramentas de [instalação do proxy](../infra/incus/README.md), Python 3, OpenSSL e Docker Compose. O Grafana corre no Ubuntu e só publica a porta em `127.0.0.1:3000`. Qualquer utilizador local pode consultar o painel e as fontes de dados como Viewer. A palavra-passe de administração fica em `monitoring/grafana/.env`, excluído do Git. O acesso entre Grafana e K3s usa HTTP na rede privada do laboratório. Não exponhas estas portas na Internet.

- A cada 2 s, o Infinity consulta `GET /mtd` com um token. O Business Text desenha o último pedido concluído. A consulta não gera pedidos a `/average`. Os gráficos abaixo da tabela consultam o Prometheus do Incus, com recolha a cada 15 s e uma janela de visualização de cinco minutos.
- **Active backend** usa `mtd_backend_active` quando o alvo `analytics` está acessível. Cada segmento azul mostra a variante observada na recolha. O instante exato de uma troca está em **Rotations**. O gráfico pode omitir mudanças entre recolhas.
- **Client latency** apresenta a média e o percentil 95 estimado das consultas do cliente de monitorização em janelas móveis de um minuto. A média usa a soma das durações dividida pela contagem. O p95 usa os intervalos do histograma `client_request_duration_seconds`. Estes tempos incluem a comunicação com o proxy e excluem a leitura da referência.
- A linha superior mostra a rota atual. Clica na imagem para ver a referência completa. O digest é o configurado na publicação, comum às réplicas da mesma versão. O painel não verifica assinaturas a cada pedido.
- Em **Requests**, a coluna **Pod** mostra o sufixo do nome da réplica. Seleciona uma linha para ver o ID completo do pedido, o nome e UID do pod de Analytics, o digest e o pod do Storage. Uma seta indica uma segunda tentativa. O painel identifica a resposta final e deixa o pod em branco se nenhuma réplica respondeu. A duração é medida no proxy e a média é a devolvida pelo Analytics. **Back to live** retoma o fluxo.
- **Storage** mostra **ID matched** quando o Storage devolveu o ID do mesmo pedido e o nome do seu pod. **Unconfirmed** indica uma resposta sem cache mas sem confirmação. **Cache** e **Fallback** identificam uma média em cache. **Skipped** assinala uma rejeição por quota. Para confirmar o evento em disco, [consulta os registos do Storage](../infra/incus/README.md#2-ver-um-pedido).
- Em **Rotations**, consulta a origem, o destino e o motivo. Os totais por implementação contam as respostas do Analytics na janela de pedidos. O proxy retém em memória os últimos 180 pedidos GET e 24 mudanças. Reiniciar o pod limpa esta janela. Sem um pod pronto, a fonte fica indisponível.
- Em **Supply chain**, **Deployed images** mostra a última verificação por imagem. **Security tests** separa a decisão observada do resultado do teste. O comando `./supply-chain/release check` atualiza ambas as tabelas via Pushgateway. A recolha pode demorar 15 s.

Para alterar o desenho, edita [panel.js](grafana/panel.js) e [panel.css](grafana/panel.css), executa `python3 monitoring/grafana/dashboard.py` e atualiza o navegador após a leitura periódica do ficheiro pelo Grafana. Para parar apenas o Grafana, usa `docker compose -f monitoring/grafana/compose.yaml stop`. Para voltar a ligar usa `./monitoring/grafana/start`.

### Validação por pedido

Em **Requests**, seleciona uma linha para ver **Client check**, **Expected** e **Observed**. O cliente compara a resposta de `/average` com a média calculada a partir da soma e da contagem do Storage. Lê `/stats` antes e depois do pedido. Se os valores mudarem, a comparação fica inconclusiva.

| Check | Significado |
| --- | --- |
| Pass | A média observada coincide com a referência arredondada a duas casas decimais. |
| Fail | O cliente detetou uma média incorreta, uma resposta inválida ou um erro HTTP. |
| N/A | Faltam medições, a referência está indisponível ou os dados mudaram. |
| — | Não há validação para este ID ou o cliente está indisponível. O detalhe distingue os dois casos. |

O cliente guarda em memória as últimas 180 validações com ID. O proxy consulta o serviço interno `client-validation` ao servir `/mtd` e associa cada resultado pelo `X-Request-ID` completo. Um pedido manual fica sem validação. Uma falha de ligação sem ID entra nas métricas do cliente, sem ser atribuída a um pedido. Reiniciar o cliente limpa esta janela. Os IDs ficam nos [registos](../infra/incus/README.md#2-ver-um-pedido) e fora das etiquetas do Prometheus.

### Gráficos do Prometheus

- **Temperature · client checks** mostra os valores da última sonda em cada recolha. Para conferir um pedido específico, usa **Requests**.
- **Requests and errors per second** apresenta taxas numa janela móvel de um minuto. O proxy conta cada `GET /average` concluído uma vez, mesmo com nova tentativa. **HTTP errors** inclui respostas 4xx e 5xx. **Client failures** inclui erros HTTP e de transporte, respostas inválidas e médias erradas. As séries podem incluir a mesma falha e não devem ser somadas.
- **CPU usage** e **RAM usage** mostram millicores e memória em uso (working set em MiB) do proxy, Analytics, Storage e cliente. Analytics soma todas as réplicas de Flask, Go e Rust.

## Incus and K3s

Use `python3 monitoring/check.py --incus` from the repository root for the
recovered cluster. The check queries the lab Prometheus at `10.171.72.21:9090`.
It expects eight targets, four application health probes, the Kubernetes
resource exporter, a fresh client measurement and agreement with Storage.
Each environment has its own SQLite database.

In Incus the scrape interval is 15 seconds. The command `./infra/incus/integrar` selects
`AnalyticsWrongAverage`, `ClientStalled`, `ClientRequestFailed` and
`ClientValidationUnavailable` from [alerts.yml](config/alerts.yml). These are visible
in [Prometheus](http://10.171.72.21:9090/alerts). The existing Wazuh bridge
handles only `AnalyticsClientImpact` and `DNSPolicyRejections`. The installer
also updates the two HTTP 429 rules in place, keeping the Incus alert labels
and the 15-second hold time. The monitoring check verifies that both rules use
the proxy counter and that every configured backend exports it. A rollback to
a proxy without this metric leaves these rules without data and fails the check.

## Alertas no Wazuh

No [Wazuh](https://10.171.72.186/), escolhe o intervalo da execução e procura por `rule.groups:incidents` para investigar falhas. Usa `rule.groups:security_tests` para consultar os ensaios e `rule.groups:operations` para acompanhar a atividade normal. Acrescenta `AND rule.groups:monitoring` para limitar os resultados a estas regras.

| Grupo | Evento | Nível | Regra |
| --- | --- | ---: | --- |
| `security_tests` | Rejeição esperada | 3 | 100301 |
| `security_tests` | Resultado inesperado ou verificação incompleta | 5 | 100302 |
| `operations` | Nova imagem aprovada e ativada | 3 | 100304 |
| `operations` | Rotação programada | 3 | 100311 |
| `operations` | Recuperação confirmada pelas sondas | 5 | 100312 |
| `incidents` | Comutação por falha ou perda de alternativa | 8 | 100313, 100315 |
| `incidents` | Imagem sem assinatura | 10 | 100305 |
| `incidents` | Assinatura não autorizada ou média incorreta | 12 | 100306, 100307 |
| `incidents` | Sem destino elegível | 14 | 100314 |

O agente do nó de trabalho recolhe os eventos `mtd_routing` do proxy. O comando de publicação escreve as decisões `image_release` no registo do agente de monitorização. Estes dois caminhos são independentes do Alertmanager. As [regras do Wazuh](../supply-chain/setup/wazuh.xml) usam o campo `kind` para separar os testes, mesmo quando falham. Repetir `./supply-chain/release verify` com sucesso não volta a anunciar a aprovação de uma versão.

Para confirmar a separação, executa `./supply-chain/release check`. São esperados quatro eventos da regra `100301`. O caso de 95 °C fica isolado do tráfego de clientes. Se faltar um evento no painel, compara o ficheiro `/var/ossec/logs/alerts/alerts.json` do gestor com o estado do indexador.

## Docker Compose measurements

Prometheus scrapes every five seconds. The health exporter checks the
Ingestion TCP listener, Storage statistics and the Analytics health endpoint.
The last acknowledged sensor write provides a separate end-to-end write signal.
Health checks leave the Analytics request budget untouched.

The client reads `/average` every two seconds after the previous probe finishes.
It records the request duration even on failure. In live mode it reads
`/stats` before and after each request. When both snapshots agree, it calculates
the expected mean from the count and sum, rounded to two decimal places. This
assumes trustworthy Storage and append-only measurements. It cannot establish
the physical accuracy of a sensor.

| Client outcome | Meaning |
| --- | --- |
| `success` | Numeric response matches the expected mean |
| `wrong_average` | HTTP 200 with a numeric result that disagrees with the reference |
| `invalid_response` | Malformed payload, missing field, non-finite value or unexpected null |
| `no_data`, `data_changed`, `reference_unavailable` | Inconclusive check, excluded from verified successes |
| `http_error`, `timeout`, `connection_error` | Request failed |

The two additional Storage reads are outside the latency timer but add work to
Storage. The monitoring client measures availability and accuracy at a low request rate.

The client, health checks and Prometheus use the Go proxy at `analytics:5003`.
It forwards `/metrics` from the selected implementation. In Compose the resource
job continues to scrape the Python service at `analytics-flask:8001` even when
the Go or Rust variant serves the requests. Use the K3s resource exporter for
the native services, filtering by `app="go"` or `app="rust"` in `namespace="analytics"`.
Counters and cache state belong to individual processes. Changing targets
can reset a series or cause a jump in an aggregated rate.

Each Python application container serves its own resource counters on internal port
8001, reading its private cgroup v2. The CPU counter is cumulative. Memory includes
cache and is not directly comparable with the previous Kubernetes working set.
Missing counters set `resource_collection_up` to zero. No Docker socket or host
filesystem mount is needed.

## Proxy rotation

The proxy adds the following series to `/metrics`. Use the JSON `route_change` events for the exact sequence between scrapes. Each process starts its own counters. The proxy also makes functional probes, so aggregate backend request counts include probes.

| Question | PromQL |
| --- | --- |
| Selected policy | `mtd_mode == 1` |
| Current route | `mtd_backend_active == 1` |
| Ready implementations | `sum(mtd_backend_healthy)` |
| Estimated HTTP 429 responses per backend in the last minute | `sum by (backend) (increase(mtd_rate_limit_rejections_total{job="analytics"}[1m]))` |
| Changes per reason | `sum by (reason) (increase(mtd_route_changes_total[5m]))` |

## Queries

Use the [Prometheus query page](http://127.0.0.1:9090/query). The histogram
quantiles are estimates. Allow enough observations before interpreting them.

| Observation | PromQL |
| --- | --- |
| Outcomes over five minutes | `sum by (outcome) (increase(client_requests_total[5m]))` |
| Observed and expected mean | `{__name__=~"client_(observed\|expected)_temperature_celsius"}` |
| Client p95 in seconds | `histogram_quantile(0.95, sum by (le) (rate(client_request_duration_seconds_bucket[5m])))` |
| Responses per second by status (fixed backend only) | `sum by (status) (rate(analytics_requests_total[1m]))` |
| CPU in cores per service | `sum by (service) (rate(container_cpu_usage_seconds_total[1m]))` |
| Memory in MiB | `container_memory_current_bytes / 1024 / 1024` |
| Probe health | `service_up` |
| Configured requests per second, zero if disabled | `analytics_rate_limit_per_second` |

## Rate limit and client interval

The original five requests per second per IP per Analytics process remain
enabled by default. All three implementations use the proxy peer address as their limiter key, so clients sharing a proxy share a budget. Change the budget or disable it explicitly for a controlled
capacity experiment. Record the setting in each run. These alternatives apply
to the running Compose stack and recreate only the affected services.

```sh
ANALYTICS_RATE_LIMIT_PER_SECOND=20 docker compose up -d analytics-flask
ANALYTICS_RATE_LIMIT_ENABLED=false docker compose up -d analytics-flask
CLIENT_INTERVAL_SECONDS=1 docker compose up -d client
docker compose up -d analytics-flask proxy client
```

The final command restores defaults if the shell and `.env` contain no overrides.
The proxy counts HTTP 429 responses on `/average` against the backend that
answered the request. It exports every configured backend on each scrape,
including inactive ones. Direct requests to a pod and internal probes are
outside this counter. The forwarded `analytics_requests_total` series belongs
to the current backend and can jump on rotation.

`AnalyticsRateLimitRejections` identifies the backend with a new rejection.
`AnalyticsClientImpact` sums the increases across backends and also requires
an estimated five or more rejections in one minute, mean client latency above
100 ms and the existing client and service checks. Only the latter HTTP 429
rule is forwarded to Wazuh in Incus. Compose uses a local webhook.
