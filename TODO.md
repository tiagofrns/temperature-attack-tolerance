# SSLE | Projeto 2 · Tolerância a ataques na monitorização de temperaturas

**Entrega normal até 31 de dezembro de 2026** · Relatório 50% · Demonstração e repositórios 50% · Integração com o projeto 1 até +3 valores.

**Objetivo da demonstração.** Um cliente consulta `GET /average` enquanto o sistema muda de implementação. Uma versão falha, outra é rejeitada por falta de uma assinatura válida e o cliente continua a receber a média correta. No Grafana vê-se que imagem respondeu a cada pedido e porquê.

O enunciado local `Project2.pdf` (slides 2, 3 e 5 a 11) pede duas falhas, validação prática, avaliação da eficácia e da escalabilidade, relatório e vídeo. As tecnologias, as datas intermédias e o plano de ensaios abaixo são escolhas do grupo.

## 0. Ponto de partida · 25 e 26 dez.

- [x] Recuperar Sensor, Ingestion, Storage/SQLite e Analytics/Flask do [projeto 1](https://github.com/tiagofrns/containerized-threat-monitoring) em [Docker Compose](compose.yaml), sem depender da VM Debian.
- [x] Recuperar Prometheus, Alertmanager, cliente, sondas de disponibilidade e métricas de CPU e memória por contentor.
- [x] Integrar o [laboratório Incus](infra/incus/README.md) no projeto 2. Manter o volume SQLite, o cluster K3s, o Prometheus, o Alertmanager e o Wazuh com cinco agentes.
- [x] Executar o Analytics e o cliente do projeto 2 no cluster recuperado. Confirmar com `./lab verificar` a média de **25,42 °C** das três medições recuperadas, os oito alvos e as quatro regras adicionais do cliente.
- [x] Tornar o limite de pedidos configurável e distinguir médias erradas, erros HTTP e verificações inconclusivas.
- [x] Criar um [modo de referência](compose.reference.yaml) só de leitura com 20, 24 e 28 °C. Confirmar média de **24 °C**.
- [x] Validar a deteção de HTTP 200 com 95 °C num simulador e a [abertura e resolução do alerta](monitoring/evidence/reference-alert.json). Este teste cobre a monitorização. A rotação e a verificação de imagens continuam por implementar.
- [x] Rever e guardar num commit a monitorização e os testes locais para o [repositório privado](https://github.com/tiagofrns/temperature-attack-tolerance).
- [ ] Confirmar a hora e o canal de entrega e apurar o saldo das 168 horas partilhadas entre os dois projetos.

## 1. Medir a aplicação atual · 26 dez.

- [ ] Adicionar Grafana, Loki e Grafana Alloy ao Compose. Configurar automaticamente as fontes de dados e os painéis a partir de ficheiros versionados. Limitar a retenção dos logs e verificar o espaço ocupado.
- [ ] Criar o primeiro painel com a média esperada e observada, erros, pedidos por segundo, latência p95, CPU e memória. Partir das [consultas e verificações existentes](monitoring/README.md).
- [ ] Definir identificadores para local, máquina, serviço, instância e versão. Documentar a responsabilidade de cada componente e como localizar a origem de um incidente.
- [ ] Criar um gerador de carga separado do cliente de monitorização. Executar a configuração A da secção 5 antes de introduzir o proxy. Guardar os resultados fora da retenção temporária do Prometheus.

## 2. Falha 1 · Indisponibilidade de uma implementação · 26 e 27 dez.

**Mecanismo escolhido:** Moving Target Defense (MTD) com diversificação, rotação e retirada de instâncias que falhem as verificações de saúde.

- [ ] Definir o contrato de `/average` a partir do [Flask atual](apps/analytics.py). Fixar campos JSON, arredondamento, ausência de medições, erros de Storage e comportamento do limite de pedidos.
- [ ] Criar imagens separadas para Flask, FastAPI e Go. Executar os mesmos testes de contrato nas três, incluindo casos de arredondamento e respostas inválidas.
- [ ] Colocar o proxy no endereço atual do cliente. Manter as implementações acessíveis apenas na rede interna. Preservar uma política de limites comparável entre versões.
- [ ] Implementar rotação automática, com intervalo fixo para a demonstração e seleção aleatória reproduzível para comparação. Registar cada decisão e a respetiva causa.
- [ ] Verificar a nova instância antes da troca, deixar terminar os pedidos em curso e manter uma alternativa saudável. Definir o comportamento quando nenhuma instância está disponível.
- [ ] Simular uma falha controlada de uma única variante. Comparar a aplicação fixa com a rotação e a recuperação automática. Distinguir o efeito da diversificação do efeito da comutação após falha.

**Prova a recolher.** Histórico da variante ativa, pedidos concluídos, perdidos ou incorretos durante a troca e tempo até à primeira resposta correta após a falha. Uma rotação agendada, por si só, não demonstra tolerância.

## 3. Falha 2 · Atualização não autorizada · 28 dez.

**Mecanismo escolhido:** verificar as imagens antes de as admitir no conjunto de versões elegíveis para MTD.

- [ ] Criar um registry local e assinar as imagens aprovadas com Cosign. Separar a chave privada de assinatura da chave pública usada na verificação. Excluir segredos do Git e das imagens.
- [ ] Resolver a versão candidata para o seu `digest`, verificar a assinatura com a chave de confiança e arrancar exatamente esse `digest`. Registar a decisão antes de alterar a rota.
- [ ] Testar uma imagem aprovada, uma sem assinatura e outra assinada por uma chave de teste não autorizada. Manter a versão saudável quando a verificação falhar ou estiver indisponível.
- [ ] Confirmar que uma imagem assinada que falhe o teste funcional também fica fora da rotação. Reintroduzir uma versão corrigida, assinada e validada.
- [ ] Repetir em laboratório o cenário de 95 °C com uma imagem de teste identificada, primeiro no ambiente de controlo e depois com a verificação ativa. Guardar a decisão, o `digest` e as respostas do cliente.

**Prova a recolher.** Zero pedidos encaminhados para a imagem rejeitada, continuidade medida durante a rejeição e regresso de uma atualização válida à rotação. Uma assinatura válida não garante a correção do código.

## 4. Grafana · Percurso real do pedido · 29 dez.

- [ ] Gerar um `request_id` no proxy e propagá-lo até ao Analytics e ao Storage. Registar a instância que efetivamente respondeu, o `digest` implantado, o estado HTTP, a latência e o resultado da validação. Correlacionar os eventos do cliente, proxy e serviços pelo mesmo identificador.
- [ ] Enviar os eventos JSON para Loki através do Alloy. Guardar IDs de pedido e digests nos campos dos eventos. Usar etiquetas com poucos valores, como serviço, implementação e ambiente.
- [ ] **Grafana Canvas:** destacar o percurso `Cliente → Proxy → Flask / FastAPI / Go → Storage`. Distinguir visualmente a rota configurada do último pedido concluído. Assinalar uma resposta em cache quando não houver leitura do Storage.
- [ ] **MTD:** apresentar a implementação ativa, a distribuição de pedidos, a duração das trocas e uma linha temporal das rotações. Permitir selecionar um pedido e confirmar a imagem que respondeu.
- [ ] **Supply chain:** mostrar imagem candidata, versão, digest abreviado, decisão do Cosign, motivo da rejeição e alternativa mantida. Mostrar a verificação no momento da atualização, fora do percurso HTTP.
- [ ] **Desempenho:** alinhar as rotações e rejeições com os gráficos da secção 1. Acrescentar alertas para falta de alternativas saudáveis e rejeição de imagens. Testar a entrega e a resolução no Alertmanager.

**Teste do painel.** Escolher um pedido imediatamente antes e outro depois de uma rotação. Confirmar ambos nos logs. O Prometheus recolhe métricas a cada 5 s e pode omitir trocas intermédias. O diagrama deve sinalizar dados ausentes ou antigos.

## 5. Eficácia e escalabilidade · 29 e 30 dez.

| Configuração | O que comparar |
| --- | --- |
| A · Flask original | Referência do projeto 1 em Compose |
| B · Proxy com Flask fixo | Custo de adicionar o proxy |
| C · Proxy com MTD | Efeito da rotação, em regime normal e com uma falha controlada |
| D · Proxy com MTD e Cosign | Custo de admitir atualizações e continuidade perante uma rejeição |

- [ ] Usar os mesmos dados fixos, recursos, tempos de aquecimento, duração e política de limites. Começar com 1, 5 e 20 clientes concorrentes e três execuções independentes por configuração e nível. Ajustar após um ensaio piloto.
- [ ] Separar o ensaio de capacidade do ensaio com limitação ativa. Registar a carga oferecida, o débito de respostas corretas por segundo, os 429, restantes erros, timeouts e respostas incorretas. Separar os pedidos da sonda dos pedidos de carga.
- [ ] Comparar latência p50/p95/p99, CPU e memória. Medir separadamente a duração da verificação, a interrupção durante a troca e o tempo de recuperação. Indicar o número de amostras e a variação entre execuções.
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

- [ ] Gravar o cliente a receber 24 °C. Mostrar a rotação, a falha de uma variante, a rejeição de uma atualização e a recuperação. Para cada cenário, explicar a ameaça, a relevância, como se manifesta e por que razão a defesa funciona.
- [ ] Mostrar no Grafana um pedido concreto, a imagem que respondeu e a decisão de segurança correspondente. Terminar com uma comparação quantitativa e as limitações observadas.
- [ ] Atualizar o [README](README.md) com arranque, testes e reprodução das duas demonstrações. Validar numa cópia limpa sem depender da antiga VM, volumes existentes ou chaves pessoais.
- [ ] Confirmar o acesso dos docentes ao repositório privado e ao vídeo, verificar o PDF final e os links, submeter os elementos pedidos e guardar o comprovativo.
