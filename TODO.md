# SSLE | Projeto 2 · Tolerância a ataques na monitorização de temperaturas

**Entrega normal até 31 de dezembro de 2026** · Relatório 50% · Demonstração e repositórios 50% · Integração com o projeto 1 até +3 valores.

**Objetivo da demonstração.** Um cliente consulta `GET /average` enquanto o sistema muda de implementação. Uma versão falha, outra é rejeitada por falta de uma assinatura válida e o cliente continua a receber a média correta. No Grafana vê-se que imagem respondeu a cada pedido e porquê.

O enunciado local `docs/Project2.pdf` (slides 2, 3 e 5 a 11) pede duas falhas, validação prática, avaliação da eficácia e da escalabilidade, relatório e vídeo. As tecnologias, as datas intermédias e o plano de ensaios abaixo são escolhas do grupo.

## Estado em 26 de dezembro

| Área | Já funciona | Próximo passo |
| --- | --- | --- |
| MTD | `static`, `round-robin` e `random`, sondas e recuperação automática | Medir os pedidos afetados e o tempo de recuperação sob carga |
| Cadeia de fornecimento | Imagens locais identificadas pelo runtime | Verificar assinaturas com Cosign antes de admitir uma imagem |
| Monitorização | Prometheus, Alertmanager, Wazuh e diagrama MTD no Grafana | Resolver a limitação de disco do Wazuh e medir o desempenho |
| Desempenho | Referência direta, proxy fixo, trocas manuais e validação funcional da rotação | Comparar os três modos com a mesma carga e os mesmos dados |

**Próximo passo.** Quantificar o efeito de uma falha de uma variante durante a rotação. Preparar depois a admissão de imagens assinadas com Cosign. O proxy já decide entre as variantes saudáveis. Ainda falta verificar a origem das imagens antes da instalação.

[Arranque e registos](README.md) · [Percurso do pedido](docs/architecture.md) · [Comandos do K3s](infra/incus/README.md)

## 0. Ponto de partida · 25 e 26 dez.

