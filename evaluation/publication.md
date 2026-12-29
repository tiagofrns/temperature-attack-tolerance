# Publicação assinada e rollback no K3s · 29 de dezembro de 2026

O proxy corrigido foi assinado com Cosign, admitido no K3s e colocado em serviço na porta `30503`. O rollback repôs a imagem anterior. O cliente de teste recebeu **54 respostas corretas em 54 pedidos**. Os registos dos proxies mostram também um HTTP 429 noutro pedido entre as duas operações.

[Dados por operação](publication.csv) · [Fluxo de publicação](../supply-chain/README.md) · [Ensaio dos novos limites de tempo](failover.md)

## Admissão e ativação

| Medida | Publicação | Rollback |
| --- | ---: | ---: |
| Imagem de destino, prefixo SHA-256 | `fe84c6be5b10` | `12bb7224e07e` |
| Webhook de mutação do Sigstore | 3,597 ms | 2,895 ms |
| Webhook de validação do Sigstore | 8,716 ms | 7,050 ms |
| **Tempo nos dois webhooks no teste de admissão** | **12,314 ms** | **9,945 ms** |
| Pedido de admissão completo no API server, dry-run | 15,181 ms | 12,412 ms |
| Aplicação real do Deployment no API server | 12,547 ms | 21,117 ms |
| Início da operação até à primeira resposta correta da versão de destino | 8,596 s | 9,543 s |
| Início da operação até à retirada da versão de origem | 13,583 s | 14,626 s |

O [processo de publicação](../supply-chain/src/deploy.py) pede ao API server para admitir um Deployment de prova em dry-run. O namespace `proxy` estava protegido e a política tinha `failurePolicy=Fail`. Em cada prova, os contadores de `apiserver_admission_webhook_admission_duration_seconds` para `policy.sigstore.dev` aumentaram exatamente uma vez por webhook na operação `CREATE`. Os tempos são diferenças das somas em segundos, convertidas em milissegundos. Os totais foram calculados antes do arredondamento.

A linha do pedido completo inclui os dois webhooks. A aplicação real é outra operação. Os tempos de ambas vêm de `apiserver_request_duration_seconds`, com um único `APPLY` de Deployment por medição, distinguindo o campo `dry_run`. A publicação criou uma revisão e o rollback reutilizou um Deployment que estava a zero réplicas. A aplicação real pode beneficiar da cache da verificação anterior. Estes valores não isolam o custo criptográfico do Cosign.

A duração da operação inclui a prova de admissão, a instalação, a prontidão, duas verificações da média, a alteração do seletor do Service e a espera de 4 s antes de reduzir a versão de origem a zero réplicas. Inclui também a recolha de métricas e registos durante a operação. A construção e a assinatura ocorreram antes da medição. O serviço anterior continuou disponível enquanto a nova instância arrancava.

## Continuidade dos pedidos

Mantivemos o proxy em `random`, o limite de 5 pedidos/s por IP e o tráfego habitual. O gerador abriu uma ligação a cada segundo para `GET /average`, com limite de 3 s. Cada resposta foi cruzada por `X-Request-ID` com o registo do pod e com a imagem de cada revisão. O Storage manteve três leituras com soma de 76,25 °C. As 54 respostas devolveram HTTP 200 e 25,42 °C sem cache. A latência mediana foi de 6,765 ms e o p95 de 11,365 ms.

| Intervalo | Pedidos do gerador | Perdas do gerador | Todos os registos de `/average` nos proxies |
| --- | ---: | ---: | --- |
| Publicação | 13 | 0 | 27 HTTP 200 |
| Rollback | 15 | 0 | 30 HTTP 200 |
| Antes, entre e depois das operações | 26 | 0 | 52 HTTP 200 e 1 HTTP 429 |
| **Total** | **54** | **0** | **109 HTTP 200 e 1 HTTP 429** |

Os totais dos proxies incluem o gerador, os clientes habituais e as verificações internas. Cada pedido do gerador foi atribuído pelo instante de envio e cada registo do proxy pelo instante de conclusão. A versão original serviu os primeiros 15 pedidos do gerador, a versão corrigida serviu os 24 seguintes e a versão restaurada serviu os últimos 15.

