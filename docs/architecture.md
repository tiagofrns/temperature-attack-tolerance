# Percurso de uma consulta de temperatura

O cliente pede `GET /average`. O proxy envia o pedido a **uma** das três implementações internas de Analytics. A [configuração do K3s](../infra/incus/README.md) permite escolher a variante sem alterar o endereço do cliente.

```mermaid
flowchart LR
    Client["Cliente"] -->|"analytics:5003"| Entry["proxy/mtd<br/>NodePort 30503"]
    Entry --> Proxy["Proxy Go"]
    Proxy --> Flask["Flask · Python"]
    Proxy --> Go["Go"]
    Proxy --> Rust["Rust"]
    Flask -->|"/stats"| Storage["Storage · SQLite"]
    Go -->|"/stats"| Storage
    Rust -->|"/stats"| Storage
    Client -. "validação independente" .-> Storage
    Prom["Prometheus"] -->|"/metrics"| Entry
    Prom --> Alert["Alertmanager"]
    Alert --> Bridge["Ponte de alertas"]
    Bridge --> Wazuh["Wazuh"]
    classDef control fill:#f9f1e4,stroke:#8a5726,color:#442b11
    classDef service fill:#e7f4f1,stroke:#287265,color:#123931
    classDef entry fill:#e9eff9,stroke:#3d5982,color:#1a3055
    class Prom,Alert,Bridge,Wazuh control
    class Proxy,Flask,Go,Rust,Storage service
    class Client,Entry entry
```

O diagrama representa o K3s em Incus em modo normal. Durante a proteção, cada variante pode responder com a média em cache. A ponte só encaminha para o Wazuh os alertas configurados. No Compose, o acesso é local pela porta 5003 e o recetor de alertas guarda notificações em JSON.

| Operação | Comportamento do proxy |
| --- | --- |
| `GET /average` | Encaminha a consulta e regista o resultado em JSON, incluindo o estado HTTP e a duração. |
| `GET /healthz` | Devolve o último estado das sondas. Responde 503 sem destino elegível. |
| `GET /livez` | Verifica apenas o processo Go. |
| `GET /metrics` | Junta as métricas MTD às da variante ativa. Sem destino, expõe apenas as métricas do proxy. |

## Rotação e recuperação

O [seletor](../apps/proxy/rotation.go) guarda uma rota ativa por processo. Em `static` existe apenas a variante escolhida. Em `round-robin`, a ordem é Flask → Go → Rust, com 30 segundos por variante. Em `random`, o proxy sorteia a primeira variante e, a cada intervalo de 20 a 40 segundos, escolhe outra entre as saudáveis. Se restar apenas uma, mantém-na até à próxima decisão. Uma troca afeta os pedidos novos. Cada pedido em curso conserva o destino inicial enquanto este responder.

1. As [sondas](../apps/proxy/health.go) consultam `/healthz` em paralelo a cada 2 s. Cada verificação tem um orçamento total de 1,5 s.
2. Antes de admitir uma variante, o proxy exige duas verificações consecutivas com sucesso. Nos ambientes de execução, consulta também `/average` e compara a média com duas leituras de `/stats` do Storage, antes e depois do pedido. Repete a validação funcional aproximadamente a cada 10 a 12 s. Estas consultas contam para o limite de cada variante.
3. Uma média errada com dados estáveis, uma resposta inválida, um erro de transporte ou uma falha de saúde retiram a variante. Um HTTP 429 ou uma alteração dos dados entre leituras tornam a validação inconclusiva. Uma média em cache dentro do prazo pode diferir da média atual. Nesse caso, não serve como prova para readmitir uma variante.
4. Num modo automático, se o destino ativo falhar, o proxy seleciona uma alternativa saudável sem esperar pelo temporizador. Se a leitura falhar antes do envio da resposta, pode tentar mais uma vez noutra variante com o mesmo ID. Um HTTP 429 é devolvido ao cliente sem nova tentativa.
5. Sem destino elegível, o proxy responde 503 a novas consultas e continua as sondas. No K3s, a perda de prontidão pode também retirar o pod dos destinos do serviço. Uma variante recuperada volta a ser elegível após dois sucessos consecutivos.

