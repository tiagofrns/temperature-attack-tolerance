# Escalabilidade no K3s com rotação aleatória e sequencial

Em 29 de dezembro de 2026, os dois modos devolveram a média correta nos **13 500 pedidos** medidos, 6 750 por modo. O p95 foi menor em `round-robin` em sete das nove combinações. Em `random`, passar de uma para duas réplicas por variante reduziu o p95 com 50 clientes de 215,17 para 133,77 ms (37,8%). Com três, ficou nos mesmos 133,77 ms após arredondamento e o consumo médio de RAM subiu de 146,62 para 200,63 MiB.

[Comparação dos modos](scaling-modes.csv) · [Dados de random](scaling-random.csv) · [Blocos de cinco segundos](scaling-random-blocks.csv) · [Mudanças de destino](scaling-random-rotations.csv) · [Dados de round-robin](scaling.csv)

![p95 e distribuição dos pedidos iniciais por variante](scaling-modes.svg)

## Comparação do p95

Em `round-robin`, cada variante recebeu um terço dos pedidos em cada nível. Em `random`, a série com uma réplica passou de Flask para Go e voltou ao Flask. O Rust recebeu apenas sondas. Com duas réplicas e 20 clientes, o Go ficou sem pedidos do gerador. As diferenças de latência refletem também a escolha dos destinos.