O Go devolveu HTTP 429 às 17:53:26 UTC, após a publicação e antes do rollback. O cliente habitual registou `http_error` no mesmo instante e voltou a `success` cerca de 2 s depois. O cliente só regista mudanças de estado, sem ID, pelo que a associação é temporal. Durante o arranque da revisão restaurada, uma sonda de `/healthz` recebeu 503 antes da mudança de rota. Essa sonda fica fora de `/average`.

**Limites.** Uma tentativa preliminar a 2 pedidos/s recebeu um HTTP 429 em nove pedidos antes de qualquer troca. O ensaio completo decorreu a 1 pedido/s, sem desligar o limite. Foi feita uma publicação e um rollback. Esta cadência pode não detetar interrupções inferiores a um segundo. Os dados brutos ficaram no arquivo local `publication-20261229`.

## Indisponibilidade do Sigstore

Num ensaio separado, **o K3s bloqueou as 46 tentativas de criação enquanto o verificador esteve indisponível**. O proxy que já estava em serviço continuou a responder na porta `30503`. A primeira criação bem-sucedida ocorreu **21,821 s após o pedido de reposição**. [Registo das tentativas de admissão](sigstore.csv).

### Como se confirmou o bloqueio

1. Criámos no namespace `proxy` um Deployment temporário com o proxy assinado `fe84c6be5b10`, sem Service e com zero réplicas. O API server aceitou a criação real. Removemos o objeto para poder repetir o mesmo pedido.
2. Reduzimos o Deployment `policy-controller-webhook` de uma réplica para zero no namespace `cosign-system`. Mantivemos os dois webhooks com `failurePolicy=Fail`. Após observar zero destinos prontos para o Service `webhook`, repetimos a criação aos 1, 5 e 9 s. O K3s bloqueou as três tentativas e confirmámos a ausência do objeto.
3. Aos 12 s, pedimos a reposição da réplica e repetimos a criação a cada 500 ms. As primeiras 43 tentativas falharam. A seguinte criou o Deployment com o mesmo manifesto do controlo inicial. Removemos o objeto de teste.

Todos os bloqueios ocorreram na chamada ao webhook de mutação `policy.sigstore.dev`, com a indicação `no endpoints available for service "webhook"`. O K3s interrompeu a admissão antes de validar a assinatura. Após a recuperação, as quatro imagens em serviço passaram na verificação e o teste em dry-run de uma imagem do proxy assinada pela autoridade de Analytics foi rejeitado pelo motivo esperado.

### Recuperação e continuidade

| Medida | Tempo observado |
| --- | ---: |
| Pedido de reposição até ao último bloqueio observado | 21,297 s |
| Pedido de reposição até ao primeiro destino pronto do webhook | 21,651 s |
| Pedido de reposição até à primeira criação aceite | 21,821 s |
| Primeiro registo de zero destinos prontos até à criação aceite, incluindo 12 s de paragem | 33,821 s |

O verificador tinha `initialDelaySeconds=20` e `periodSeconds=1` na sonda de prontidão. A espera inicial explica grande parte do intervalo observado. Os tempos incluem a cadência de medição e a execução de `kubectl` via Incus. No CSV, o instante zero corresponde ao início do comando de reposição. Os valores negativos identificam as tentativas anteriores.

| Fase | Pedidos corretos do gerador | Total HTTP 200 no proxy, incluindo o gerador |
| --- | ---: | ---: |
| Antes de observar zero destinos prontos | 6/6 | 11 |
| Verificador parado | 12/12 | 23 |
| Reposição até à primeira criação aceite | 22/22 | 41 |
| Após a recuperação | 6/6 | 11 |
| **Total** | **46/46** | **86** |

O gerador enviou um pedido por segundo com o limite de 5 pedidos/s ativo. Cruzámos cada ID com o registo do proxy. Os 46 pedidos devolveram 25,42 °C sem cache. Nos 34 pedidos entre a ausência de destinos e a primeira admissão aceite, o p95 foi de 9,24 ms. Os 86 registos de `/average` no proxy foram HTTP 200. Os pods do proxy, Flask, Go e Rust conservaram os mesmos identificadores, imagens e contadores de reinícios.

Este ensaio cobre uma indisponibilidade do verificador com os serviços existentes saudáveis. Os dados brutos ficaram no arquivo local `sigstore-20261229`. O ensaio seguinte inclui a perda de um pod.

