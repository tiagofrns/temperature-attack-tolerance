# Tolerância a falhas do proxy MTD · 29 de dezembro de 2026

[18 ensaios após a correção](failover-timeouts.csv) · [18 ensaios iniciais](failover.csv) · [Desempenho sem falhas](README.md)

## Comparação antes e depois

Com o novo limite de tempo, os modos automáticos devolveram a média correta nos **4 800 pedidos**. Ao suspender uma variante, as perdas caíram de 281 para zero e a recuperação demorou cerca de metade do tempo. Em modo fixo, a falta de uma alternativa continuou a impedir a recuperação imediata.

Cada linha representa 1 200 pedidos por versão. Os tempos são medianas de três ensaios. A **recuperação** vai desde a falha até o cliente receber a primeira resposta correta de um pedido iniciado após a falha. A **readmissão** começa com a reposição do contentor e termina quando o proxy volta a considerá-lo elegível.

| Falha | Modo | Perdas antes | Perdas agora | Recuperação antes | Recuperação agora | Readmissão agora |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Paragem abrupta | Fixo em Flask | 608 | 651 | 10,203 s | 10,851 s | 4,688 s |
| Paragem abrupta | `round-robin` | 0 | 0 | 36,0 ms | 44,1 ms | 4,627 s |
| Paragem abrupta | `random` | 0 | 0 | 32,4 ms | 46,3 ms | 2,698 s |
| Suspensão | Fixo em Flask | 453 | 452 | 7,560 s | 7,497 s | 1,490 s |
| Suspensão | `round-robin` | 141 | 0 | 2,354 s | 1,206 s | 1,494 s |
| Suspensão | `random` | 140 | 0 | 2,360 s | 1,239 s | 1,503 s |

![Perdas e tempo até à primeira resposta correta antes e depois da alteração](failover-timeouts.svg)

### O que mudou no proxy

Antes, o transporte podia esperar 3,5 s pelos cabeçalhos e a operação completa dispunha de 5 s. O cliente desistia aos 3 s. Agora, o [proxy](../apps/proxy/main.go) limita cada tentativa de `/average` a **1,2 s**, incluindo ligação, cabeçalhos e corpo. O pedido tem um limite global de **2,5 s**. Quando a primeira tentativa expira, o proxy pode repetir a leitura noutra variante saudável com o mesmo ID. O cliente, as sondas e os temporizadores de rotação mantiveram os limites anteriores.

- **Suspensão.** O tempo mediano até à primeira resposta correta desceu 48,8% em `round-robin` e 47,5% em `random`. Os pedidos em curso puderam ser repetidos e os seguintes passaram a ir para a alternativa. Em `static`, os 141 timeouts e 312 erros HTTP 503 iniciais deram lugar a 452 erros HTTP 503. O cliente recebeu a indicação de indisponibilidade mais cedo, mas as perdas quase não mudaram.
- **Paragem abrupta.** Não houve perdas nos modos automáticos em nenhuma das campanhas. As medianas aumentaram 8,1 ms e 13,9 ms, diferenças inferiores aos 50 ms entre pedidos. Em `static`, a deteção continuou rápida (mediana de 28,9 ms), mas a readmissão do Flask após o arranque passou de 4,021 s para 4,688 s. Este atraso coincidiu com mais 43 perdas. Três repetições não permitem atribuir a variação do arranque ao novo limite.
- **Rotas.** Na segunda campanha, `round-robin` passou sempre de Flask para Go. Em `random`, as paragens produziram Flask → Rust, Go → Flask e Rust → Flask. As suspensões produziram Flask → Rust, Rust → Flask e Go → Rust. Cada par representa um ensaio. Não houve rotações por temporizador.

### Verificação da segunda campanha