| Clientes | Réplicas | Round-robin (ms) | Random (ms) | Variação | Flask / Go / Rust em random | p95 ponderado (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1 | 22,21 | 22,65 | +2,0% | 100 / 50 / 0 | n/d |
| 5 | 2 | 20,71 | 21,98 | +6,1% | 25 / 25 / 100 | 24,42 |
| 5 | 3 | 21,14 | 23,66 | +11,9% | 75 / 50 / 25 | 22,21 |
| 20 | 1 | 62,54 | 98,36 | +57,3% | 400 / 200 / 0 | n/d |
| 20 | 2 | 53,90 | 53,59 | -0,6% | 100 / 0 / 500 | n/d |
| 20 | 3 | 51,01 | 55,63 | +9,1% | 120 / 260 / 220 | 58,65 |
| 50 | 1 | 234,88 | 215,17 | -8,4% | 750 / 750 / 0 | n/d |
| 50 | 2 | 128,46 | 133,77 | +4,1% | 500 / 400 / 600 | 133,56 |
| 50 | 3 | 121,44 | 133,77 | +10,2% | 250 / 1000 / 250 | 156,72 |

A variação usa o p95 de `round-robin` como referência. As contagens indicam a **primeira tentativa** de cada pedido. Para verificar o efeito da distribuição, a última coluna recalcula o p95 de `random` atribuindo um terço do peso às observações de cada variante inicial. O tempo inclui as segundas tentativas. É uma estimativa descritiva. Se faltar uma variante, o valor fica indisponível.

## Latência e recursos em random

| Clientes | Réplicas | Corretas | 2.ª tentativa | Média (ms) | p50 (ms) | p99 (ms) | Máx. (ms) | CPU (mCPU) | RAM (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1 | 150/150 | 0 | 15,77 | 15,69 | 25,65 | 26,80 | 42,1 | 93,0 |
| 5 | 2 | 150/150 | 0 | 12,45 | 11,97 | 25,89 | 26,55 | 40,2 | 147,1 |
| 5 | 3 | 150/150 | 0 | 14,81 | 13,97 | 29,25 | 30,57 | 44,8 | 200,8 |
| 20 | 1 | 600/600 | 0 | 44,80 | 37,87 | 105,67 | 114,24 | 93,7 | 93,2 |
| 20 | 2 | 600/600 | 0 | 28,42 | 27,12 | 61,92 | 65,86 | 79,9 | 148,6 |
| 20 | 3 | 600/600 | 5 | 38,80 | 25,36 | 65,31 | 1215,94 | 77,1 | 201,3 |
| 50 | 1 | 1500/1500 | 0 | 92,60 | 66,71 | 230,82 | 316,90 | 191,0 | 92,9 |
| 50 | 2 | 1500/1500 | 0 | 72,33 | 65,36 | 151,55 | 160,38 | 170,3 | 146,6 |
| 50 | 3 | 1500/1500 | 10 | 64,99 | 50,20 | 166,94 | 1229,77 | 157,1 | 200,6 |

## Rotações e pedidos recuperados

O débito de respostas corretas acompanhou as cargas de 5, 20 e 50 pedidos/s. Nenhum cliente recebeu HTTP 429 ou excedeu os 3 s. Em `round-robin` houve nove rotações agendadas e todos os pedidos resultaram à primeira. Em `random` houve oito rotações agendadas e duas mudanças por falha. As dez mudanças têm 605 pedidos distintos nas rondas adjacentes. Uma ronda pertence a duas mudanças consecutivas.

| Réplicas por variante | Percurso observado em random | Mudanças por falha | Pedidos repetidos |
| ---: | --- | ---: | ---: |
| 1 | Flask → Go → Flask | 0 | 0 |
| 2 | Go → Rust → Flask → Rust | 0 | 0 |
| 3 | Go → Rust → Go → Flask → Rust → Go | 2 | 15 |

Com três réplicas, o proxy atingiu o prazo de 1,2 s na tentativa inicial para Rust em duas rondas. Passou para Go e repetiu dez pedidos com 50 clientes e cinco com 20 clientes. Os 15 IDs coincidiram com respostas HTTP 200 do Go, com tempos totais de **1 211 a 1 230 ms**. Em cada grupo representaram menos de 1% das observações. Por isso, o p99 não mostra a dimensão deste atraso. Não provocámos falhas e os registos não isolam a causa dos atrasos.

### Distribuição nos pods

Os contadores HTTP de cada pod incluem as sondas funcionais e podem registar tentativas que o proxy já deixou de aguardar. A tabela de latência conta uma única resposta final por pedido do gerador.

| Réplicas por variante | Flask | Go | Rust |
| ---: | --- | --- | --- |
| 1 | 1 258 | 1 008 | 8 |
| 2 | 303 / 330 | 216 / 217 | 656 / 552 |
| 3 | 146 / 149 / 158 | 437 / 476 / 420 | 151 / 221 / 133 |

**Para a demonstração**, duas réplicas por variante em `round-robin` permitem mostrar as três implementações numa ordem previsível. Com 50 clientes, o p95 foi de 128,46 ms e a RAM média de 147,72 MiB. Em `random`, a mesma configuração teve 133,77 ms e 146,62 MiB. O ensaio mediu desempenho e continuidade. Não avaliou a eficácia de segurança da imprevisibilidade.

## Método e limites

Repetimos o [ensaio de escalabilidade em round-robin](scaling.md) com o mesmo pod de Storage, as mesmas imagens assinadas e os mesmos limites por pod (500 mCPU e 128 MiB). Para cada configuração, confirmámos a mesma sequência de 90 rondas e o mesmo número de clientes em cada ronda. O teste decorreu pela ordem de três, duas e uma réplica por variante, com um único proxy de teste. A quota de cinco pedidos por segundo ficou desativada apenas nas variantes temporárias.

O [proxy](../apps/proxy/rotation.go) em `random` escolhe uma variante saudável ao arrancar. A cada 20 a 40 segundos escolhe outra variante saudável, se disponível. Uma falha pode antecipar a troca. O modo `round-robin` muda de variante a cada 30 segundos seguindo uma ordem fixa. Em ambos os casos, o Service do K3s distribui as ligações entre as réplicas da variante selecionada.

Cada série teve dez pedidos de aquecimento excluídos dos totais. Os clientes abriram uma ligação por pedido e validaram a média de 25,42 °C sem cache, o destino e o modo. Cruzámos cada ID com a resposta final registada no proxy e, quando houve repetição, com a primeira tentativa. O p95 corresponde à posição ordenada arredondada para cima. As medições de CPU e RAM abrangem todos os pods Analytics de teste, o proxy temporário e o Storage partilhado com a monitorização habitual. As colunas por variante no CSV de resultados indicam quem respondeu ao cliente.

Uma série por configuração mede as sequências sorteadas nesse intervalo. O efeito da rotação, a distribuição de pedidos, a atividade do nó e o número de réplicas variam em conjunto. O ensaio não mede a capacidade máxima nem permite concluir qual dos modos será mais rápido em geral.

Os pedidos e as amostras estão no arquivo local `scale-random-20261229/perf-359f4478`. A referência anterior está em `scale-20261229/perf-09790e03`.