## Falha simultânea do Sigstore e do Flask

**O cliente não perdeu pedidos.** O K3s bloqueou a criação do substituto enquanto o verificador esteve indisponível. No ensaio com encerramento curto, o MTD passou de Flask para Rust aos **2,19 s** e voltou a considerar o Flask elegível aos **40,22 s**. O serviço continuou a responder durante a recuperação. [Medições dos dois ensaios](combined.csv).

### Continuidade e recuperação

| Medida | Encerramento habitual (30 s) | Encerramento curto (1 s) |
| --- | ---: | ---: |
| Destino e motivo da troca | Go, temporizador | Rust, falha |
| Mudança de rota | 15,919 s | 2,189 s |
| Primeira resposta correta do novo destino no gerador | 16,074 s | 3,109 s |
| Intervalo entre a última resposta do Flask e a primeira da alternativa | 0,997 s | 0,997 s |
| Criações de pod bloqueadas pelo Sigstore | 13 | 12 |
| Primeira prova de admissão aceite após a falha | 32,320 s | 33,194 s |
| Primeiro registo do pod substituto | 33,695 s | 33,096 s |
| Novo pod observado em estado `Ready` | 37,549 s | 36,997 s |
| Readmissão do Flask pelo MTD | 40,737 s | 40,216 s |
| Perdas do gerador | 0/53 | 0/53 |
| Respostas HTTP 200 em `/average` no proxy, incluindo o gerador | 99/99 | 99/99 |

O instante zero é o início do comando de remoção do pod. Os tempos incluem a execução do comando e o encerramento. **Os 2,189 s até à troca não representam uma interrupção de 2,189 s.** No segundo ensaio, o cliente ainda recebeu uma resposta do Flask aos 2,112 s. A sonda seguinte encontrou a ligação recusada e o proxy registou `reason=failover`. O Rust respondeu ao pedido seguinte dentro da cadência normal do cliente.

No primeiro ensaio, o pod em `Terminating` continuou a responder. A troca para Go ocorreu por rotação agendada (`reason=timer`). A sonda só detetou a indisponibilidade do Flask aos 31,721 s, quando este já estava inativo. Por esse motivo, o segundo ensaio limitou a 1 s o prazo de encerramento apenas do pod retirado. O Deployment manteve a configuração original.

### Método e limites

- **Ambiente.** Usámos no K3s o proxy assinado `12bb7224e07e`, reposto pelo rollback, em `random` na porta `30503`. O limite de 5 pedidos/s manteve-se ativo. O gerador enviou um pedido por segundo com limite de 3 s. Os 106 IDs coincidiram com os registos do proxy. Todas as respostas do gerador devolveram 25,42 °C sem cache. A cadência pode omitir interrupções breves.
- **Falha.** Reduzimos o verificador a zero réplicas. Logo após confirmar a ausência de destinos prontos para o webhook, verificámos que o Flask estava ativo e removemos o seu único pod. Os eventos `FailedCreate` do ReplicaSet indicaram que o webhook `policy.sigstore.dev` não tinha destinos. A tabela usa o aumento do contador em cada ensaio. As provas em dry-run ficaram fora desta contagem.
- **Recuperação.** Pedimos uma réplica do Sigstore após 12 s sem destinos prontos. A partir desse pedido, a primeira prova de admissão aceite demorou 20,452 s e 21,321 s, respetivamente. A prova em dry-run e a observação do novo pod correram em paralelo, com intervalos de cerca de 0,5 s. O ReplicaSet pode criar o pod antes de a prova seguinte terminar. O K3s repôs automaticamente a mesma imagem assinada do Flask. Os pods do proxy, Go e Rust conservaram os identificadores e os contadores de reinícios. O MTD readmitiu o Flask após as verificações de saúde. A readmissão permite uma futura seleção da variante.
- **Monitorização.** O Prometheus emitiu o alerta `AnalyticsRateLimitRejections` nos dois ensaios. O contador `analytics_requests_total{status="429"}` recolhido através do proxy passou de 0 para 2 quando o destino mudou para Go. O Go já apresentava 2 antes de ambos os ensaios. A série não distingue as variantes e a regra interpretou a troca como um aumento. Os 198 registos de `/average` foram HTTP 200.

