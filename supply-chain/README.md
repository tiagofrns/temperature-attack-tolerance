# Atualizações assinadas

Na raiz do repositório, usa estes comandos com o laboratório ligado.

| Comando | Resultado |
| --- | --- |
| `./supply-chain/release verify` | Verifica as assinaturas, as imagens em execução, os destinos e a média. Atualiza **Deployed images**. |
| `./supply-chain/release check` | Verifica as quatro versões em execução e repete os quatro casos de rejeição. |
| `./supply-chain/release go` | Constrói a imagem Go e pede aprovação se mudou. Aceita também `flask`, `rust` ou `proxy`. |

Aprova com `s` depois de rever a alteração. Enter cancela. A assinatura fica associada à imagem exata sem precisares de copiar o identificador. Se o código gerar a mesma imagem, o comando volta a verificá-la.

No [Grafana](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light), **Supply chain** separa as imagens instaladas dos testes de segurança. `Rejected` em **Observed** indica que a defesa bloqueou a candidata. O resultado é `Passed` apenas se o motivo coincidir com o previsto. Passa o rato sobre a decisão para o consultar. A recolha pode demorar 15 s. O cliente, o Grafana e o Prometheus usam o mesmo [proxy na porta 30503](http://10.171.72.74:30503/average).

## O que se verifica

O K3s recusa a imagem sem assinatura, uma chave desconhecida e a assinatura do proxy pela autoridade errada. Estes testes usam a admissão real em dry-run. O último caso usa uma imagem Go assinada que devolve 95 °C. O ensaio consulta o pod diretamente e para-o sem criar uma rota de cliente. A assinatura comprova a origem. A comparação com o Storage deteta o erro.

O registo local `.local/decisions.jsonl` conserva as referências completas. O Prometheus recebe o último resultado por imagem e por teste através do Pushgateway. As rejeições de novas candidatas ficam separadas das verificações das versões em serviço. O [Wazuh](../monitoring/README.md#alertas-no-wazuh) separa os ensaios dos incidentes e regista as novas ativações. A tabela representa o instante da verificação, não a saúde atual de cada pod.

<details>
<summary>Arranque e instalação para manutenção</summary>

Após reiniciar o Ubuntu, segue o [arranque do laboratório](../infra/incus/README.md), incluindo o registry e o nó de segurança. O comando de publicação gere os outros dois contentores.

Para instalar de raiz sobre o K3s recuperado, são necessários Incus, Docker, Python com pip, Rust com o alvo musl para x86-64, a imagem Debian 13 com índices apt e os artefactos offline do worker original. Confirma que os endereços 10.171.72.91 a 94 estão livres. Executa a partir de `supply-chain` e revê cada candidata antes de aprovar.

```bash
set -e
./setup/tools
./setup/instances
python3 setup/packages.py
../infra/incus/bin/incus exec oci-registry -- bash -s < setup/registry.sh
./setup/prepare
./setup/security-node
./setup/controller
python3 src/policies.py
./setup/alerts
./src/build flask go rust proxy go-unsigned go-untrusted proxy-cross go-wrong
for image in flask go rust proxy go-untrusted proxy-cross go-wrong; do
    ./src/sign "$image"
done
PYTHONPATH=src python3 -B -c 'from deploy import stage, NAMES
for name in NAMES:
    stage(name)'
./release check
```

Ao alterar as regras ou a recolha, o instalador reinicia o gestor ou o agente do Wazuh correspondente. `.local/` contém ferramentas, certificados públicos e referências específicas da instalação. As chaves privadas e as respetivas palavras-passe ficam no mesmo servidor de assinatura. A confiança assenta em chaves públicas locais, sem registo público de transparência. Os contentores partilham o anfitrião Ubuntu. Um administrador do anfitrião faz parte da base de confiança.

</details>
