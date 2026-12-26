# SSLE · Projeto 2 | Monitorização de temperaturas

O cliente pede `GET /average` ao [proxy em Go](apps/proxy/main.go). O proxy encaminha o pedido para uma implementação de Analytics. Flask, Go e Rust calculam a média a partir do mesmo Storage. A seleção é manual.

```text
                          ┌─ Flask ─┐
Cliente ──→ Proxy Go ─────┼─ Go ────┼──→ Storage ←── Ingestion ←── Sensor
                          └─ Rust ──┘       │
                                          SQLite
```

[Arquitetura](docs/architecture.md) · [K3s e Incus](infra/incus/README.md) · [Monitorização](monitoring/README.md) · [Tarefas](TODO.md)

## Ver o proxy do laboratório

No Ubuntu, consulta a [média no K3s](http://10.171.72.74:30503/average) ou usa o terminal para ver também os cabeçalhos.

```bash
curl -i --noproxy '*' http://10.171.72.74:30503/average
```

`X-MTD-Backend` identifica a variante. Procura o valor de `X-Request-ID` nos registos para saber que imagem estava configurada, o estado HTTP e a duração desse pedido.

```bash
incus --project ssle-p1 exec k3s-master -- k3s kubectl -n ssle logs -f deployment/mtd-proxy --tail=5
```

Para mudar a variante, usa **um** destes comandos na raiz do projeto. O endereço do cliente mantém-se. Se a atualização substituir o pod, volta a abrir os registos.

```bash
./infra/incus/proxy flask
./infra/incus/proxy go
./infra/incus/proxy rust
```

## Executar localmente com Docker Compose

O Compose usa a porta 5003 no Ubuntu e uma base de dados própria. O sensor acrescenta leituras, por isso a média pode diferir da do K3s. Executa os comandos na raiz de `proj2`.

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

### Escolher Go ou Rust no Compose

Em Linux x86-64, instala o alvo musl do Rust uma vez. Compila as duas imagens e escolhe `rust`, `go` ou `flask` na variável `ANALYTICS_BACKEND`.

```bash
rustup target add x86_64-unknown-linux-musl
./apps/analytics/build.sh
ANALYTICS_BACKEND=rust docker compose -f compose.yaml -f infra/compose/variants.yaml up -d --wait proxy sensor
curl -i http://127.0.0.1:5003/average
```

A mudança recria o único proxy local e pode interromper pedidos brevemente. Para desligar todas as variantes, usa `docker compose -f compose.yaml -f infra/compose/variants.yaml down`.

## Onde alterar o código

```text
proj2/
├── apps/
│   ├── proxy/             Proxy HTTP em Go
│   ├── analytics/         Cálculo da média
│   │   ├── flask/
│   │   ├── go/
│   │   └── rust/
│   └── pipeline/          Sensor, Ingestion e Storage
├── infra/
│   ├── compose/           Variantes locais
│   ├── incus/             Operações no laboratório do Ubuntu
│   └── k8s/               Modelos dos manifestos Kubernetes
├── monitoring/            Cliente, exporters, alertas e configuração
├── docs/                  Diagrama e contrato HTTP
├── compose.yaml           Ambiente local
├── lab                    Atalho opcional para o Incus
└── TODO.md                Plano de trabalho
```

O projeto dá continuidade aos serviços do [projeto 1](https://github.com/tiagofrns/containerized-threat-monitoring). A rotação automática e a verificação de assinaturas com Cosign continuam pendentes.

## Utilização de IA

O Codex apoiou a adaptação dos serviços, a configuração do laboratório, o desenvolvimento do proxy e das variantes Go e Rust, as medições, a organização do código e a documentação.