Repetimos o [método inicial](#como-se-mediu) em Compose com a mesma ordem, os mesmos instantes programados, a mesma carga e os mesmos recursos. Apenas a imagem do proxy mudou. O maior atraso no envio foi de 3,4 ms. A versão assinada no K3s manteve-se em serviço.

Dos 7 200 pedidos, 6 097 receberam HTTP 200 com 24 °C sem cache e 1 103 receberam HTTP 503, todos em modo fixo. Houve zero timeouts do cliente, zero médias erradas e zero HTTP 429. Os 7 200 IDs foram cruzados com os registos do proxy. Das 154 segundas tentativas, 148 ocorreram nas suspensões e seis nas paragens abruptas. Todas tiveram sucesso e o cliente terminou a leitura em, no máximo, 1,215 s desde o envio original.

**Controlo sem falha.** Em três ensaios adicionais de 20 s à mesma cadência, os 1 200 pedidos tiveram resposta correta à primeira tentativa, sem retirada de variantes. O máximo observado foi de 18,6 ms. O Flask serviu `static` e `round-robin`, e o Rust serviu `random`. Este controlo curto não cobre o Go como destino ativo nem a lentidão simultânea de várias variantes por falha do Storage.

**Wazuh.** Os 36 eventos passaram novamente no `wazuh-logtest` em isolamento, com 12 comutações de nível 8, seis indisponibilidades de nível 14 e 18 readmissões de nível 5. A entrega em tempo real no K3s continua por validar. Os dados brutos e os controlos ficaram no arquivo local `failover-timeouts-20261229`.

## Campanha inicial

| Falha | Modo | Corretos | HTTP 503 | Timeouts | Perdidos | Recuperação do serviço | Readmissão |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Paragem abrupta | Fixo em Flask | 592 | 608 | 0 | 608 (50,7%) | 10,203 s | 4,021 s |
| Paragem abrupta | `round-robin` | 1 200 | 0 | 0 | 0 (0,0%) | 36,0 ms | 3,989 s |
| Paragem abrupta | `random` | 1 200 | 0 | 0 | 0 (0,0%) | 32,4 ms | 3,224 s |
| Suspensão | Fixo em Flask | 747 | 312 | 141 | 453 (37,8%) | 7,560 s | 1,504 s |
| Suspensão | `round-robin` | 1 059 | 0 | 141 | 141 (11,8%) | 2,354 s | 1,464 s |
| Suspensão | `random` | 1 060 | 0 | 140 | 140 (11,7%) | 2,360 s | 1,553 s |

![Perdas e tempo até à primeira resposta correta por cenário](failover.svg)

### Porque variaram as perdas na campanha inicial

**Paragem abrupta.** A ligação à variante terminou com erro de transporte. O [proxy](../apps/proxy/main.go) pôde repetir o GET noutra variante saudável. Em `static`, só o Flask era elegível. Os pedidos seguintes receberam HTTP 503 até o serviço voltar a passar as verificações.

**Suspensão.** A variante deixou de responder, mas as ligações ficaram abertas. O proxy verificava os destinos a cada 2 s e dava 1,5 s a cada sonda. O tempo até detetar a falha depende, por isso, do instante da suspensão. A mudança de destino protegeu os novos pedidos. Os pedidos já enviados à variante suspensa continuaram à espera. O cliente desistiu aos 3 s, antes do limite de 3,5 s que o proxy dava à chegada dos cabeçalhos. Por isso, a primeira resposta correta na nova rota pode chegar enquanto ainda há pedidos antigos pendentes.

**Rotas observadas.** Em `static`, o percurso foi sempre Flask → sem destino → Flask. Em `round-robin`, foi sempre Flask → Go. Em `random`, as três paragens produziram Flask → Go, Go → Rust e Rust → Go. Nas suspensões, as trocas foram Rust → Go, Flask → Rust e Rust → Flask. Cada par representa um ensaio independente.

O proxy registou 12 comutações por falha e nenhuma rotação por temporizador. Os dois modos automáticos evitaram perdas nas paragens abruptas e diferiram por um único pedido nas suspensões. A vantagem observada face ao modo fixo resulta da disponibilidade de outro destino saudável e da possibilidade de repetir a leitura. Estes dados não permitem escolher entre os dois algoritmos de rotação.

## Como se mediu

- **Carga.** Cada ensaio durou 20 s. O cliente programou uma ligação a cada 50 ms, mesmo com pedidos anteriores pendentes. São 400 pedidos por ensaio, três repetições por combinação de modo e falha. As sondas ficam fora dos totais. Na [campanha sem falhas](README.md) os 20 clientes arrancavam em simultâneo a cada segundo.
- **Ambiente.** Docker Compose local, com as mesmas imagens da campanha sem falhas e limites de 0,5 CPU e 128 MiB por contentor. O Storage temporário tinha 20, 24 e 28 °C. O limite de pedidos estava desativado apenas nas instâncias de teste, com valor zero confirmado em cada variante. O K3s continuou a servir o laboratório.
- **Preparação.** O proxy arrancou de novo em cada ensaio. A carga começou depois de o proxy admitir o Flask em `static` ou as três variantes nos modos automáticos. A ordem dos modos variou entre repetições.
- **Falha.** O cliente identificou a variante ativa por `/healthz`. Nas três repetições, o comando de paragem abrupta (`kill`) ou suspensão (`pause`) foi programado para 4,225, 4,875 ou 5,525 s após o início da carga. A reposição (`start` ou `unpause`) foi pedida 6 s depois. O CSV inclui o intervalo efetivo entre eventos Docker em `restore_event_ms`.
- **Perdas.** Um pedido conta uma vez pelo resultado no cliente. Uma resposta correta exige HTTP 200, 24 °C, modo normal, sem cache nem fallback, com modo MTD, destino e ID válidos. Um pedido que esgota o limite de 3 s conta como timeout, mesmo que o proxy registe um erro mais tarde. Uma segunda tentativa interna bem-sucedida conta como um único pedido correto. Não se mediu perda de pacotes.

### Relógios e eventos

| Campo do CSV | Início | Fim |
| --- | --- | --- |
| `detection_ms` | Evento Docker de falha | O proxy regista `backend_down` |
| `route_change_ms` | Evento Docker de falha | O proxy regista `route_change` por falha, incluindo a passagem para `none` em modo fixo |
| `first_correct_ms` | Evento Docker de falha | O cliente termina de ler a primeira resposta correta de um pedido iniciado após a falha, pela nova rota ou pelo Flask readmitido |
| `readmission_after_restore_ms` | Evento Docker de reposição | O proxy regista `recovery` para a variante que falhou |

Os tempos vêm do mesmo anfitrião. O intervalo até à primeira resposta inclui a espera pelo pedido seguinte e o processamento HTTP. Com um pedido a cada 50 ms, diferenças de poucos milissegundos entre modos não sustentam uma preferência. A readmissão exige [duas verificações consecutivas](../apps/proxy/health.go) com sucesso. Nos modos automáticos, uma variante readmitida pode voltar a ser escolhida numa rotação futura.

## Verificação da campanha inicial

Nos 18 ensaios, o cliente recebeu **5 858 respostas corretas, 920 erros HTTP 503 e 422 timeouts**. Não houve médias incorretas, respostas em cache ou erros HTTP 429. Os seis pedidos repetidos pelo proxy nas paragens abruptas em modo automático terminaram com sucesso. Todos os pedidos iniciados depois da primeira resposta correta após a comutação ou recuperação tiveram sucesso.

- **Cliente e proxy.** Os 6 778 pedidos com resposta HTTP foram cruzados por ID com os registos do proxy. Todas as respostas corretas tinham o destino esperado e `source=storage`. Para os 422 timeouts, o cliente não recebeu ID. Os registos restantes do proxy coincidiram por ordem e por instante de início, com diferença máxima de 2,3 ms. Os 281 registos HTTP 502 e 141 registos HTTP 503 correspondentes não foram somados às perdas do cliente.
- **Wazuh.** Os 36 eventos de encaminhamento foram reproduzidos em `wazuh-logtest` com o prefixo de registo do K3s. As 12 comutações ativaram a regra 100313 (nível 8), as seis indisponibilidades a 100314 (nível 14) e as 18 readmissões a 100312 (nível 5). A verificação cobre a classificação em isolamento. Não mede a entrega ao índice do Wazuh em tempo real.
- **Limites.** A campanha cobre a falha de uma variante de cada vez em Compose. O proxy e o Storage permaneceram disponíveis. O maior atraso no envio foi de 39,5 ms durante a indisponibilidade do Flask no terceiro ensaio de paragem em modo fixo. Nos restantes ensaios, o atraso máximo foi inferior a 1,5 ms. Os dados brutos, o gerador e os registos ficaram no arquivo local `failover-20261229`.

## Alertas reais no Wazuh

Em 29 de dezembro de 2026, verificámos a entrega dos eventos do proxy `814de34a4454` em modo `random` no K3s. Cruzámos a hora original, o tipo de evento, os destinos e o identificador do pod com os documentos do agente `k3s-node1` no índice `wazuh-alerts-4.x-2026.12.29`.

No primeiro ensaio, reduzimos o Rust a zero réplicas durante 8 s. O pod em encerramento continuou a responder até à substituição. Os 17 pedidos observados tiveram HTTP 200 e o Wazuh registou a rotação agendada. Não houve falha detetada.

No segundo ensaio, logo após uma rotação para Go, reduzimos o Deployment a zero réplicas e limitámos a 1 s o prazo de encerramento apenas do pod retirado. Pediu-se a reposição da réplica 9,16 s após o início da operação. O K3s criou outro pod com o mesmo digest assinado. O proxy, o Flask e o Rust mantiveram os identificadores e os contadores de reinícios.

| Evento | Proxy (UTC) | Alerta Wazuh (UTC) | Regra | Nível | Grupo |
| --- | --- | --- | --- | --- | --- |
| Rotação de Flask para Go | 18:33:53,243 | 18:33:54,441 | `100311` | 3 | `operations` |
| Falha do Go e mudança para Flask | 18:33:55,037 | 18:33:56,430 | `100313` | 8 | `incidents` |
| Go novamente elegível | 18:34:07,658 | 18:34:08,420 | `100312` | 5 | `operations` |

O proxy passou **12,621 s** com o Go fora da seleção. O pedido que encontrou a falha de transporte manteve o mesmo ID na segunda tentativa e recebeu HTTP 200 do Flask em 11,246 ms no total. Entre 18:33:50 e 18:34:11 UTC, os 20 IDs distintos de `/average` tiveram HTTP 200, 12 deles entre a falha e a readmissão. A carga era a habitual do laboratório. A hora do Wazuh indica a geração do alerta, não o instante em que o documento ficou pesquisável.

Para rever a sequência no Wazuh, selecionar esse intervalo e filtrar por `agent.name:"k3s-node1" AND rule.groups:mtd`. Os registos originais ficaram no arquivo local `wazuh-20261229`.