Em [`/average`](../apps/proxy/main.go), cada tentativa dispõe de 1,2 s para ligar, receber os cabeçalhos e ler o corpo. As duas tentativas partilham um limite global de 2,5 s. Assim, o proxy pode repetir a leitura antes de o cliente desistir aos 3 s. O cancelamento pelo cliente interrompe a operação sem penalizar a variante. O limite global de `/metrics` mantém-se em 5 s.

Os eventos JSON `backend_down`, `backend_ready` e `route_change` permitem distinguir o arranque (`startup`), a rotação agendada (`timer`), a retirada da rota ativa (`failover`) e o regresso após indisponibilidade total (`recovery`). A validação numérica é periódica. Uma resposta errada pode chegar ao cliente antes da deteção. O proxy e o Storage continuam a ser dependências partilhadas. Se o Storage atrasar todas as variantes, o limite de 1,2 s pode expirar antes de o Analytics devolver uma média em cache.

## Contrato de Analytics

Cada implementação consulta `GET /stats` no mesmo Storage. Divide `sum_temperature` por `measurements` e arredonda o quociente a duas casas decimais, com desempate para o par. A referência é o valor binário usado pelo Python. Por exemplo, `2.675` dá `2.67` e `1.375` dá `1.38`.

| Situação | Resultado de `GET /average` |
| --- | --- |
| Estatísticas válidas | HTTP 200 com `average_temperature`, `cached`, `cache_fallback`, `protection_mode` e `stats_age_seconds` |
| Zero leituras | HTTP 200 com média `null` |
| Estatísticas inválidas ou Storage indisponível sem cache elegível | HTTP 502 |
| Limite de pedidos excedido | HTTP 429 |

Com a proteção do Wazuh ativa, cada processo usa a sua última média válida durante 5 s. Se a atualização falhar ou estiver em curso, aceita uma média com até 10 s. As três variantes leem o mesmo ficheiro de proteção em modo de leitura no nó K3s. Cada uma tem a sua cache e o seu limite por IP. Uma troca pode, por isso, mudar o saldo disponível. Os clientes atrás do mesmo proxy partilham esse limite. A proteção só aceita autorizações de duração máxima de 60 s.

O proxy gera `X-Request-ID` e devolve `X-MTD-Backend` com o nome do destino. As três implementações identificam-se em `X-Analytics-Implementation` nas respostas a `/average`. O proxy aceita a ausência desse cabeçalho no Flask por compatibilidade.

### Réplica e leitura do Storage