- [x] Recuperar Sensor, Ingestion, Storage/SQLite e Analytics/Flask do [projeto 1](https://github.com/tiagofrns/containerized-threat-monitoring) em [Docker Compose](compose.yaml), sem depender da VM Debian.
- [x] Recuperar Prometheus, Alertmanager, cliente, sondas de disponibilidade e métricas de CPU e memória por contentor.
- [x] Integrar o [laboratório Incus](infra/incus/README.md) no projeto 2. Manter o volume SQLite, o cluster K3s, o Prometheus, o Alertmanager e o Wazuh com cinco agentes.
- [x] Executar o Analytics e o cliente do projeto 2 no cluster recuperado. Confirmar com `./infra/incus/verificar` a média de **25,42 °C** das três medições recuperadas, os oito alvos e as quatro regras adicionais do cliente.
- [x] Tornar o limite de pedidos configurável e distinguir médias erradas, erros HTTP e verificações inconclusivas.
- [x] Agrupar o código em [aplicações](apps/), [infraestrutura](infra/), [monitorização](monitoring/) e [documentação](docs/). Retirar do repositório os testes, as demonstrações antigas e os ficheiros de recuperação.
- [x] Documentar e validar a execução sem `./lab`. No Compose, arrancar com `docker compose up -d --wait proxy sensor` e acompanhar os pedidos com `docker compose logs -f proxy`.
- [ ] Confirmar a hora e o canal de entrega e apurar o saldo das 168 horas partilhadas entre os dois projetos.

## 1. Medir a aplicação atual · 26 dez.

- [ ] Rever a ocupação do disco antes de acrescentar Loki. Em 26 de dezembro, o indexador do Wazuh mostrava 90% de ocupação e `cluster.blocks.create_index=true`. Confirmar que volta a ser possível criar índices após recuperar espaço.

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
- [x] Configurar as sondas de prontidão nos [manifestos do K3s](infra/k8s/), exigir 5 s de prontidão e esperar 4 s antes de parar a réplica antiga.
- [x] Implementar [sondas de saúde](apps/proxy/health.go) a cada 2 s e validar a média contra o Storage antes da admissão e periodicamente em serviço. Exigir dois sucessos consecutivos para a entrada ou readmissão.
- [x] Preservar os pedidos em curso. Perante falha, permitir uma nova tentativa de leitura noutra variante elegível. Respeitar HTTP 429. Devolver HTTP 503 quando não há destino saudável e continuar a procurar uma variante recuperada.
- [x] Confirmar no Compose a troca automática de Flask para Go ao parar o Flask e a readmissão após o regresso. Parar todas as variantes, observar HTTP 503 e confirmar a recuperação quando uma voltou. Em `static`, confirmar que o proxy esperou pela variante fixa.
- [x] Validar com respostas simuladas a deteção de uma média incorreta, a preservação de pedidos em curso e do limite HTTP 429. A verificação concorrente com o detetor de corridas do Go passou.
- [ ] Comparar os três modos sob falhas equivalentes e medir quanto tempo demora a recuperação. Registar a sequência efetivamente observada no modo aleatório. Separar o efeito da rotação do efeito da comutação por falha.

**Prova a recolher.** Histórico da variante ativa, pedidos concluídos, perdidos ou incorretos durante a troca e tempo até à primeira resposta correta após a falha. Uma rotação agendada, por si só, não demonstra tolerância.

## 3. Falha 2 · Atualização não autorizada · 28 dez.

**Mecanismo escolhido:** verificar as imagens antes de as admitir no conjunto de versões elegíveis para MTD.

- [ ] Confirmar se o registry local do K3s serve para publicar as variantes e assinar as imagens aprovadas com Cosign. Separar a chave privada de assinatura da chave pública usada na verificação. Excluir segredos do Git e das imagens.
- [ ] Resolver a versão candidata para o seu `digest`, verificar a assinatura com a chave de confiança e arrancar exatamente esse `digest`. Registar a decisão antes de alterar a rota.
- [ ] Testar uma imagem aprovada, uma sem assinatura e outra assinada por uma chave de teste não autorizada. Manter a versão saudável quando a verificação falhar ou estiver indisponível.
- [ ] Confirmar que uma imagem assinada que falhe o teste funcional também fica fora da rotação. Reintroduzir uma versão corrigida, assinada e validada.
- [ ] Repetir em laboratório o cenário de 95 °C com uma imagem de teste identificada, primeiro no ambiente de controlo e depois com a verificação ativa. Guardar a decisão, o `digest` e as respostas do cliente.

**Prova a recolher.** Zero pedidos encaminhados para a imagem rejeitada, continuidade medida durante a rejeição e regresso de uma atualização válida à rotação. Uma assinatura válida não garante a correção do código.

## 4. Grafana · Percurso real do pedido · 29 dez.

- [x] Gerar `X-Request-ID` no proxy, enviá-lo à variante selecionada e devolvê-lo ao cliente. Cruzar o ID da resposta com o destino, a imagem configurada, o estado HTTP e a duração no registo JSON.
- [x] Propagar o ID do Analytics até ao Storage nas variantes [Go](apps/analytics/go/main.go) e [Rust](apps/analytics/rust/src/main.rs).
- [x] Expor `mtd_mode`, `mtd_backend_active`, `mtd_backend_healthy` e `mtd_route_changes_total` no [Prometheus](monitoring/README.md). Confirmar a recolha no K3s.
- [ ] Propagar o ID também no Flask e correlacionar os eventos do cliente, proxy e serviços. Confirmar a instância que respondeu e o digest da imagem em execução por pedido. Associar o resultado da validação.
- [ ] Enviar os eventos JSON para Loki através do Alloy. Guardar IDs de pedido e digests nos campos dos eventos. Usar etiquetas com poucos valores, como serviço, implementação e ambiente.
- [x] Mostrar no [Grafana](http://127.0.0.1:3000/d/ssle-mtd/ssle-mtd-request-flow?kiosk&theme=light) o percurso do último pedido e a imagem da rota ativa. Usar Business Text e SVG com atualização de 2 s. Indicar cache segundo a resposta do Analytics.
- [x] Selecionar pedidos individuais e consultar a imagem configurada, o estado HTTP, a duração, a média e as últimas rotações. Manter 180 pedidos e 24 mudanças em memória.
- [x] Comparar 180 pedidos do painel com o JSON do proxy, incluindo transições entre variantes. Conferir os três IDs de imagem com os pods do K3s.
- [ ] Medir a duração das trocas sob carga e confirmar a leitura do Storage por correlação de eventos.
- [ ] **Supply chain:** mostrar imagem candidata, versão, digest abreviado, decisão do Cosign, motivo da rejeição e alternativa mantida. Mostrar a verificação no momento da atualização, fora do percurso HTTP.
- [ ] **Desempenho:** alinhar as rotações e rejeições com os gráficos da secção 1. Acrescentar alertas para falta de alternativas saudáveis e rejeição de imagens. Testar a entrega e a resolução no Alertmanager.

**Teste do painel.** Escolher um pedido imediatamente antes e outro depois de uma rotação. Confirmar ambos nos logs. O Prometheus recolhe métricas a cada 5 s no Compose e a cada 15 s no Incus. Pode omitir trocas intermédias. O diagrama deve sinalizar dados ausentes ou antigos.

## 5. Eficácia e escalabilidade · 29 e 30 dez.

| Configuração | O que comparar |
| --- | --- |
| A · Flask direto | Referência do projeto 2 antes de acrescentar o proxy, em K3s e Compose |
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

- [ ] **Introdução e arquitetura de serviços.** Explicar a finalidade do sistema, incluir o diagrama e identificar o que foi reutilizado, adaptado e acrescentado ao projeto 1.
- [ ] **Gestão e mitigação do risco.** Para cada falha, identificar ativos, superfície de ataque, pressupostos, impacto, árvore de ataque e defesa e risco residual.
- [ ] **Abordagem às duas falhas.** Explicar a escolha dos mecanismos, as condições em que funcionam e as decisões de recuperação.
- [ ] **Avaliação da eficácia e escalabilidade.** Apresentar o método e os resultados medidos na secção 5. Distinguir as simulações dos testes com os mecanismos ativos.
- [ ] **Conclusões.** Resumir contributos, limitações e trabalho futuro. Rever a declaração de utilização de IA de acordo com o uso real e as regras da cadeira. O enunciado retirou a secção autónoma de Estado da Arte.

### Vídeo e repositório · 50%

- [ ] Gravar o cliente a receber a média confirmada pelo Storage. Mostrar a rotação, a falha de uma variante, a rejeição de uma atualização e a recuperação. Para cada cenário, explicar a ameaça, a relevância, como se manifesta e por que razão a defesa funciona.
- [ ] Mostrar no Grafana um pedido concreto, a imagem que respondeu e a decisão de segurança correspondente. Terminar com uma comparação quantitativa e as limitações observadas.
- [ ] Acrescentar ao [README](README.md) os passos para reproduzir as duas demonstrações finais. Validar numa cópia limpa sem depender da antiga VM, volumes existentes ou chaves pessoais.
- [ ] Confirmar o acesso dos docentes ao repositório privado e ao vídeo, verificar o PDF final e os links, submeter os elementos pedidos e guardar o comprovativo.
