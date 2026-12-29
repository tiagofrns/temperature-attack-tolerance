# Desempenho de `GET /average` · 29 de dezembro de 2026

A campanha compara seis percursos. As 60 execuções iniciais cobriram o Flask direto, o proxy fixo em Flask e as duas rotações automáticas. As 30 execuções seguintes usaram o mesmo proxy em `static`, fixo em Go ou Rust, com as mesmas imagens e limites de recursos por serviço da campanha inicial.

**8 712 respostas corretas em 8 712 pedidos medidos** nas 90 execuções válidas, com 8 280 no Compose e 432 no K3s. Os dois novos destinos fixos acrescentaram 2 904 pedidos. As instâncias de teste usaram `ANALYTICS_RATE_LIMIT_ENABLED=false`, confirmado pela métrica `analytics_rate_limit_per_second`. O limite do laboratório manteve-se ativo.

[Escalabilidade em round-robin](scaling.md) · [Random e round-robin](scaling-random.md) · [Dados das repetições](runs.csv) · [Arranques e rotações](rotations.csv) · [Tolerância a falhas sob carga](failover.md) · [Publicação assinada e rollback](publication.md)

## O que muda quando o destino é fixo

Com 20 clientes a cada segundo no Compose, cada percurso completou 600 pedidos corretos. O p95 foi de **32,80 ms no Rust**, 41,46 ms no Go e 91,41 ms no Flask atrás do mesmo proxy. Em relação ao Flask fixo, a redução observada foi de 64,1% no Rust e 54,6% no Go.

- O p95 do Rust ficou 20,9% abaixo do Go nessa carga. Os p95 individuais variaram de 29,17 a 36,50 ms no Rust e de 30,08 a 70,08 ms no Go. No p99 agregado, o Go ficou à frente com 74,03 ms, contra 89,39 ms no Rust.
- Nessa mesma carga, o Go fixo consumiu menos CPU e memória do que o Rust fixo. Os totais médios do percurso foram 63,94 mCPU e 44,12 MiB no Go, contra 72,89 mCPU e 53,92 MiB no Rust.
- Com um cliente no Compose, o Go registou três pedidos acima de 50 ms, todos na primeira repetição. O p95 agregado subiu para 78,95 ms em 30 pedidos. As outras duas repetições tiveram p95 de 12,00 e 6,89 ms. Os picos foram mantidos.
- No K3s, com um cliente a cada 0,5 s, o p95 foi menor no Go fixo (9,60 ms) do que no Flask fixo (15,01 ms) e no Rust fixo (24,46 ms). Cada um teve 72 respostas corretas. O Rust variou de 7,96 a 30,26 ms entre repetições. A ordem dos resultados depende da carga e do ambiente.

## O que a rotação explica

O p95 agregado de `round-robin` foi de 43,49 ms e o de `random` foi de 106,79 ms com 20 clientes a cada segundo. Separar os pedidos pelo destino mostra que a própria latência de uma variante variou entre séries. Entre os 600 pedidos de `random`, os 55 que ultrapassaram 100 ms foram atendidos pelo Flask.

A tabela apresenta o p95 em milissegundos e o número de pedidos de cada subconjunto entre parênteses. Os percentis agregados são calculados sobre as respostas individuais.

| Destino efetivo | Fixo | `round-robin` | `random` |
| --- | ---: | ---: | ---: |
| Flask | 91,41 (600) | 51,70 (280) | 115,76 (180) |
| Go | 41,46 (600) | 22,76 (120) | 31,23 (220) |
| Rust | 32,80 (600) | 20,85 (200) | 32,51 (200) |

O `round-robin` recebeu mais respostas do Flask do que o `random` e, ainda assim, teve um p95 inferior. A proporção de pedidos por variante, por si só, não explica a diferença. As séries decorreram em momentos diferentes no mesmo anfitrião. Com estas medições, não é possível atribuir a redução de latência ao algoritmo de rotação.

## Como ler as tabelas

A latência está em milissegundos. A última coluna conta os pedidos medidos por destino. A primeira seleção de cada proxy é o arranque e não conta como rotação. No CSV, `mode` identifica o modo e `fixed_backend` indica o destino quando o modo é `static`.

## Docker Compose

![Latência p95 e variação entre as três repetições](latency.svg)

