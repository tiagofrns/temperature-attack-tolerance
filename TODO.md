# Plano de trabalho

**Entrega normal até 31 de dezembro de 2026** · Relatório 50% · Demonstração e repositórios 50% · Integração com a plataforma de monitorização original até +3 valores.

**Objetivo da demonstração.** Um cliente consulta `GET /average` enquanto o sistema muda de implementação. Uma versão falha, outra é rejeitada por falta de uma assinatura válida e o cliente continua a receber a média correta. No Grafana vê-se que imagem respondeu a cada pedido e porquê.

O enunciado local `docs/requirements.pdf` (slides 2, 3 e 5 a 11) pede duas falhas, validação prática, avaliação da eficácia e da escalabilidade, relatório e vídeo. As tecnologias, as datas intermédias e o plano de ensaios abaixo são escolhas do grupo.

## Estado em 30 de dezembro

| Área | Já funciona | Próximo passo |
| --- | --- | --- |
| MTD | [Zero perdas nos modos automáticos após a correção](evaluation/failover.md) em 4 800 pedidos no Compose. Proxy assinado `5a34ce4bcd68` ativo no K3s em `random` | Avaliar a quota partilhada pelo cliente e pelas verificações |
| Cadeia de fornecimento | [Publicação, rollback e falha simultânea do Sigstore e do Flask](evaluation/publication.md) validados no K3s | Incluir os resultados e os limites dos ensaios no relatório |
| Monitorização | [Alertmanager](evaluation/publication.md#entrega-e-resolução-no-alertmanager), Wazuh, [correlação de 48 pedidos com seis réplicas](evaluation/publication.md#correlação-por-réplica) e [validação por pedido](monitoring/README.md#validação-por-pedido) no Grafana | Vigiar o espaço em disco |
| Desempenho | [Seis percursos](evaluation/README.md) e [comparação de random e round-robin](evaluation/scaling-random.md) no K3s | Explicar o ganho de latência e o custo de memória no relatório |

**Próximo passo.** Consolidar os resultados no relatório e preparar a demonstração. Distinguir a continuidade do serviço, a reposição da admissão e a recuperação da variante.

[Arranque e registos](README.md) · [Percurso do pedido](docs/architecture.md) · [Comandos do K3s](infra/incus/README.md)

## 0. Ponto de partida · 25 e 26 dez.

- [x] Recuperar Sensor, Ingestion, Storage/SQLite e Analytics/Flask do [Containerized Threat Monitoring](https://github.com/tiagofrns/containerized-threat-monitoring) em [Docker Compose](compose.yaml), sem depender da VM Debian.
- [x] Recuperar Prometheus, Alertmanager, cliente, sondas de disponibilidade e métricas de CPU e memória por contentor.
- [x] Integrar o [laboratório Incus](infra/incus/README.md) na plataforma. Manter o volume SQLite, o cluster K3s, o Prometheus, o Alertmanager e o Wazuh com cinco agentes.
- [x] Executar o Analytics e o cliente da plataforma no cluster recuperado. Confirmar com `./infra/incus/verificar` a média de **25,42 °C** das três medições recuperadas, os oito alvos e as quatro regras adicionais do cliente.
- [x] Tornar o limite de pedidos configurável e distinguir médias erradas, erros HTTP e verificações inconclusivas.
- [x] Agrupar o código em [aplicações](apps/), [infraestrutura](infra/), [monitorização](monitoring/) e [documentação](docs/). Retirar do repositório os testes, as demonstrações antigas e os ficheiros de recuperação.
- [x] Documentar e validar a execução sem `./lab`. No Compose, arrancar com `docker compose up -d --wait proxy sensor` e acompanhar os pedidos com `docker compose logs -f proxy`.
- [ ] Confirmar a hora e o canal de entrega e apurar o saldo das 168 horas partilhadas entre os dois trabalhos.

## 1. Medir a aplicação atual · 26 dez.

- [x] Recuperar a criação de índices no Wazuh em 29 de dezembro. Após limpar caches e uma versão obsoleta de uma extensão, o espaço disponível passou de 18,5 para 21,7 GiB no fim das verificações. Repor `cluster.blocks.create_index` no valor predefinido (`false`) após sair do limite de 90%. Manter os limites de 85%, 90% e 95%, os alertas e o catálogo de CVEs.
- [x] Criar um índice temporário, gravar e reler um documento e remover o índice. Confirmar 27 partições primárias ativas e zero por atribuir. A [verificação do indexador](infra/incus/bin/index-health) passa a falhar se a criação ou a escrita estiver bloqueada, mesmo com o estado `green`.
- [ ] Vigiar a margem antes da gravação do vídeo. O indexador ainda indicava 89% de ocupação, com cerca de 1,8 GiB até ao limite de 90%. Confirmar separadamente a atualização do catálogo de CVEs após os erros de resolução DNS registados pelo gestor.

- [x] Instalar o [Grafana local](monitoring/README.md#grafana-no-ubuntu) com as fontes Prometheus e Infinity e o painel de pedidos configurados por ficheiros.
- [ ] Avaliar Loki e Alloy para histórico persistente após resolver a limitação de disco. Definir retenção e medir espaço ocupado.
- [x] Ligar o Prometheus do Incus ao painel. Mostrar a variante ativa por recolha e a latência do cliente (média e p95 estimado em janelas de 1 minuto).
- [x] Mostrar as médias esperada e observada, pedidos/s, erros HTTP e falhas do cliente no Grafana. Confirmar nos [gráficos do Prometheus](monitoring/README.md#gráficos-do-prometheus) a CPU em millicores e a RAM em MiB do proxy, Analytics, Storage e cliente.
- [x] [Identificar local, máquina, serviço, instância e versão](docs/architecture.md#identificação-de-um-incidente) com os nomes existentes. Documentar as responsabilidades e localizar o serviço associado ao HTTP 429 do Rust no K3s.
- [x] Medir A antes de introduzir o proxy. Guardar os dados de desempenho no arquivo da cadeira.

## 2. Falha 1 · Indisponibilidade de uma implementação · 26 e 27 dez.

**Mecanismo escolhido:** Moving Target Defense (MTD) com diversificação, rotação e retirada de instâncias que falhem as verificações de saúde.

- [x] Definir o [contrato de `/average`](docs/architecture.md) a partir do [Flask atual](apps/analytics/flask/analytics.py). Fixar campos JSON, arredondamento, ausência de medições, erros de Storage e comportamento do limite de pedidos.
- [x] Criar imagens separadas para Flask, Go e Rust. Executar os mesmos testes de contrato nas três, incluindo casos de arredondamento e respostas inválidas.
- [x] Manter o endereço do cliente no [proxy Go](apps/proxy/) e confirmar o destino através de `X-MTD-Backend` em Compose e K3s.
- [x] Isolar os ensaios de desempenho com `ANALYTICS_RATE_LIMIT_ENABLED=false`. Confirmar o valor zero nas métricas das variantes de teste. Manter o limite de 5 pedidos/s por IP e por processo no laboratório.
- [ ] Avaliar se a quota deve acompanhar o cliente durante a rotação. Atualmente, os pedidos que passam pelo mesmo proxy partilham a quota da variante ativa.
- [x] Selecionar manualmente as variantes com `./infra/incus/proxy flask`, `./infra/incus/proxy go` e `./infra/incus/proxy rust`.
- [x] Implementar os [três modos](apps/proxy/rotation.go). `static` fixa uma variante, `round-robin` percorre Flask → Go → Rust a cada 30 s e `random` escolhe outra variante saudável a cada 20 a 40 s. A troca ocorre dentro do processo Go.
- [x] Registar as mudanças com origem, destino e motivo. Consultar `X-MTD-Mode` e `X-MTD-Backend` na resposta. Usar `./infra/incus/proxy random` no laboratório e `./infra/incus/proxy round-robin` para uma demonstração de ordem previsível.
- [x] Configurar as sondas de prontidão no [processo de publicação](supply-chain/src/deploy.py). Exigir 3 s de prontidão no Deployment, validar duas médias e esperar 4 s após a mudança de destino antes de parar o proxy anterior.
- [x] Implementar [sondas de saúde](apps/proxy/health.go) a cada 2 s e validar a média contra o Storage antes da admissão e periodicamente em serviço. Exigir dois sucessos consecutivos para a entrada ou readmissão.
- [x] Preservar os pedidos em curso. Perante falha, permitir uma nova tentativa de leitura noutra variante elegível. Respeitar HTTP 429. Devolver HTTP 503 quando não há destino saudável e continuar a procurar uma variante recuperada.
- [x] Confirmar no Compose a troca automática de Flask para Go ao parar o Flask e a readmissão após o regresso. Parar todas as variantes, observar HTTP 503 e confirmar a recuperação quando uma voltou. Em `static`, confirmar que o proxy esperou pela variante fixa.
- [x] Validar com respostas simuladas a deteção de uma média incorreta, a preservação de pedidos em curso e do limite HTTP 429. A verificação concorrente com o detetor de corridas do Go passou.
- [x] Comparar os três modos sob carga. Registar [a variante que falhou, o novo destino e os tempos por ensaio](evaluation/failover.csv). Separar a recuperação do serviço da readmissão da variante.

**Resultado.** Os modos automáticos evitaram perdas nas paragens abruptas. Nas suspensões, as perdas passaram de 281 para zero após limitar a duração de cada tentativa. O modo fixo continuou dependente do regresso do Flask. [Resultados e método](evaluation/failover.md).

## 3. Falha 2 · Atualização não autorizada · 27 a 29 dez.

Na raiz do repositório, usar `./supply-chain/release check` para repetir os cinco cenários. Para atualizar uma variante, basta `./supply-chain/release go`. [Guia de utilização](supply-chain/README.md).

- [x] **Preparação.** Ligar o laboratório existente e separar a construção, o registry privado, a assinatura e o controlador Sigstore. Os servidores de construção e assinatura ficam desligados entre operações.
- [x] **Admissão.** Limitar a política a `analytics` e `proxy`, cada um com a sua chave pública e os seus repositórios. Verificar a assinatura antes da instalação e a média antes de ligar o serviço.
- [x] **SC-01.** Admitir as quatro imagens aprovadas. Confirmar no K3s que Flask, Go, Rust e o proxy executam as versões assinadas. O proxy assinado serve a porta `30503` em `random`.
- [x] **SC-02 a SC-04.** Confirmar em dry-run no servidor que o webhook recusa a imagem sem assinatura, a chave desconhecida e o proxy assinado com a chave de Analytics.
- [x] **SC-05.** Observar 95 °C numa imagem com assinatura válida quando o Storage indica 25,42 °C. Recusar a promoção e reduzir a zero as réplicas de teste. A candidata nunca teve um Service.
- [x] **Ensaio anterior à migração, 27 dez.** Durante 46,3 s com os quatro controlos negativos, observar 36/36 respostas corretas na porta original e 36/36 na porta protegida. Todas devolveram HTTP 200 e 25,42 °C. A amostra cobre baixa carga. Registos locais em `supply-chain/.local/continuity.jsonl`.
- [x] **Monitorização.** Separar no Grafana as quatro imagens em execução dos quatro testes. O Prometheus recebe o resultado de cada verificação.
- [x] **Rota única, 29 dez.** O cliente e as sondas usam o nome DNS `analytics`, que aponta para `mtd.proxy.svc.cluster.local`. O Grafana e o Prometheus usam o mesmo proxy na porta `30503`. Confirmar a porta `30513` fechada e zero réplicas do proxy antigo e das três variantes antigas.
- [x] **Rotação com imagens assinadas.** Testar Go fixo, `round-robin` e regresso a `random`. Observar 50/50 respostas HTTP 200 com 25,42 °C a baixa carga. O ensaio verificou a seleção dos modos. A duração em `round-robin` foi inferior a uma volta completa.
- [x] **Continuidade na rota única.** A 29 de dezembro, durante a verificação das imagens e os quatro controlos negativos, os 13 pedidos de acompanhamento devolveram HTTP 200 e 25,42 °C pelo Rust. O Prometheus confirmou os oito alvos disponíveis e nenhum alerta ativo no final.
- [x] **Resultados positivos.** Atualizar a hora e o resultado por imagem em `./supply-chain/release verify`. Repetir também os testes negativos em `./supply-chain/release check` e só aceitar a rejeição pelo motivo previsto.
- [x] **Publicação e rollback.** Assinar o proxy corrigido `fe84c6be5b10` com Cosign, ativá-lo no K3s e repor `12bb7224e07e`. Confirmar no fim uma única réplica ativa na porta `30503` em `random`, quatro imagens verificadas e oito alvos disponíveis no Prometheus.
- [x] **[Indisponibilidade do Sigstore](evaluation/publication.md#indisponibilidade-do-sigstore).** O K3s aceitou o mesmo Deployment assinado antes e depois da falha. Bloqueou três criações durante a paragem e 43 enquanto o verificador arrancava. A primeira criação aceite ocorreu 21,821 s após o pedido de reposição. O teste não alterou a rota do proxy em serviço.
- [x] Repor a réplica do verificador e remover o Deployment de teste. Confirmar as quatro assinaturas e a rejeição do proxy assinado pela autoridade errada em dry-run.
- [x] **[Falha simultânea do Sigstore e do Flask](evaluation/publication.md#falha-simultânea-do-sigstore-e-do-flask).** Confirmar que o ReplicaSet não conseguiu criar o substituto sem o verificador. O K3s repôs a mesma imagem assinada após a recuperação do Sigstore. Os pods do proxy, Go e Rust não reiniciaram.

### Wazuh e organização do laboratório

- [x] Usar `core` para os serviços de base, `analytics` para Flask, Go e Rust e `proxy` para o único proxy MTD. Confirmar a integridade da cópia SQLite e manter as portas existentes.
- [x] Distinguir [operações, testes e incidentes](monitoring/README.md#alertas-no-wazuh). Uma rejeição esperada durante um teste fica no nível 3. Uma falha do teste fica no nível 5.
- [x] Validar 16 casos no `wazuh-logtest` e cinco transições do proxy em isolamento. Confirmar os níveis 8 para perda de uma variante, 10 para ausência de assinatura, 12 para assinatura não autorizada ou média errada e 14 para ausência de destino elegível.
- [x] Confirmar no índice do Wazuh quatro ativações (`100304`), rotações reais (`100311`) e quatro rejeições esperadas por execução de `release check` (`100301`). Verificar no Grafana quatro linhas `Running` e quatro testes `Passed`.
- [x] Cruzar os eventos de falha e reposição do Docker com as transições do proxy sob carga. Validar em `wazuh-logtest` 12 comutações (nível 8), seis indisponibilidades (nível 14) e 18 readmissões (nível 5).
- [x] Confirmar no índice do Wazuh a [falha e recuperação do Go no K3s](evaluation/failover.md#alertas-reais-no-wazuh). O agente `k3s-node1` registou a mudança para Flask (`100313`, nível 8) e a readmissão do Go (`100312`, nível 5) com 12,621 s entre os eventos do proxy. Os 20 pedidos observados devolveram HTTP 200, incluindo uma segunda tentativa no Flask.

## 4. Grafana · Percurso real do pedido · 30 dez.

- [x] Gerar `X-Request-ID` no proxy, enviá-lo à variante selecionada e devolvê-lo ao cliente. Cruzar o ID da resposta com o destino, a imagem configurada, o estado HTTP e a duração no registo JSON.
- [x] Propagar o ID do Analytics até ao Storage nas variantes [Go](apps/analytics/go/main.go) e [Rust](apps/analytics/rust/src/main.rs).
- [x] Expor `mtd_mode`, `mtd_backend_active`, `mtd_backend_healthy` e `mtd_route_changes_total` no [Prometheus](monitoring/README.md). Confirmar a recolha no K3s.
- [x] Propagar `X-Request-ID` do [Flask](apps/analytics/flask/analytics.py) até ao Storage. [Teste de ponta a ponta em Docker](evaluation/publication.md#propagação-do-id-no-flask) e primeira publicação no K3s com Flask `4ab3ddfbfcd7`.
- [x] Identificar a réplica da resposta final pelo nome e UID do pod, recebidos via Downward API. [Comparar os 48 pedidos com os seis pods e respetivos digests](evaluation/publication.md#correlação-por-réplica) no K3s.
- [x] Mostrar em **Requests** o ID do pedido, a réplica e a confirmação do Storage. Selecionar uma linha no Grafana e conferir o UID e o digest completos com o K3s.
- [x] Associar a validação do cliente `03b9592c30cf` pelo `X-Request-ID` completo. Em 30 de dezembro, 44/44 validações coincidiram com os registos do proxy e do Storage (12 Flask, 13 Go e 19 Rust). As duas médias foram 25,42 °C. Confirmar no Grafana um pedido validado e um manual sem validação.
- [ ] Enviar os eventos JSON para Loki através do Alloy. Guardar IDs de pedido e digests nos campos dos eventos. Usar etiquetas com poucos valores, como serviço, implementação e ambiente.
- [x] Mostrar no [Grafana](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light) o percurso do último pedido e a imagem da rota ativa. Usar Business Text e SVG com atualização de 2 s. Indicar cache segundo a resposta do Analytics.
- [x] Selecionar pedidos individuais e consultar a imagem configurada, o estado HTTP, a duração, a média e as últimas rotações. Manter 180 pedidos e 24 mudanças em memória.
- [x] Comparar 180 pedidos do painel com o JSON do proxy, incluindo transições entre variantes. Conferir os três IDs de imagem com os pods do K3s.
- [x] Medir o tempo desde a falha até à mudança de rota e à primeira resposta correta sob carga no Compose.
- [x] Guardar o ID e os pods de origem e destino nos [registos JSON do Storage](infra/incus/README.md#2-ver-um-pedido). Confirmar 48 leituras para 48 pedidos no K3s e verificar em Docker que a cache e o HTTP 429 não reutilizam a confirmação.
- [x] **Supply chain.** Validar no navegador **Deployed images** com quatro imagens verificadas e **Security tests** com quatro resultados `Passed`. A coluna `Observed` mostra `Rejected` quando a defesa bloqueou a candidata. A hora pertence à última verificação de cada linha.
- [x] [Confirmar a entrega e a resolução no Alertmanager](evaluation/publication.md#entrega-e-resolução-no-alertmanager) com uma rejeição HTTP 429 real no K3s. O aviso foi recebido após cerca de 32 s e resolvido 30 s depois. O recetor `discard` não envia notificações externas.
- [ ] **Desempenho.** Alinhar as rotações e rejeições com os gráficos da secção 1.

**Teste do painel.** Escolher um pedido imediatamente antes e outro depois de uma rotação. Confirmar ambos nos logs. O Prometheus recolhe métricas a cada 5 s no Compose e a cada 15 s no Incus. Pode omitir trocas intermédias. O diagrama deve sinalizar dados ausentes ou antigos.

## 5. Eficácia e escalabilidade · 29 e 30 dez.

| Configuração | O que comparar |
| --- | --- |
| A · Flask direto | Referência da plataforma antes de acrescentar o proxy, em K3s e Compose |
| B · Proxy em `static` com Flask, Go ou Rust | Comparar os três destinos fixos e o Flask com e sem proxy |
| C · `round-robin` e `random` | Comportamento em regime normal e durante uma falha controlada |
| D · Publicação com Cosign | Tempo de admissão e continuidade na publicação, na rejeição e no rollback |
| E · Escalabilidade horizontal | Comparar 1, 2 e 3 réplicas por variante durante a rotação do MTD com 5, 20 e 50 clientes |

- [x] Comparar A e B em três execuções por nível, incluindo o ensaio adicional com 20 clientes e intervalos de 1,5 s.
- [x] Observar a sequência manual Flask → Go → Rust → Flask no K3s durante 75 s. A primeira série teve 58/59 médias corretas e uma ligação recusada. Após configurar a espera de 4 s, a repetição teve 60/60 médias corretas e 236/236 sondas de saúde bem-sucedidas.
- [x] Registar os resultados de A e B no K3s com limite ativo a 26 de dezembro. O p95 passou de 9,00 para 10,27 ms. Houve 72/72 médias corretas em A e 70/72 em B, com dois HTTP 429. Os dados brutos ficaram no arquivo local da cadeira, fora do Git.
- [x] Verificar a rotação automática no K3s em `random`. Na execução final de 26 de dezembro, 46/46 consultas devolveram 25,42 °C. Observaram-se as três variantes e duas trocas por temporizador. No Compose, `round-robin` seguiu Flask → Go → Rust. Estes ensaios validaram o funcionamento a baixa carga.

### Desempenho sem limite nas instâncias de teste · 29 dez.

[Resultados, método e gráfico](evaluation/README.md) · [Execuções individuais](evaluation/runs.csv) · [Rotações observadas](evaluation/rotations.csv)

- [x] Confirmar a remoção dos recursos temporários e o limite de 5 pedidos/s no Flask, Go e Rust. Verificar o proxy habitual em `random` na porta `30503`, o Grafana e os oito alvos do Prometheus.
- [x] Medir seis percursos no Compose e no K3s. Comparar Flask direto, proxy fixo em Flask, Go ou Rust, `round-robin` e `random`. As 30 execuções adicionais com Go e Rust fixos usaram as imagens e os recursos da campanha anterior.
- [x] No Compose, repetir três vezes cada percurso com 1, 5 e 20 clientes a cada segundo e com 20 clientes a cada 1,5 s. Os 8 280 pedidos medidos devolveram 24 °C sem cache. Repetir o bloco de cinco clientes em Rust após um timeout no aquecimento ter atrasado a primeira ronda. Conservar a tentativa original no arquivo.
- [x] No K3s, usar ClusterIP e um cliente a cada 0,5 s, com três repetições de 24 pedidos por percurso. Os 432 pedidos devolveram 25,42 °C. Com destino fixo, o p95 foi de 9,60 ms em Go, 15,01 ms em Flask e 24,46 ms em Rust. Cada modo automático registou uma troca entre Flask e Go.
- [x] Fechar 90 execuções com 8 712 respostas corretas e zero HTTP 429 nos pedidos medidos. Nos 2 904 pedidos com equivalente a 26 de dezembro, as rejeições passaram de 51 para zero. O gerador, as imagens e o percurso de rede no K3s mudaram entre campanhas.
- [x] Comparar latência, débito, CPU e memória. No Compose com 20 clientes a cada segundo, o p95 foi de 128,85 ms no Flask direto, 91,41 ms no Flask fixo, 41,46 ms no Go fixo, 32,80 ms no Rust fixo, 43,49 ms em `round-robin` e 106,79 ms em `random`. A vantagem observada do Rust no p95 não se repetiu no p99 nem no K3s.
- [x] Separar as sondas e o aquecimento dos pedidos medidos. Conservar imagens, configurações, respostas, contadores e eventos no arquivo local `measurements-20261229`. Excluir a tentativa inicial interrompida.

### Tolerância a falhas sob carga · 29 dez.

[Comparação e método](evaluation/failover.md) · [Gráfico](evaluation/failover-timeouts.svg) · [Antes](evaluation/failover.csv) · [Depois](evaluation/failover-timeouts.csv)

**Campanha inicial**

- [x] Enviar 20 pedidos/s durante 20 s no Compose. Repetir três vezes cada combinação de modo e falha. Medir 7 200 pedidos, com 5 858 respostas corretas, 920 erros HTTP 503, 422 timeouts e zero médias erradas. Pedir a reposição da variante ao fim de 6 s.
- [x] **Paragem abrupta.** Em 1 200 pedidos por modo, houve 608 perdas em `static` com Flask e zero em ambos os modos automáticos. A primeira resposta correta chegou em 10,203 s, 36,0 ms e 32,4 ms de mediana em `static`, `round-robin` e `random`, respetivamente.
- [x] **Suspensão.** Na mesma ordem, houve 453, 141 e 140 perdas por 1 200 pedidos e medianas de recuperação de 7,560 s, 2,354 s e 2,360 s. Todas as perdas dos modos automáticos foram timeouts do cliente.
- [x] Confirmar a readmissão da variante nos 18 ensaios, sem rotações por temporizador. Remover os recursos temporários e verificar o proxy em `random`, o Grafana e os oito alvos do Prometheus.

**Após a correção do proxy**

- [x] Limitar cada tentativa de `/average` a 1,2 s e o pedido a 2,5 s. Manter o cliente nos 3 s e as sondas inalteradas. Repetir os 18 ensaios no Compose. Dos 7 200 pedidos, 6 097 tiveram resposta correta e 1 103 receberam HTTP 503 em modo fixo. Houve zero timeouts do cliente e zero médias erradas.
- [x] **Suspensão.** Em `round-robin`, as perdas passaram de 141 para zero e a recuperação mediana de 2,354 s para 1,206 s. Em `random`, as perdas passaram de 140 para zero e a recuperação de 2,360 s para 1,239 s. Em `static`, passaram de 453 para 452 perdas e de 7,560 s para 7,497 s.
- [x] **Paragem abrupta.** Os modos automáticos mantiveram zero perdas, com medianas de 44,1 ms em `round-robin` e 46,3 ms em `random`. Em `static`, a mediana subiu para 10,851 s e as perdas passaram de 608 para 651.
- [x] Cruzar os 7 200 IDs com os registos do proxy. Confirmar 154 segundas tentativas bem-sucedidas e a readmissão das variantes nos 18 ensaios.
- [x] Repetir a carga sem falhas durante 20 s por modo. Obter 1 200 respostas corretas à primeira tentativa, sem remoção de variantes. Os destinos ativos deste controlo foram Flask e Rust.
- [x] Verificar em isolamento os 36 eventos no `wazuh-logtest`. Confirmar a remoção dos dois ambientes temporários, o proxy habitual em `random`, o Grafana e os oito alvos do Prometheus.
- [x] Validar com o detetor de corridas do Go a espera pelos cabeçalhos, a leitura interrompida do corpo, duas tentativas sem resposta, HTTP 429, cancelamento do cliente e o limite de `/metrics`.

### Publicação e monitorização

- [x] **D · [Publicação assinada e rollback](evaluation/publication.md).** Os webhooks do Sigstore demoraram 12,314 ms e 9,945 ms nas provas de admissão em dry-run. O API server aplicou os Deployments reais em 12,547 ms e 21,117 ms. As operações completas demoraram 13,583 s e 14,626 s. [Medições por operação](evaluation/publication.csv).
- [x] Cruzar os 54 pedidos do gerador a 1 pedido/s com os registos dos pods. Todos devolveram 25,42 °C, incluindo 13 durante a publicação e 15 durante o rollback. A versão corrigida serviu 24 dos 54 pedidos.
- [x] Separar as rejeições da quota das falhas de troca. Houve um HTTP 429 em nove pedidos preliminares a 2 pedidos/s. No ensaio a 1 pedido/s, os proxies registaram 109 HTTP 200 e um HTTP 429 em `/average`, incluindo o tráfego habitual. A rejeição ocorreu entre as operações, fora dos 54 pedidos do gerador.
- [x] **D · [Recuperação da admissão](evaluation/sigstore.csv).** Em ensaio separado, decorreram 33,821 s entre a deteção da indisponibilidade e a primeira criação aceite, incluindo 12 s de paragem. Nesse intervalo, os 34 pedidos do gerador tiveram sucesso. No ensaio completo, o gerador obteve 46/46 médias corretas e o proxy registou 86/86 HTTP 200, incluindo o tráfego habitual.
- [x] **[Falha simultânea](evaluation/combined.csv).** Em dois ensaios a 1 pedido/s, o gerador recebeu 106/106 médias corretas e o proxy registou 198/198 HTTP 200. Com o prazo habitual de 30 s, houve rotação agendada para Go. Com o prazo de 1 s, o MTD passou para Rust por falha aos 2,189 s. O novo pod ficou pronto aos 36,997 s e o MTD readmitiu o Flask aos 40,216 s, a contar do pedido de remoção.
- [x] Corrigir `AnalyticsRateLimitRejections` e `AnalyticsClientImpact` no Compose e no Prometheus do Incus. O proxy mantém um contador de HTTP 429 por variante mesmo quando o MTD muda de destino.
- [x] [Comparar as regras](evaluation/publication.md#alertas-http-429-durante-as-rotações) em `round-robin`. Em duas entradas no Go sem novas rejeições, os falsos alertas passaram de dois para zero. A única rejeição real em 54 pedidos foi atribuída ao Go após a rotação para Rust.
- [x] Assinar e ativar `814de34a4454` com os novos contadores e os limites de tempo corrigidos. Verificar no K3s a rotação em `random`, os três contadores e os oito alvos do Prometheus.

### Escalabilidade horizontal com o MTD ativo

**Round-robin**

- [x] [Comparar 1, 2 e 3 réplicas por variante](evaluation/scaling.md) no K3s com Flask, Go e Rust em `round-robin`. Manter um proxy e um Storage, variar a carga entre 5, 20 e 50 clientes e confirmar a distribuição de pedidos por pod.
- [x] Cruzar os 6 750 IDs com os registos do proxy. Todas as médias foram corretas à primeira tentativa. As [nove rotações](evaluation/scaling-rotations.csv) ocorreram entre rondas, com 450/450 respostas corretas nas rondas adjacentes.
- [x] Comparar latência, débito, CPU e RAM. Com 50 clientes, o p95 passou de 234,88 para 128,46 e 121,44 ms. A RAM média passou de 95,6 para 147,7 e 190,3 MiB. O ensaio atingiu a carga programada de 50 pedidos/s sem determinar a capacidade máxima.
- [x] Retirar todos os pods e serviços temporários. Verificar no laboratório uma réplica por variante, o proxy em `random`, o limite de 5 pedidos/s nas três variantes, oito alvos no Prometheus e os serviços do Grafana e do Wazuh.

**Random e comparação com round-robin**

- [x] [Repetir as nove combinações em random](evaluation/scaling-random.md) no K3s com as mesmas imagens, o mesmo Storage e a mesma sequência de carga. Confirmar 6 750 médias corretas, oito rotações agendadas e duas mudanças por falha.
- [x] Cruzar os 15 pedidos que excederam o prazo da primeira tentativa em Rust com as respostas do Go. Todos terminaram corretamente entre 1,21 e 1,23 s. Não houve falha induzida nem timeout no cliente.
- [x] [Comparar a latência e os destinos](evaluation/scaling-modes.csv). Com 50 clientes e 1, 2 e 3 réplicas por variante, o p95 de `random` foi 215,17 / 133,77 / 133,77 ms. O `round-robin` teve p95 menor em sete das nove combinações. Uma série aleatória de 90 s por configuração não garante a mesma cobertura.
- [x] Confirmar a remoção dos recursos temporários, o proxy habitual em `random`, os três limites de 5 pedidos/s e os oito alvos do Prometheus.

## 6. Relatório, vídeo e entrega · 30 e 31 dez.

### Relatório · 50%

- [ ] **Introdução e arquitetura de serviços.** Explicar a finalidade do sistema, incluir o diagrama e identificar o que foi reutilizado, adaptado e acrescentado à plataforma de monitorização original.
- [ ] **Gestão e mitigação do risco.** Para cada falha, identificar ativos, superfície de ataque, pressupostos, impacto, árvore de ataque e defesa e risco residual.
- [ ] **Abordagem às duas falhas.** Explicar a escolha dos mecanismos, as condições em que funcionam e as decisões de recuperação.
- [ ] **Avaliação da eficácia e escalabilidade.** Apresentar o método e os resultados medidos na secção 5. Distinguir as simulações dos testes com os mecanismos ativos.
- [ ] **Conclusões.** Resumir contributos, limitações e trabalho futuro. Rever a declaração de utilização de IA de acordo com o uso real e as regras da cadeira. O enunciado retirou a secção autónoma de Estado da Arte.

### Vídeo e repositório · 50%

- [ ] Gravar o cliente a receber a média confirmada pelo Storage. Mostrar a rotação, a falha de uma variante, a rejeição de uma atualização e a recuperação. Para cada cenário, explicar a ameaça, a relevância, como se manifesta e por que razão a defesa funciona.
- [ ] Mostrar no Grafana um pedido concreto, a imagem que respondeu e a decisão de segurança correspondente. Terminar com uma comparação quantitativa e as limitações observadas.
- [ ] Acrescentar ao [README](README.md) os passos para reproduzir as duas demonstrações finais. Validar numa cópia limpa sem depender da antiga VM, volumes existentes ou chaves pessoais.
- [ ] Confirmar o acesso dos docentes ao repositório privado e ao vídeo, verificar o PDF final e os links, submeter os elementos pedidos e guardar o comprovativo.