Houve uma execução por prazo de encerramento. As medições brutas, os eventos dos ReplicaSets e as séries do Prometheus ficaram no arquivo local `combined-20261229`.

## Alertas HTTP 429 durante as rotações

Em 29 de dezembro, substituímos o contador da variante ativa por `mtd_rate_limit_rejections_total{backend}` nas [regras do Compose](../monitoring/config/alerts.yml) e nas [duas regras do Incus](../infra/incus/bin/client-rules.py). O proxy conta cada resposta HTTP 429 a `/average` na variante que respondeu. Expõe todas as variantes em cada recolha, mesmo as inativas. As sondas internas e os pedidos diretos aos pods ficam fora desta contagem.

### Comparação em Compose isolado

O Prometheus avaliou em paralelo a regra antiga do Incus e a corrigida, ambas com janela de 1 minuto e condição mantida durante 15 s. A recolha e a avaliação ocorreram a cada 5 s. Antes de iniciar o proxy, enviámos sete pedidos diretamente ao Go para deixar duas rejeições no seu contador. Mantivemos o limite de cinco pedidos por segundo e a rotação `round-robin` a cada 30 s.

| Tempo aproximado | Observação | Regra antiga | Regra corrigida |
| --- | --- | --- | --- |
| 31 a 47 s | Flask para Go, contador antigo de 0 para 2 | Disparou | Inativa |
| 52 a 57 s | Seis pedidos ao proxy, cinco HTTP 200 e um HTTP 429 do Go | Já ativa | Pendente para Go |
| 61 a 72 s | Rust passou a responder | Ativa | Disparou para Go |
| 112 s | Sem novas rejeições | Inativa | Inativa |
| 121 a 137 s | Nova entrada no Go, contador antigo de 0 para 3 | Voltou a disparar | Inativa |

Os 54 IDs do gerador coincidiram com os registos do proxy. Houve 53 respostas HTTP 200 com a média esperada de 24 °C e uma HTTP 429. Só o contador do Go aumentou, de 0 para 1. A regra do Compose, sem espera de 15 s, já estava ativa para Go aos 57 s. A rejeição isolada não ativou `AnalyticsClientImpact`. Com séries simuladas no `promtool`, cinco rejeições distribuídas entre Go e Flask e latência média de 200 ms ativaram essa regra. O teste não enviou incidentes para o Wazuh.

### Verificação no K3s

Com o proxy assinado `814de34a4454` em `random`, observámos quatro rotações entre 18:18:06 e 18:19:50 UTC, de Flask para Go, Rust, Go e Flask. Os 95 pedidos a `/average` devolveram HTTP 200 (26 Flask, 50 Go, 19 Rust). Em sete recolhas a cada 15 s, a série antiga saltou duas vezes de 0 para 2. Os três contadores novos permaneceram a zero e nenhuma das duas regras entrou em estado pendente ou ativo. Os oito alvos do Prometheus estavam disponíveis.

Nesse ensaio, a rejeição deliberada ocorreu apenas no ambiente isolado. O K3s manteve o tráfego habitual. Os registos e as séries ficaram no arquivo local `ratelimit-20261229`.

### Entrega e resolução no Alertmanager

Em 29 de dezembro de 2026, com o proxy em `random` e o limite normal ativo no K3s, fizemos quatro leituras bem-sucedidas e parámos na primeira rejeição. O proxy registou HTTP 429 em Rust, numa tentativa, com o ID `d15115a027d14af98f35544530dd6e3f`. Consultámos as regras do Prometheus, a API `/api/v2/alerts` e os contadores do Alertmanager a cada segundo.

| Hora UTC | Prometheus · `AnalyticsRateLimitRejections` | Alertmanager |
| --- | --- | --- |
| 19:19:15 | Inativo no início do ensaio | Sem alertas ativos |
| 19:19:33 | Pendente para Rust | Ainda sem entrega |
| 19:19:47 | Em disparo | Alerta ativo, `backend=rust`, fingerprint `616890966e9a23cd`. Contador `firing` de 21 para 22 |
| 19:20:17 | Inativo | Alerta ausente. Contador `resolved` de 106 para 107 |

