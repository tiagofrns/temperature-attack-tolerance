# Operar o K3s no Ubuntu

Este guia pressupõe o laboratório já instalado. O projeto Incus chama-se `ssle-p1` e o namespace do Kubernetes é `ssle`. Usa o nome do projeto em cada comando Incus para selecionar os contentores certos.

## 1. Confirmar o estado

```bash
incus --project ssle-p1 list
```

Se os dois nós estiverem parados, arranca-os. Se só um estiver parado, indica apenas o nome desse nó.

```bash
incus --project ssle-p1 start k3s-master k3s-node1
```

Quando o K3s estiver disponível, confirma o estado dos nós, do proxy e das três variantes.

```bash
incus --project ssle-p1 exec k3s-master -- k3s kubectl get nodes
incus --project ssle-p1 exec k3s-master -- k3s kubectl -n ssle get pods,svc
```

Os nós permitem consultar a aplicação. A verificação completa também usa `prometheus-container`, `wazuh-container`, `dns-server-container` e `mail-container`. O arranque automático está desativado. Verifica a memória e o disco disponíveis antes de ligar o conjunto. O Wazuh tem um limite de 3 GiB de RAM e o indexador usa uma heap de 768 MiB.

## 2. Ver um pedido

Abre dois terminais no Ubuntu. No primeiro, segue os registos do proxy.

```bash
incus --project ssle-p1 exec k3s-master -- k3s kubectl -n ssle logs -f deployment/mtd-proxy --tail=5
```

No segundo, faz o pedido.

```bash
curl -i --noproxy '*' http://10.171.72.74:30503/average
```

| O que queres ver | Onde procurar |
| --- | --- |
| Variante selecionada | Cabeçalho `X-MTD-Backend` e campo `backend` no JSON |
| Um pedido entre os das sondas | Cabeçalho `X-Request-ID` e campo `request_id` |
| Destino interno e imagem configurada | `target`, `backend_image` e `backend_image_id` |
| Estado HTTP e duração em milissegundos | `status` e `duration_ms` |

O ID da imagem é recolhido durante a instalação. O proxy regista as consultas a `/average` e os erros do destino. Uma verificação de saúde bem-sucedida não produz uma linha de pedido. O sensor está com zero réplicas para conservar as três leituras no volume SQLite. A média é de 25,42 °C enquanto esses dados não mudarem.

## 3. Selecionar o modo ou a variante

Na raiz de `proj2`, escolhe uma operação.

| Comando | Resultado |
| --- | --- |
| `./infra/incus/proxy random` | Instala as três rotas e varia o destino e o intervalo entre trocas (20 a 40 s). |
| `./infra/incus/proxy round-robin` | Percorre as três rotas saudáveis de 30 em 30 s. |
| `./infra/incus/proxy static` ou `./infra/incus/proxy flask` | Mantém o Flask fixo. |
| `./infra/incus/proxy go` | Compila o Analytics em Go e seleciona-o no proxy. |
| `./infra/incus/proxy rust` | Compila o Analytics em Rust e seleciona-o no proxy. |
| `./infra/incus/proxy direto` | Encaminha diretamente para o Flask e reduz o proxy a zero réplicas. |
| `./infra/incus/verificar` | Verifica o código instalado, a rota, o cliente, o Prometheus e o Wazuh. |
| `./infra/incus/integrar` | Atualiza Flask, cliente, regras de alerta e proxy. Volta a selecionar o Flask. |

O comando de seleção usa Docker, Go e os [manifestos do K3s](../k8s/). Para Rust e para os modos automáticos, executa primeiro `rustup target add x86_64-unknown-linux-musl` no Ubuntu x86-64. O primeiro build obtém as dependências fixadas em `Cargo.lock`. Os ficheiros YAML contêm campos que o comando preenche com a imagem instalada e as definições do laboratório.

As trocas por temporizador ou por falha ocorrem dentro do proxy. Durante uma atualização do deployment, as réplicas novas têm de permanecer prontas durante cinco segundos. As antigas continuam a servir durante quatro segundos antes da paragem. Se o pod mudar, volta a abrir o comando de registos.

## 4. Monitorização e paragem

- [Prometheus](http://10.171.72.21:9090/targets) recolhe métricas a cada 15 s. O Alertmanager só está acessível dentro do contentor de monitorização.
- O [Wazuh](https://10.171.72.186/) usa um certificado local. Os agentes de Prometheus, DNS, correio e dos dois nós têm os IDs 001 a 005. Confirma os destinos das respostas automáticas se voltares a registar agentes.
- Para desligar só a aplicação, para primeiro o nó de trabalho e depois o nó principal. Os volumes permanecem no disco.

```bash
incus --project ssle-p1 stop k3s-node1 --timeout 150
incus --project ssle-p1 stop k3s-master --timeout 150
```