### 1 cliente a cada 1 s

| Rota | Corretas | Corretas/s | p50 | p95 | p99 | p95 mín. a máx. | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flask direto | 30/30 | 1,00 | 7,21 | 9,75 | 10,02 | 9,47 a 10,02 | 7,3 | 70,6 | 30 / 0 / 0 |
| Fixo em Flask | 30/30 | 1,00 | 9,41 | 14,41 | 14,51 | 11,29 a 14,51 | 14,1 | 62,5 | 30 / 0 / 0 |
| Fixo em Go | 30/30 | 1,00 | 5,77 | 78,95 | 82,37 | 6,89 a 82,37 | 7,6 | 42,2 | 0 / 30 / 0 |
| Fixo em Rust | 30/30 | 1,00 | 5,18 | 7,09 | 8,70 | 6,13 a 8,70 | 6,9 | 46,2 | 0 / 0 / 30 |
| `round-robin` | 30/30 | 1,00 | 4,65 | 12,07 | 12,99 | 4,03 a 12,99 | 13,9 | 87,5 | 20 / 10 / 0 |
| `random` | 30/30 | 1,00 | 7,51 | 12,98 | 14,45 | 12,43 a 14,45 | 16,8 | 71,6 | 18 / 2 / 10 |

### 5 clientes a cada 1 s

| Rota | Corretas | Corretas/s | p50 | p95 | p99 | p95 mín. a máx. | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flask direto | 150/150 | 5,00 | 11,77 | 27,48 | 28,73 | 21,44 a 28,06 | 28,9 | 71,4 | 150 / 0 / 0 |
| Fixo em Flask | 150/150 | 5,00 | 16,86 | 24,49 | 28,78 | 21,69 a 28,61 | 39,2 | 64,2 | 150 / 0 / 0 |
| Fixo em Go | 150/150 | 5,00 | 7,69 | 13,49 | 19,42 | 11,47 a 17,32 | 18,4 | 42,5 | 0 / 150 / 0 |
| Fixo em Rust | 150/150 | 5,00 | 8,70 | 13,75 | 17,52 | 10,46 a 14,90 | 21,9 | 49,1 | 0 / 0 / 150 |
| `round-robin` | 150/150 | 5,00 | 6,22 | 17,89 | 22,54 | 8,86 a 21,39 | 25,6 | 87,5 | 50 / 20 / 80 |
| `random` | 150/150 | 5,00 | 12,63 | 24,04 | 35,75 | 13,73 a 32,68 | 39,0 | 70,3 | 75 / 25 / 50 |

### 20 clientes a cada 1 s

| Rota | Corretas | Corretas/s | p50 | p95 | p99 | p95 mín. a máx. | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flask direto | 600/600 | 20,00 | 42,05 | 128,85 | 138,21 | 119,19 a 131,60 | 114,3 | 71,5 | 600 / 0 / 0 |
| Fixo em Flask | 600/600 | 20,00 | 34,18 | 91,41 | 115,27 | 87,14 a 93,01 | 110,9 | 70,0 | 600 / 0 / 0 |
| Fixo em Go | 600/600 | 20,00 | 17,48 | 41,46 | 74,03 | 30,08 a 70,08 | 63,9 | 44,1 | 0 / 600 / 0 |
| Fixo em Rust | 600/600 | 20,00 | 16,46 | 32,80 | 89,39 | 29,17 a 36,50 | 72,9 | 53,9 | 0 / 0 / 600 |
| `round-robin` | 600/600 | 20,00 | 16,69 | 43,49 | 55,52 | 20,85 a 47,49 | 73,3 | 86,2 | 280 / 120 / 200 |
| `random` | 600/600 | 20,00 | 24,09 | 106,79 | 116,41 | 31,29 a 115,71 | 96,6 | 83,6 | 180 / 220 / 200 |

### 20 clientes a cada 1,5 s

