# Percurso de uma consulta de temperatura

O cliente pede `GET /average`. O proxy envia o pedido a **uma** das três implementações internas de Analytics. A [configuração do K3s](../infra/incus/README.md) permite escolher a variante sem alterar o endereço do cliente.

```mermaid
flowchart LR
    Client["Cliente"] --> Entry["analytics:5003<br/>NodePort 30503"]
    Entry --> Proxy["Proxy Go"]
    Proxy --> Flask["analytics-flask · Python"]
    Proxy --> Go["analytics-go · Go"]
    Proxy --> Rust["analytics-rust · Rust"]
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
| `GET /healthz` | Consulta a variante selecionada para verificar a disponibilidade da rota. |
| `GET /livez` | Verifica apenas o processo Go. |
| `GET /metrics` | Encaminha as métricas da variante selecionada para manter os painéis e alertas existentes. |

## Contrato de Analytics

Cada implementação consulta `GET /stats` no mesmo Storage. Divide `sum_temperature` por `measurements` e arredonda o quociente a duas casas decimais, com desempate para o par. A referência é o valor binário usado pelo Python. Por exemplo, `2.675` dá `2.67` e `1.375` dá `1.38`.

| Situação | Resultado de `GET /average` |
| --- | --- |
| Estatísticas válidas | HTTP 200 com `average_temperature`, `cached`, `cache_fallback`, `protection_mode` e `stats_age_seconds` |
| Zero leituras | HTTP 200 com média `null` |
| Estatísticas inválidas ou Storage indisponível sem cache elegível | HTTP 502 |
| Limite de pedidos excedido | HTTP 429 |

Com a proteção do Wazuh ativa, cada processo usa a sua última média válida durante 5 s. Se a atualização falhar ou estiver em curso, aceita uma média com até 10 s. As três variantes leem o mesmo ficheiro de proteção em modo de leitura no nó K3s. Cada uma tem a sua cache e o seu limite por IP. Uma troca pode, por isso, mudar o saldo disponível. Os clientes atrás do mesmo proxy partilham esse limite. A proteção só aceita autorizações de duração máxima de 60 s.

O proxy gera `X-Request-ID` e devolve `X-MTD-Backend` com o nome do destino. Go e Rust também identificam a implementação no cabeçalho `X-Analytics-Implementation`. O proxy valida esse cabeçalho e aceita a sua ausência apenas no Flask original. As duas variantes novas propagam o ID ao Storage. A imagem registada no K3s é observada na instalação. O Compose regista a etiqueta. A rotação automática e a validação de assinaturas continuam pendentes.

[Operar o laboratório](../infra/incus/README.md) · [Trabalho por fazer](../TODO.md)
