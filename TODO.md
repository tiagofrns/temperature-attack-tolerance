# Plano de trabalho

**Entrega normal até 31 de dezembro de 2026** · Relatório 50% · Demonstração e repositórios 50% · Integração com a plataforma de monitorização original até +3 valores.

**Objetivo da demonstração.** Um cliente consulta `GET /average` enquanto o sistema muda de implementação. Uma versão falha, outra é rejeitada por falta de uma assinatura válida e o cliente continua a receber a média correta. No Grafana vê-se que imagem respondeu a cada pedido e porquê.

O enunciado local `docs/requirements.pdf` (slides 2, 3 e 5 a 11) pede duas falhas, validação prática, avaliação da eficácia e da escalabilidade, relatório e vídeo. As tecnologias, as datas intermédias e o plano de ensaios abaixo são escolhas do grupo.

## Estado em 29 de dezembro

| Área | Já funciona | Próximo passo |
| --- | --- | --- |
| MTD | `static`, `round-robin` e `random`, sondas e recuperação automática | Medir os pedidos afetados e o tempo de recuperação sob carga |
| Cadeia de fornecimento | Um proxy assinado na porta `30503`, quatro imagens verificadas e quatro testes passados | Medir o custo da admissão e testar o regresso à versão anterior |
| Monitorização | Prometheus, Alertmanager, Wazuh e diagrama MTD no Grafana | Resolver a limitação de disco do Wazuh e medir o desempenho |
| Desempenho | Referência direta, proxy fixo, trocas manuais e validação funcional da rotação | Comparar os três modos com a mesma carga e os mesmos dados |

**Próximo passo.** Medir a recuperação sob carga e ensaiar a substituição e o regresso de uma versão assinada na porta `30503`.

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

- [ ] Rever a ocupação do disco antes de acrescentar Loki. Em 29 de dezembro, o indexador do Wazuh estava em estado `green`, com 89% de ocupação e `cluster.blocks.create_index=true`. Aceitou eventos no índice atual, mas pode falhar na mudança de índice. Confirmar que volta a ser possível criar índices após recuperar espaço.

