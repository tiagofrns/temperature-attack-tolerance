# Escalabilidade horizontal com o MTD ativo no K3s

Em 29 de dezembro de 2026, replicámos Flask, Go e Rust em conjunto. **Com 50 clientes, a segunda réplica por variante reduziu o p95 em 45,3%**, de 234,88 para 128,46 ms. A terceira reduziu-o mais 5,5%, para 121,44 ms, e aumentou a RAM média de 147,72 para 190,28 MiB.

[Comparação com random](scaling-random.md) · [Resultados por carga](scaling.csv) · [Blocos de cinco segundos](scaling-blocks.csv) · [Rondas antes e depois de cada troca](scaling-rotations.csv) · [Campanha anterior](README.md)

![p95 por número de réplicas com 5, 20 e 50 clientes](scaling.svg)

## Resultados

Validámos **6 750 pedidos em 6 750**, com 2 250 por configuração. Todos devolveram 25,42 °C à primeira tentativa. O débito acompanhou a carga programada nas nove combinações. Os quatro indicadores de latência estão em milissegundos. A coluna de réplicas indica a quantidade por variante.

| Clientes | Réplicas | Corretas | Corretas/s | Média | p50 | p95 | p99 | CPU (mCPU) | RAM (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1 | 150/150 | 5 | 13,24 | 12,49 | 22,21 | 23,19 | 34,7 | 95,9 |
| 5 | 2 | 150/150 | 5 | 12,90 | 12,63 | 20,71 | 21,85 | 33,5 | 148,8 |
| 5 | 3 | 150/150 | 5 | 13,67 | 12,99 | 21,14 | 24,14 | 40,4 | 191,9 |
| 20 | 1 | 600/600 | 20 | 29,44 | 25,69 | 62,54 | 77,26 | 74,2 | 96,0 |
| 20 | 2 | 600/600 | 20 | 30,23 | 28,08 | 53,90 | 84,51 | 76,9 | 149,1 |
| 20 | 3 | 600/600 | 20 | 29,47 | 28,46 | 51,01 | 55,75 | 83,0 | 192,6 |
| 50 | 1 | 1500/1500 | 50 | 80,78 | 55,15 | 234,88 | 269,91 | 171,2 | 95,6 |
| 50 | 2 | 1500/1500 | 50 | 69,34 | 59,38 | 128,46 | 170,66 | 175,2 | 147,7 |
| 50 | 3 | 1500/1500 | 50 | 68,93 | 62,32 | 121,44 | 132,02 | 172,3 | 190,3 |

## Distribuição por variante e por réplica

A tabela compara o p95 com 50 clientes. As contagens de cada pod abrangem os três níveis de carga e incluem as sondas funcionais a `/average`. Foram obtidas pela diferença dos contadores de cada pod, separadamente dos pedidos medidos no cliente.

| Variante | Réplicas | p95 com 50 clientes (ms) | Respostas por pod, incluindo sondas |
| --- | ---: | ---: | --- |
| Flask | 1 | 251,08 | 758 |
| Flask | 2 | 159,66 | 372 / 386 |
| Flask | 3 | 125,94 | 247 / 260 / 251 |
| Go | 1 | 118,90 | 758 |
| Go | 2 | 113,55 | 427 / 331 |
| Go | 3 | 114,21 | 224 / 232 / 302 |
| Rust | 1 | 122,80 | 758 |
| Rust | 2 | 107,85 | 374 / 384 |
| Rust | 3 | 115,47 | 287 / 290 / 181 |

O Flask teve a maior redução do p95. Com uma réplica e 50 clientes, o respetivo cgroup registou 21 períodos de limitação de CPU durante os blocos medidos. Com duas e três réplicas, os totais do Analytics desceram para dois e um, respetivamente. Nessas duas configurações, o Storage registou 21 períodos de limitação em cada uma. A contagem vem de `nr_throttled` e mede períodos de limitação, não a sua duração. O Storage é um candidato a investigar antes de aumentar novamente as réplicas.

**Escolha para este laboratório.** Duas réplicas por variante oferecem um compromisso entre memória e p95 com 50 clientes. Quem priorizar o p99 pode preferir três, que reduziram esse valor de 170,66 para 132,02 ms. A mediana subiu de 55,15 para 62,32 ms entre uma e três réplicas. A melhoria concentrou-se nos pedidos mais lentos.

## Rotações sob carga

Cada série teve um ciclo completo de Flask para Go, Rust e de volta ao Flask. O MTD manteve a carga programada na mudança de destino. A troca de Flask para Go ocorreu com 20 clientes, a de Go para Rust com 50 e a de Rust para Flask com 5. Cada variante recebeu 50, 200 e 500 pedidos nos três níveis, respetivamente. A comparação agregada dá assim o mesmo peso às variantes para o mesmo nível de carga.

As duas rondas adjacentes a cada uma das nove rotações totalizaram **450 respostas corretas em 450 pedidos**, já incluídas nos totais. As mudanças aconteceram entre rondas, sem pedidos medidos em trânsito nesse instante. A diferença de latência entre as rondas inclui a mudança de implementação. Não permite estimar isoladamente o custo da rotação.

## Como foi medido

O gerador correu no nó de controlo do K3s. Um único proxy Go em `round-robin` selecionou Flask, Go e Rust durante cerca de 30 s cada. Cada variante tinha um Service ClusterIP próprio e 1, 2 ou 3 pods prontos, conforme a configuração. O MTD decide a variante. O Service distribui as ligações pelas réplicas dessa variante. Como o proxy reutiliza ligações, a distribuição de pedidos pode ser desigual.

- **Isolamento.** Os pods temporários usaram as imagens assinadas do laboratório, com o proxy `814de34a4454`. Cada pod teve um limite de 500 mCPU e 128 MiB no mesmo nó de trabalho, com dois processadores lógicos e 896 MiB. O gerador acedeu ao ClusterIP do proxy de teste. As três variantes leram o mesmo Storage do laboratório através de `GET /stats`. O sensor permaneceu parado e as três leituras somavam 76,25 °C. A CPU e a memória do Storage incluem o tráfego habitual. A quota foi desativada apenas no Analytics de teste e confirmada via `/metrics`. O serviço habitual manteve o modo `random` na porta 30503.
- **Carga.** Cada série teve duas rondas de aquecimento de cinco pedidos, excluídas das medições. Seguiram-se 90 rondas, uma por segundo. Em cada ronda, 5, 20 ou 50 clientes sincronizados abriram uma ligação HTTP cada, com prazo de 3 s. Cada nível ocupou seis blocos de 5 s, com duas passagens por variante. Os pedidos chegaram em rajadas, não a intervalos uniformes.
- **Validação.** O gerador exigiu HTTP 200, média de 25,42 °C em modo normal, sem cache nem fallback, variante identificada e modo `round-robin`. Cruzámos os IDs com o estado HTTP, o destino e o digest configurado no proxy. Conferimos a imagem efetiva e os reinícios de cada pod no K3s.
- **Métricas.** A latência inclui a abertura de ligação e a leitura do corpo. Os percentis usam a posição ordenada arredondada para cima sobre todos os pedidos corretos do grupo. A CPU vem da diferença de `usage_usec` dividida pelo tempo de cada bloco. A RAM é a média de `memory.current`. Amostrámos os cgroups a cada 200 ms e somámos o proxy, o Storage e todos os pods Analytics do ensaio, incluindo as variantes em espera. O gerador ficou de fora.

## Limites e tentativas preliminares

O ensaio mediu a latência sob três cargas fixadas e a replicação do Analytics num único nó. O proxy e o Storage mantiveram uma instância cada. A rotação continuou a escolher **uma variante de cada vez**. Com três réplicas por variante havia nove pods Analytics, dos quais apenas os três da variante ativa recebiam pedidos do cliente em cada momento.

Houve uma série de 90 s por configuração, na ordem 3, 2 e 1 réplicas, com a mesma sequência de cargas. Os blocos pertencem à mesma execução. A ordem, a atividade do Ubuntu e o tráfego habitual podem influenciar os resultados. Não medimos a capacidade máxima, o escalonamento automático nem a distribuição por máquinas independentes. Em `random`, o tempo passado em cada variante pode mudar a distribuição das latências.

Antes da campanha final, usámos um Storage temporário. Com 50 clientes, o p95 foi de 234,50 ms com uma réplica e 121,33 ms com duas. A verificação de memória interrompeu o primeiro arranque com três réplicas antes da carga. Na tentativa seguinte, o runtime não conseguiu iniciar o proxy por falta de quota para criar um chaveiro de sessão do kernel. Repetimos todas as configurações com o Storage habitual em leitura, sem alterar as quotas. Os números preliminares ficam fora das tabelas e do gráfico.

O arquivo local `scale-20261229` conserva os registos, os geradores e a análise. A série final corresponde a `perf-09790e03`.