1. A Downward API do K3s fornece `metadata.name` e `metadata.uid` ao processo de Analytics. Cada resposta inclui `X-Analytics-Pod` e `X-Analytics-Pod-UID`, mesmo quando a réplica rejeita o pedido com HTTP 429. No Compose usa-se o nome do contentor, sem UID do Kubernetes.
2. Numa leitura de `/stats`, a variante envia o ID e o nome do pod. O Storage escreve uma linha JSON em stdout com hora UTC, ID, pod de origem, pod do Storage e estado HTTP. As sondas sem ID ficam fora destes eventos. Uma leitura bem-sucedida devolve `X-Storage-Request-ID` e `X-Storage-Pod`.
3. A variante e o proxy conferem o ID. O proxy retira os cabeçalhos internos da resposta ao cliente e guarda os dados no registo do pedido e no histórico de `/mtd`. A cache não reutiliza confirmações de leituras anteriores. Se houver uma segunda tentativa, o ID mantém-se e o painel identifica a réplica da resposta final. Uma tentativa anterior também pode ter chegado ao Storage.
4. No [Grafana](../monitoring/README.md#grafana-no-ubuntu), `ID matched` indica a confirmação devolvida pelo Storage através do Analytics. O painel não consulta ficheiros de log. A identificação é comunicada pela aplicação e o digest vem da configuração da rota assinada. A [verificação no K3s](../evaluation/publication.md#correlação-por-réplica) comparou ambos com os dados do cluster.

## Identificação de um incidente

Usamos os nomes existentes no Incus e no K3s. No [ensaio de HTTP 429](../evaluation/publication.md#entrega-e-resolução-no-alertmanager), o Prometheus indicou a variante Rust e o alvo `k3s-master.incus:30503`. Esse endereço é a entrada do proxy. Para localizar a execução, cruzámos a hora UTC e o campo `backend` do alerta com os registos do proxy e consultámos o K3s.

| O que identificar | Exemplo observado em 29 de dezembro | Onde confirmar |
| --- | --- | --- |
| Local | Laboratório local, um anfitrião Ubuntu com Incus | Ambiente onde corre o cluster |
| Máquina lógica | `k3s-node1` | `spec.nodeName` do pod |
| Serviço | `analytics/rust-b5442d036e1a` | Namespace e Service indicados pelo campo `target` do proxy |
| Instância | `rust-b5442d036e1a-85f9548d9f-84q6k` | Nome e UID do pod no EndpointSlice |
| Versão | `rust@sha256:b5442d036e1a…` | Comparar o digest completo de `backend_image_id` com `status.containerStatuses[].imageID` |
| Pedido | `d15115a027d14af98f35544530dd6e3f` | `X-Request-ID` na resposta e `request_id` no JSON do proxy |

O cliente valida a média, o proxy escolhe o destino, a variante calcula a média e o Storage fornece as estatísticas. O Prometheus agrega medições por variante. Um alerta pode abranger vários pedidos e não contém os seus IDs. Para investigar outra ocorrência, consultar os [registos do proxy](../infra/incus/README.md#2-ver-um-pedido) e substituir o nome do serviço nos comandos seguintes.

```bash
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n analytics get endpointslices \
  -l kubernetes.io/service-name=rust-b5442d036e1a \
  -o 'custom-columns=NODE:.endpoints[*].nodeName,POD:.endpoints[*].targetRef.name,UID:.endpoints[*].targetRef.uid'
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n analytics get pods \
  -l release=rust-b5442d036e1a \
  -o 'custom-columns=POD:.metadata.name,UID:.metadata.uid,IMAGE:.status.containerStatuses[*].imageID'
```

O EndpointSlice descreve o estado no momento da consulta. Para identificar a réplica de um pedido anterior, usar `analytics_pod` e `analytics_pod_uid` no JSON do proxy. Um pod recriado tem outro UID.

## Atualizações verificadas

A [cadeia de fornecimento](../supply-chain/README.md) protege o único proxy em serviço. O nome interno `analytics` no namespace `core` é um alias DNS para `mtd.proxy.svc.cluster.local`. A porta externa `30503` pertence ao mesmo Service. O Grafana consulta `/mtd` e o Prometheus recolhe `/metrics` nessa porta. A API do K3s consulta o Policy Controller no nó `k3s-security` durante a admissão. A chave de Analytics autoriza as três implementações e a de infraestrutura autoriza o proxy. O namespace original `core` fica fora destas políticas.

Após a admissão, o processo de publicação compara duas respostas sem cache com leituras estáveis do Storage. Cada versão de Analytics validada recebe um serviço interno. Cada configuração do proxy aponta para as versões aprovadas. Durante uma atualização, a candidata arranca em paralelo com o proxy em serviço. Só depois de validar o proxy é que a publicação muda o seletor de `proxy/mtd`. Os pedidos HTTP normais não passam pelo Cosign.

[Operar o laboratório](../infra/incus/README.md) · [Trabalho por fazer](../TODO.md)