- [x] Instalar o [Grafana local](monitoring/README.md#grafana-no-ubuntu) com as fontes Prometheus e Infinity e o painel de pedidos configurados por ficheiros.
- [ ] Avaliar Loki e Alloy para histórico persistente após resolver a limitação de disco. Definir retenção e medir espaço ocupado.
- [x] Ligar o Prometheus do Incus ao painel. Mostrar a variante ativa por recolha e a latência do cliente (média e p95 estimado em janelas de 1 minuto).
- [ ] Acrescentar ao painel a média esperada e observada, erros, pedidos por segundo, CPU e memória. Partir das [consultas e verificações existentes](monitoring/README.md).
- [ ] Definir identificadores para local, máquina, serviço, instância e versão. Documentar a responsabilidade de cada componente e como localizar a origem de um incidente.
- [x] Medir A antes de introduzir o proxy. Guardar os dados de desempenho no arquivo da cadeira.

## 2. Falha 1 · Indisponibilidade de uma implementação · 26 e 27 dez.

**Mecanismo escolhido:** Moving Target Defense (MTD) com diversificação, rotação e retirada de instâncias que falhem as verificações de saúde.

- [x] Definir o [contrato de `/average`](docs/architecture.md) a partir do [Flask atual](apps/analytics/flask/analytics.py). Fixar campos JSON, arredondamento, ausência de medições, erros de Storage e comportamento do limite de pedidos.
- [x] Criar imagens separadas para Flask, Go e Rust. Executar os mesmos testes de contrato nas três, incluindo casos de arredondamento e respostas inválidas.
- [x] Manter o endereço do cliente no [proxy Go](apps/proxy/) e confirmar o destino através de `X-MTD-Backend` em Compose e K3s.
- [ ] Definir como manter o limite durante a rotação. Hoje cada processo aplica o seu próprio limite ao endereço do proxy. Os clientes partilham esse limite e uma troca pode mudar a capacidade disponível.
- [x] Selecionar manualmente as variantes com `./infra/incus/proxy flask`, `./infra/incus/proxy go` e `./infra/incus/proxy rust`.
- [x] Implementar os [três modos](apps/proxy/rotation.go). `static` fixa uma variante, `round-robin` percorre Flask → Go → Rust a cada 30 s e `random` escolhe outra variante saudável a cada 20 a 40 s. A troca ocorre dentro do processo Go.
- [x] Registar as mudanças com origem, destino e motivo. Consultar `X-MTD-Mode` e `X-MTD-Backend` na resposta. Usar `./infra/incus/proxy random` no laboratório e `./infra/incus/proxy round-robin` para uma demonstração de ordem previsível.
- [x] Configurar as sondas de prontidão no [processo de publicação](supply-chain/src/deploy.py). Exigir 3 s de prontidão no Deployment, validar duas médias e esperar 4 s após a mudança de destino antes de parar o proxy anterior.
- [x] Implementar [sondas de saúde](apps/proxy/health.go) a cada 2 s e validar a média contra o Storage antes da admissão e periodicamente em serviço. Exigir dois sucessos consecutivos para a entrada ou readmissão.
- [x] Preservar os pedidos em curso. Perante falha, permitir uma nova tentativa de leitura noutra variante elegível. Respeitar HTTP 429. Devolver HTTP 503 quando não há destino saudável e continuar a procurar uma variante recuperada.
- [x] Confirmar no Compose a troca automática de Flask para Go ao parar o Flask e a readmissão após o regresso. Parar todas as variantes, observar HTTP 503 e confirmar a recuperação quando uma voltou. Em `static`, confirmar que o proxy esperou pela variante fixa.
- [x] Validar com respostas simuladas a deteção de uma média incorreta, a preservação de pedidos em curso e do limite HTTP 429. A verificação concorrente com o detetor de corridas do Go passou.
- [ ] Comparar os três modos sob falhas equivalentes e medir quanto tempo demora a recuperação. Registar a sequência efetivamente observada no modo aleatório. Separar o efeito da rotação do efeito da comutação por falha.

**Prova a recolher.** Histórico da variante ativa, pedidos concluídos, perdidos ou incorretos durante a troca e tempo até à primeira resposta correta após a falha. Uma rotação agendada, por si só, não demonstra tolerância.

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
- [ ] **Promoção e recuperação.** Testar uma segunda versão válida e o regresso à anterior. Confirmar a continuidade sob carga e a recuperação após indisponibilidade do verificador. Medir a duração da admissão separadamente da latência de cada pedido.

### Wazuh e organização do laboratório

- [x] Usar `core` para os serviços de base, `analytics` para Flask, Go e Rust e `proxy` para o único proxy MTD. Confirmar a integridade da cópia SQLite e manter as portas existentes.
- [x] Distinguir [operações, testes e incidentes](monitoring/README.md#alertas-no-wazuh). Uma rejeição esperada durante um teste fica no nível 3. Uma falha do teste fica no nível 5.
- [x] Validar 16 casos no `wazuh-logtest` e cinco transições do proxy em isolamento. Confirmar os níveis 8 para perda de uma variante, 10 para ausência de assinatura, 12 para assinatura não autorizada ou média errada e 14 para ausência de destino elegível.
- [x] Confirmar no índice do Wazuh quatro ativações (`100304`), rotações reais (`100311`) e quatro rejeições esperadas por execução de `release check` (`100301`). Verificar no Grafana quatro linhas `Running` e quatro testes `Passed`.
- [ ] Medir o tempo entre a falha controlada de uma variante, a comutação e a recuperação num ensaio de carga. Conferir os eventos com o registo do proxy.

## 4. Grafana · Percurso real do pedido · 29 dez.

- [x] Gerar `X-Request-ID` no proxy, enviá-lo à variante selecionada e devolvê-lo ao cliente. Cruzar o ID da resposta com o destino, a imagem configurada, o estado HTTP e a duração no registo JSON.
- [x] Propagar o ID do Analytics até ao Storage nas variantes [Go](apps/analytics/go/main.go) e [Rust](apps/analytics/rust/src/main.rs).
- [x] Expor `mtd_mode`, `mtd_backend_active`, `mtd_backend_healthy` e `mtd_route_changes_total` no [Prometheus](monitoring/README.md). Confirmar a recolha no K3s.
- [ ] Propagar o ID também no Flask e correlacionar os eventos do cliente, proxy e serviços. Confirmar a instância que respondeu e o digest da imagem em execução por pedido. Associar o resultado da validação.
- [ ] Enviar os eventos JSON para Loki através do Alloy. Guardar IDs de pedido e digests nos campos dos eventos. Usar etiquetas com poucos valores, como serviço, implementação e ambiente.
- [x] Mostrar no [Grafana](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light) o percurso do último pedido e a imagem da rota ativa. Usar Business Text e SVG com atualização de 2 s. Indicar cache segundo a resposta do Analytics.
- [x] Selecionar pedidos individuais e consultar a imagem configurada, o estado HTTP, a duração, a média e as últimas rotações. Manter 180 pedidos e 24 mudanças em memória.
- [x] Comparar 180 pedidos do painel com o JSON do proxy, incluindo transições entre variantes. Conferir os três IDs de imagem com os pods do K3s.
- [ ] Medir a duração das trocas sob carga e confirmar a leitura do Storage por correlação de eventos.
- [x] **Supply chain.** Validar no navegador **Deployed images** com quatro imagens verificadas e **Security tests** com quatro resultados `Passed`. A coluna `Observed` mostra `Rejected` quando a defesa bloqueou a candidata. A hora pertence à última verificação de cada linha.
- [ ] **Desempenho.** Alinhar as rotações e rejeições com os gráficos da secção 1. Testar a entrega e a resolução dos alertas do Prometheus no Alertmanager.

**Teste do painel.** Escolher um pedido imediatamente antes e outro depois de uma rotação. Confirmar ambos nos logs. O Prometheus recolhe métricas a cada 5 s no Compose e a cada 15 s no Incus. Pode omitir trocas intermédias. O diagrama deve sinalizar dados ausentes ou antigos.

## 5. Eficácia e escalabilidade · 29 e 30 dez.

| Configuração | O que comparar |
| --- | --- |
| A · Flask direto | Referência da plataforma antes de acrescentar o proxy, em K3s e Compose |
| B · Proxy com Flask fixo | Custo de adicionar o proxy |
| C · Proxy com MTD | Efeito da rotação, em regime normal e com uma falha controlada |
| D · Proxy com MTD e Cosign | Custo de admitir atualizações e continuidade perante uma rejeição |

- [x] Comparar A e B em três execuções por nível, incluindo o ensaio adicional com 20 clientes e intervalos de 1,5 s.
- [x] Observar a sequência manual Flask → Go → Rust → Flask no K3s durante 75 s. A primeira série teve 58/59 médias corretas e uma ligação recusada. Após configurar a espera de 4 s, a repetição teve 60/60 médias corretas e 236/236 sondas de saúde bem-sucedidas.
- [x] Registar os resultados de A e B no K3s. O p95 passou de 9,00 para 10,27 ms. Houve 72/72 médias corretas em A e 70/72 em B, com dois HTTP 429. Os dados brutos ficaram no arquivo local da cadeira, fora do Git.
- [x] Verificar a rotação automática no K3s em `random`. Na execução final de 26 de dezembro, 46/46 consultas devolveram 25,42 °C. Observaram-se as três variantes e duas trocas por temporizador. No Compose, `round-robin` seguiu Flask → Go → Rust. Estes ensaios validaram o funcionamento a baixa carga.
- [ ] Repetir para C e D com os mesmos dados fixos, recursos por serviço, tempos de aquecimento, duração e política de limites. Começar com 1, 5 e 20 clientes concorrentes e três execuções independentes por configuração e nível. Ajustar após um ensaio piloto.
- [ ] Separar o ensaio de capacidade do ensaio com limitação ativa. Registar a carga oferecida, o débito de respostas corretas por segundo, os 429, restantes erros, timeouts e respostas incorretas. Separar os pedidos de carga das sondas do cliente e das verificações funcionais do proxy, que também consomem o limite de Analytics.
- [ ] Comparar a latência p50/p95/p99, CPU e memória das quatro configurações. Medir separadamente a duração da verificação, a interrupção durante a troca e o tempo de recuperação. Indicar o número de amostras e a variação entre execuções.
- [ ] Guardar por execução a configuração, versões, digests, instante dos eventos, respostas e resultados brutos. Confirmar que os totais fecham e gerar as tabelas e figuras do relatório.
- [ ] Interpretar os limites da experiência numa máquina com SQLite partilhado. Distinguir aumento de concorrência de escalabilidade horizontal. Se houver tempo, repetir com 1, 2 e 4 réplicas da mesma variante.

## 6. Relatório, vídeo e entrega · 30 e 31 dez.

### Relatório · 50%

- [ ] **Introdução e arquitetura de serviços.** Explicar a finalidade do sistema, incluir o diagrama e identificar o que foi reutilizado, adaptado e acrescentado aa plataforma de monitorização original.
- [ ] **Gestão e mitigação do risco.** Para cada falha, identificar ativos, superfície de ataque, pressupostos, impacto, árvore de ataque e defesa e risco residual.
- [ ] **Abordagem às duas falhas.** Explicar a escolha dos mecanismos, as condições em que funcionam e as decisões de recuperação.
- [ ] **Avaliação da eficácia e escalabilidade.** Apresentar o método e os resultados medidos na secção 5. Distinguir as simulações dos testes com os mecanismos ativos.
- [ ] **Conclusões.** Resumir contributos, limitações e trabalho futuro. Rever a declaração de utilização de IA de acordo com o uso real e as regras da cadeira. O enunciado retirou a secção autónoma de Estado da Arte.

### Vídeo e repositório · 50%

- [ ] Gravar o cliente a receber a média confirmada pelo Storage. Mostrar a rotação, a falha de uma variante, a rejeição de uma atualização e a recuperação. Para cada cenário, explicar a ameaça, a relevância, como se manifesta e por que razão a defesa funciona.
- [ ] Mostrar no Grafana um pedido concreto, a imagem que respondeu e a decisão de segurança correspondente. Terminar com uma comparação quantitativa e as limitações observadas.
- [ ] Acrescentar ao [README](README.md) os passos para reproduzir as duas demonstrações finais. Validar numa cópia limpa sem depender da antiga VM, volumes existentes ou chaves pessoais.
- [ ] Confirmar o acesso dos docentes ao repositório privado e ao vídeo, verificar o PDF final e os links, submeter os elementos pedidos e guardar o comprovativo.
