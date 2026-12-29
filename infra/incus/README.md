# Operar o K3s no Ubuntu

Este guia pressupõe o laboratório já instalado. O projeto Incus chama-se `ssle-p1` e usa `ssle` para o cliente e o Storage, `ssle-analytics` para as variantes, `ssle-proxy` para o proxy e `cosign-system` para o Sigstore. Usa o nome do projeto em cada comando Incus para selecionar os contentores certos.

## 1. Confirmar o estado

```bash
incus --project ssle-p1 list
```

Arranca os serviços abaixo, indicando apenas os que estiverem parados.

```bash
incus --project ssle-p1 start oci-registry k3s-master k3s-security k3s-node1
```

Quando o K3s estiver disponível, confirma o estado dos nós, do proxy e das três variantes.

```bash
incus --project ssle-p1 exec k3s-master -- k3s kubectl get nodes
incus --project ssle-p1 exec k3s-master -- k3s kubectl get pods,svc -A | grep -E 'ssle|cosign-system'
```

Os nós permitem consultar a aplicação. A verificação completa também usa `prometheus-container`, `wazuh-container`, `dns-server-container` e `mail-container`. O arranque automático está desativado. Verifica a memória e o disco disponíveis antes de ligar o conjunto. O Wazuh tem um limite de 3 GiB de RAM e o indexador usa uma heap de 768 MiB.

## 2. Ver um pedido

Abre dois terminais no Ubuntu. No primeiro, segue os registos do proxy.

```bash
incus --project ssle-p1 exec k3s-master -- k3s kubectl -n ssle-proxy logs -f -l app=ssle-proxy --tail=5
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
| `./infra/incus/proxy random` | Usa as três variantes assinadas e varia o destino e o intervalo entre trocas (20 a 40 s). |
| `./infra/incus/proxy round-robin` | Percorre as três rotas saudáveis de 30 em 30 s. |
| `./infra/incus/proxy static` ou `./infra/incus/proxy flask` | Mantém o Flask fixo. |
| `./infra/incus/proxy go` | Seleciona a versão assinada de Go. |
| `./infra/incus/proxy rust` | Seleciona a versão assinada de Rust. |
| `./infra/incus/verificar` | Verifica o cliente, as quatro imagens, a rota, o Prometheus e o Wazuh. |
| `./infra/incus/integrar` | Atualiza o cliente e as regras de alerta. Verifica as versões assinadas. |
| `./supply-chain/release check` | Atualiza as duas tabelas no Grafana e testa as rejeições. |

O comando de seleção usa apenas as [imagens verificadas](../../supply-chain/README.md). O Service `ssle-proxy/mtd` expõe a porta `30503` e o cliente continua a usar `analytics:5003` através de DNS. A mudança de modo prepara a nova configuração antes de mover o seletor do Service. A anterior fica com zero réplicas após quatro segundos. As rotações agendadas acontecem dentro do processo, sem criar pods.

## 4. Monitorização e paragem

- [Prometheus](http://10.171.72.21:9090/targets) recolhe métricas a cada 15 s. O Alertmanager só está acessível dentro do contentor de monitorização.
- O [Wazuh](https://10.171.72.186/) usa um certificado local. Os agentes de Prometheus, DNS, correio e dos dois nós têm os IDs 001 a 005. Confirma os destinos das respostas automáticas se voltares a registar agentes.
- Para desligar só a aplicação, para primeiro o nó de trabalho e depois o nó principal. Os volumes permanecem no disco.

```bash
incus --project ssle-p1 stop k3s-node1 --timeout 150
incus --project ssle-p1 stop k3s-security --timeout 150
incus --project ssle-p1 stop k3s-master --timeout 150
incus --project ssle-p1 stop oci-registry --timeout 150
```