| Rota | Corretas | Corretas/s | p50 | p95 | p99 | p95 mín. a máx. | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flask direto | 600/600 | 13,33 | 35,89 | 115,23 | 122,38 | 58,22 a 117,98 | 66,3 | 69,7 | 600 / 0 / 0 |
| Fixo em Flask | 600/600 | 13,33 | 34,71 | 98,15 | 105,12 | 84,26 a 101,86 | 79,0 | 63,4 | 600 / 0 / 0 |
| Fixo em Go | 600/600 | 13,33 | 16,71 | 41,51 | 70,48 | 25,25 a 61,71 | 43,1 | 44,5 | 0 / 600 / 0 |
| Fixo em Rust | 600/600 | 13,33 | 13,75 | 30,18 | 63,12 | 26,61 a 58,46 | 40,4 | 49,9 | 0 / 0 / 600 |
| `round-robin` | 600/600 | 13,33 | 14,65 | 37,81 | 57,09 | 22,79 a 52,84 | 47,5 | 85,7 | 60 / 400 / 140 |
| `random` | 600/600 | 13,33 | 22,90 | 111,43 | 127,29 | 28,89 a 118,79 | 61,0 | 80,3 | 200 / 400 / 0 |

Sequências observadas durante a execução completa de cada modo, incluindo o aquecimento.

- `round-robin` · Flask → Go → Rust → Flask → Go → Rust.
- `random` · Rust → Flask → Go → Flask → Go → Flask → Go.

## K3s

Um cliente abriu uma ligação a cada 0,5 s. A carga adicional dos monitores sobre o Storage partilhado está incluída nos recursos.

| Rota | Corretas | Corretas/s | p50 | p95 | p99 | p95 mín. a máx. | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flask direto | 72/72 | 2,00 | 8,57 | 13,01 | 14,97 | 11,12 a 13,04 | 19,7 | 81,2 | 72 / 0 / 0 |
| Fixo em Flask | 72/72 | 2,00 | 10,73 | 15,01 | 39,36 | 12,75 a 24,47 | 27,0 | 88,8 | 72 / 0 / 0 |
| Fixo em Go | 72/72 | 2,00 | 4,99 | 9,60 | 14,36 | 7,02 a 10,35 | 18,1 | 43,2 | 0 / 72 / 0 |
| Fixo em Rust | 72/72 | 2,00 | 8,95 | 24,46 | 61,05 | 7,96 a 30,26 | 23,0 | 38,3 | 0 / 0 / 72 |
| `round-robin` | 72/72 | 2,00 | 8,87 | 14,00 | 15,96 | 9,15 a 15,81 | 25,8 | 95,5 | 46 / 26 / 0 |
| `random` | 72/72 | 2,00 | 9,94 | 16,48 | 20,07 | 10,64 a 16,62 | 29,2 | 96,3 | 29 / 43 / 0 |

Sequências observadas durante a execução completa de cada modo, incluindo o aquecimento.

- `round-robin` · Flask → Go.
- `random` · Go → Flask.

## Comparação com 26 de dezembro

As duas campanhas têm o mesmo número de pedidos por série. A tabela compara o Flask direto e o proxy fixo em Flask. Só estes percursos foram medidos nas duas datas.

