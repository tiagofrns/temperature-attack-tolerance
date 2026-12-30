# Monitorização de temperaturas

O cliente pede `GET /average` ao [proxy em Go](apps/proxy/main.go). O proxy encaminha o pedido para uma implementação de Analytics. Flask, Go e Rust calculam a média a partir do mesmo Storage. O proxy pode manter uma variante fixa ou rodar entre as variantes saudáveis.

```text
                          ┌─ Flask ─┐
Cliente ──→ Proxy Go ─────┼─ Go ────┼──→ Storage ←── Ingestion ←── Sensor
                          └─ Rust ──┘       │
                                          SQLite
```

[Arquitetura](docs/architecture.md) · [K3s e Incus](infra/incus/README.md) · [Monitorização](monitoring/README.md) · [Desempenho](evaluation/README.md) · [Tarefas](TODO.md)

## Acompanhar os pedidos no Grafana

Com o proxy do K3s ativo, executa `./monitoring/grafana/start` e abre o [diagrama em direto](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light). Em **Requests**, seleciona uma linha com **Check** igual a **Pass** para comparar as médias esperada e observada nesse pedido. O topo continua a mostrar a imagem ativa. Em **Rotations** consulta a hora e o motivo de cada troca. Os gráficos mostram a rota, a latência, as temperaturas, os pedidos/s, os erros, a CPU e a RAM. [Funcionamento e limites](monitoring/README.md#grafana-no-ubuntu).

## Verificar as atualizações

Executa `./supply-chain/release check` e abre **Supply chain** no Grafana. **Deployed images** mostra as quatro imagens à data da última verificação. Em **Security tests**, uma rejeição pelo motivo esperado dá `Passed`. Para atualizar só as imagens em execução, usa `./supply-chain/release verify`. O cliente, o diagrama e o Prometheus usam o mesmo [proxy assinado](http://10.171.72.74:30503/average).

Para publicar uma alteração, usa `./supply-chain/release go`. Podes trocar `go` por `flask`, `rust` ou `proxy`. [Como funciona a aprovação](supply-chain/README.md).

## Consultar os alertas

No [Wazuh](https://10.171.72.186/), filtra por `rule.groups:incidents` para investigar falhas, `rule.groups:security_tests` para rever os testes ou `rule.groups:operations` para ver ativações e rotações. [Regras e níveis de alerta](monitoring/README.md#alertas-no-wazuh).

## Ver o proxy do laboratório

No Ubuntu, consulta a [média no K3s](http://10.171.72.74:30503/average) ou usa o terminal para ver também os cabeçalhos.

```bash
curl -i --noproxy '*' http://10.171.72.74:30503/average
```

`X-MTD-Mode` indica o modo e `X-MTD-Backend` identifica a variante. Procura o valor de `X-Request-ID` nos registos para saber que imagem estava configurada, o estado HTTP e a duração desse pedido.

```bash
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n proxy logs -f -l app=proxy --tail=5
```

### Selecionar o modo no K3s

| Comando na raiz do repositório | Comportamento |
| --- | --- |
| `./infra/incus/proxy random` | Escolhe outra variante saudável ao fim de 20 a 40 segundos. |
| `./infra/incus/proxy round-robin` | Percorre Flask → Go → Rust a cada 30 segundos, saltando as indisponíveis. |
| `./infra/incus/proxy static` | Mantém o Flask fixo. Também podes usar `flask`, `go` ou `rust` como argumento para fixar a variante. |

A mudança de modo pode substituir o pod do proxy. As rotações dentro de cada modo automático são feitas em memória. Os registos `route_change` indicam a origem, o destino e o motivo da troca. Para acompanhar sem consumir o limite de consultas de temperatura, executa o comando seguinte.

```bash
watch -n 2 "curl -fsS --noproxy '*' http://10.171.72.74:30503/metrics | grep '^mtd_'"
```

O modo `static` espera pela recuperação da mesma variante. Em `random` e `round-robin`, a falha da variante ativa desencadeia uma troca antecipada, se houver alternativa. Consulta a [política de recuperação](docs/architecture.md).

## Executar localmente com Docker Compose

O Compose usa a porta 5003 no Ubuntu e uma base de dados própria. O sensor acrescenta leituras, por isso a média pode diferir da do K3s. Executa os comandos na raiz do repositório.

**Na primeira utilização ou após alterar o código**, constrói as imagens com Docker e Go 1.22 ou superior.

```bash
docker compose build storage
./apps/proxy/build.sh
```

**Para arrancar a aplicação**, inicia o proxy e o sensor. O Compose arranca também Flask, Ingestion e Storage.

```bash
docker compose up -d --wait proxy sensor
curl -i http://127.0.0.1:5003/average
docker compose logs -f --tail=5 proxy
```

O primeiro pedido pode devolver `null` até entrar uma leitura. Usa outro terminal para fazer novos pedidos. `Ctrl+C` termina a visualização dos registos. `docker compose down` desliga o ambiente e mantém os dados.

**Para incluir a monitorização**, usa `docker compose up -d --wait`. Consulta [Prometheus](http://127.0.0.1:9090/targets) e [Alertmanager](http://127.0.0.1:9093/). O Wazuh pertence ao laboratório Incus.

### Ativar a rotação no Compose

Em Linux x86-64, instala o alvo musl do Rust uma vez. Compila as imagens como indicado acima e acrescenta as duas variantes nativas.

```bash
rustup target add x86_64-unknown-linux-musl
./apps/analytics/build.sh
MTD_MODE=random docker compose -f compose.yaml -f infra/compose/variants.yaml up -d --wait proxy sensor
curl -i http://127.0.0.1:5003/average
```

Com este ficheiro de variantes, `MTD_MODE` aceita `random`, `round-robin` e `static`. Para fixar o Rust, por exemplo, substitui `MTD_MODE=random` por `MTD_MODE=static ANALYTICS_BACKEND=rust`. O Compose simples mantém apenas o Flask.

A mudança de modo recria o único proxy local e pode interromper pedidos brevemente. Para desligar todas as variantes, usa `docker compose -f compose.yaml -f infra/compose/variants.yaml down`.

## Onde alterar o código

```text
temperature-attack-tolerance/
├── apps/
│   ├── proxy/             Proxy HTTP em Go
│   ├── analytics/         Cálculo da média
│   │   ├── flask/
│   │   ├── go/
│   │   └── rust/
│   └── pipeline/          Sensor, Ingestion e Storage
├── infra/
│   ├── compose/           Variantes locais
│   └── incus/             Operações no laboratório do Ubuntu
├── supply-chain/          Assinatura, admissão e publicação no K3s
├── monitoring/            Cliente, exporters, alertas e configuração
├── docs/                  Diagrama e contrato HTTP
├── evaluation/            Resultados de desempenho e rotações
├── compose.yaml           Ambiente local
├── lab                    Atalho opcional para o Incus
└── TODO.md                Plano de trabalho
```

A plataforma reutiliza os serviços do [Containerized Threat Monitoring](https://github.com/tiagofrns/containerized-threat-monitoring).

## Utilização de IA

O Codex apoiou a adaptação dos serviços, a configuração do laboratório, o desenvolvimento do proxy e das variantes Go e Rust, as medições, a organização do código e a documentação.