Observámos a entrega cerca de 32 s após o HTTP 429 e a resolução cerca de 30 s depois. O Alertmanager recebeu a resolução antes da expiração inicialmente prevista para as 19:23:47 UTC. O Prometheus registou zero erros e zero notificações descartadas no envio.

O recetor `discard` termina aqui o percurso deste aviso. O contador de notificações por webhook manteve-se em 2. A regra `AnalyticsClientImpact` não disparou. Este ensaio cobre a comunicação entre Prometheus e Alertmanager. Os recetores de Wazuh e correio usam `send_resolved: false` no Incus.

### Propagação do ID no Flask

Em Docker isolado, ligámos o proxy em Go em modo fixo ao Flask e ao Storage com SQLite temporário. Durante o ensaio, registámos o cabeçalho recebido nas duas aplicações. O ID `b2a62b029da72b9ae784958fbd311e13` coincidiu na resposta ao cliente, no JSON do proxy, na entrada do Flask e em `GET /stats`. A consulta devolveu HTTP 200 e 24 °C sem cache.

Noutro ensaio, quatro pedidos concorrentes chegaram ao Storage com os três IDs fornecidos e uma leitura sem ID. Um cabeçalho de controlo não foi reencaminhado. A resposta em cache e a rejeição HTTP 429 não geraram leituras adicionais.

No K3s, o Cosign assinou a imagem Flask `4ab3ddfbfcd7` após aprovação. Confirmámos que o ficheiro `analytics.py` instalado tem o mesmo SHA-256 do código testado. O proxy manteve a imagem `814de34a4454`, o modo `random` e a porta 30503. A revisão anterior do Flask ficou com zero réplicas. Para a repor, é preciso voltar a ativar essa revisão antes de repor a rota anterior do proxy. A instrumentação de teste do Storage ficou restrita ao Docker.

Após uma rotação para Flask, às 19:24:10 UTC, o pedido `b7594057f4ec5e3650bdd614d11415c5` devolveu HTTP 200 e 25,42 °C sem cache. O JSON do proxy indica `flask-4ab3ddfbfcd7.analytics.svc.cluster.local:5003`, uma tentativa e 5,413 ms. No K3s, a confirmação do ID abrange a resposta ao cliente e o registo do proxy.

### Correlação por réplica

Em 29 de dezembro, entre as 19:34:23 e as 19:35:10 UTC, enviámos 24 pares de pedidos concorrentes ao proxy `f345da188066` em `random`, com duas réplicas de cada variante e a quota normal. Os 48 pedidos devolveram HTTP 200 e 25,42 °C. Cruzámos cada ID da resposta com uma linha do proxy e uma linha de `GET /stats` no Storage. Para cada pod, comparámos o UID e o digest registados pelo proxy com `metadata.uid` e `status.containerStatuses[0].imageID` do K3s. As 48 comparações coincidiram.

| Variante | Prefixo do digest | Sufixo do pod e pedidos servidos | Total |
| --- | --- | --- | ---: |
| Flask | `363a025bae4e` | `b7z6k` (12), `26d5l` (8) | 20 |
| Go | `93f959d4ff84` | `9xjx4` (11), `j4jzf` (11) | 22 |
| Rust | `ddf5c166ebf8` | `n82jz` (3), `phpn7` (3) | 6 |

No Grafana, selecionámos o pedido `eef41d465ce1433522d406dced8b3ca9`. O painel mostrou `flask-363a025bae4e-67f56d5b55-26d5l`, UID `7fd027c6-228e-4cb4-a88c-5ba18745c6f2` e Storage `storage-84dcd77b67-pqt4l`. O Storage registou a leitura às 19:34:27,324 UTC e o proxy terminou a resposta às 19:34:27,328 UTC. O UID distingue a réplica mesmo depois de o número de pods voltar a um por variante.

Num primeiro ensaio, a escrita concorrente do Storage juntou eventos JSON na mesma linha. A versão local `7a179f32114c` serializa a escrita. Antes de repetir o ensaio no K3s, validámos 240 linhas JSON distintas em 240 leituras com 12 clientes locais. Num teste separado com cache ativa em Docker, cada variante devolveu uma média nova, duas em cache e um HTTP 429. Só os três pedidos com leitura nova indicaram confirmação do Storage.