| Ambiente | Rota | Clientes | Intervalo (s) | Pedidos | HTTP 429 antes | HTTP 429 agora | p95 antes (ms) | p95 agora (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Compose | Flask direto | 1 | 1,0 | 30 | 0 | 0 | 10,48 | 9,75 |
| Compose | Flask direto | 5 | 1,0 | 150 | 0 | 0 | 24,32 | 27,48 |
| Compose | Flask direto | 20 | 1,0 | 600 | 19 | 0 | 137,50 | 128,85 |
| Compose | Flask direto | 20 | 1,5 | 600 | 0 | 0 | 120,13 | 115,23 |
| Compose | Fixo em Flask | 1 | 1,0 | 30 | 0 | 0 | 11,36 | 14,41 |
| Compose | Fixo em Flask | 5 | 1,0 | 150 | 0 | 0 | 25,85 | 24,49 |
| Compose | Fixo em Flask | 20 | 1,0 | 600 | 30 | 0 | 121,67 | 91,41 |
| Compose | Fixo em Flask | 20 | 1,5 | 600 | 0 | 0 | 128,72 | 98,15 |
| K3s | Flask direto | 1 | 0,5 | 72 | 0 | 0 | 9,00 | 13,01 |
| K3s | Fixo em Flask | 1 | 0,5 | 72 | 2 | 0 | 10,27 | 15,01 |

## Método e limites

Cada linha agrega três repetições da mesma carga. O gerador abre uma ligação HTTP por pedido, lê o corpo completo e usa um tempo limite de 3 s. Conta como correta uma resposta HTTP 200 com a média esperada em modo normal, sem cache nem fallback. Pelo proxy, exige ainda o modo, a variante e o identificador do pedido. Os 7 260 identificadores dos pedidos medidos pelo proxy foram cruzados com os destinos nos registos. O modo fixo foi confirmado pelo cabeçalho `X-MTD-Mode` e o destino por `X-MTD-Backend`. O gerador foi refeito a partir dos parâmetros e dados brutos da campanha anterior.

O aquecimento fica fora dos totais. A primeira tentativa da campanha original foi interrompida e repetida desde o início. Na extensão, um pedido de aquecimento do Rust com cinco clientes excedeu os 3 s. O proxy registou HTTP 502 e a primeira ronda medida começou 1,02 s depois do previsto. Foi repetido o bloco completo, incluindo o aquecimento. A tabela usa a repetição, com 50 respostas corretas nos 50 pedidos medidos. Os dados originais ficaram arquivados. Com o bloco atrasado o p95 agregado seria de 11,49 ms em vez de 13,75 ms. Os picos de latência sem atraso no arranque das rondas foram mantidos.

- **Compose.** SQLite temporário com 20, 24 e 28 °C. Média esperada de 24 °C. Cada repetição teve duas rondas de aquecimento e dez rondas medidas. Os clientes de cada ronda arrancaram em simultâneo. Cada contentor teve um limite de 0,5 CPU e 128 MiB.
- **K3s.** O sensor ficou parado. As três leituras existentes totalizavam 76,25 °C e davam uma média de 25,42 °C. Cada repetição teve quatro pedidos de aquecimento e 24 medidos. O gerador correu no nó de controlo e acedeu por ClusterIP a pods temporários com as imagens assinadas. O serviço habitual manteve o NodePort 30503 e o limite ativo.
- **Rotação.** O acesso direto usa Flask. No modo `static`, o proxy usa apenas uma variante por ensaio, indicada na coluna `fixed_backend` dos CSV. Os dois modos automáticos mantêm Flask, Go e Rust disponíveis. O temporizador do `round-robin` é de 30 s. O `random` escolhe outra variante saudável após 20 a 40 s. Os modos automáticos correram sem reinício entre repetições. No Compose, a ordem das cargas variou entre repetições. Uma série curta pode decorrer toda na mesma variante.
- **Métricas.** Os percentis em milissegundos usam a posição superior mais próxima de p × N nas latências corretas, sem aquecimento. O intervalo mostra os extremos dos três p95 individuais. O débito divide os acertos pela duração programada das rondas medidas, incluindo o último intervalo. As sondas ficam fora dos totais de pedidos.
- **Recursos.** A CPU resulta da diferença de `usage_usec` do cgroup por tempo decorrido. 1 000 mCPU correspondem a um núcleo. A RAM é a média de `memory.current`, incluindo cache. Os totais somam o Storage, as variantes disponíveis e o proxy quando presente. A leitura ocorreu uma vez por ronda no Compose e aproximadamente a cada 250 ms no K3s.

Em 26 de dezembro, o limite era de 25 pedidos/s por IP no Compose e de 5 no K3s. Mudaram também as imagens, a atividade do anfitrião e, no K3s, o percurso de rede e a recolha de recursos. Os números das duas datas servem de referência histórica. Não permitem isolar o efeito do limitador na latência.

Estas medições mostram o comportamento sob carga programada numa só máquina. A mistura de implementações e a quantidade de serviços ativos variam entre modos. Os ensaios fixos comparam implementações completas, incluindo os servidores HTTP. Para isolar o custo de rotação seria preciso igualar a distribuição dos destinos e os recursos ativos, alternando a ordem dos ensaios. A [campanha de escalabilidade horizontal](scaling.md) mede o efeito de replicar as três variantes sob a mesma sequência de rotações. A capacidade máxima ficou por determinar. A duração da admissão foi medida durante a [publicação e o rollback no K3s](publication.md).

A [campanha de tolerância a falhas](failover.md) mede separadamente os pedidos perdidos e a recuperação. Mantém a carga média de 20 pedidos/s, distribuindo os pedidos a intervalos de 50 ms para localizar a primeira resposta correta após a falha.
