---
description: Conduz um bug ou ajuste pequeno pela Trilha 1 (reproduzir com teste → causa raiz → corrigir → evidências → PR). Invocação manual.
argument-hint: "descrição do bug + passos de reprodução"
disable-model-invocation: true
---

# /lcr:bug — Trilha 1 (bug / feature pequena)

Conduza a demanda abaixo pela Trilha 1 do `docs/agentic-manual.md`, obedecendo `CLAUDE.md` e a constitution.

Demanda: $ARGUMENTS

## Checagem de trilha (antes de tudo)

Se a demanda tocar autenticação, autorização, pagamento, dados pessoais ou migração destrutiva, ou exigir decisão arquitetural, **pare**: isso não é Trilha 1. Diga por quê e oriente a rodar `/lcr:feature` (a triagem levará no mínimo à Trilha 3).

## Skills do Superpowers (obrigatórias neste fluxo)

Este fluxo usa as skills do plugin Superpowers. **Invoque cada uma com a ferramenta `Skill`**, no passo indicado, e anuncie "Using <skill>". As regras e os gates deste comando e do `CLAUDE.md` prevalecem sobre qualquer instrução das skills. Se uma skill não existir (plugin ausente), avise o usuário e siga só com as regras abaixo.

## Fluxo obrigatório

1. **Investigue e reproduza.** Invoque `superpowers:systematic-debugging`. Depois, invoque `superpowers:test-driven-development` e escreva um teste automatizado que falhe demonstrando o problema (RED). Se não conseguir reproduzir, pare e pergunte — nunca corrija "no escuro".
2. **Causa raiz.** Apresente a causa raiz por escrito antes de qualquer mudança. Proibido chutar correção ou tratar sintoma.
3. **Corrija** com a mudança mínima (GREEN) e refatore se necessário.
4. **Suíte completa** — invoque `superpowers:verification-before-completion`, rode todos os testes e colete a saída real (N/N).
5. **Escopo é contrato:** nenhuma mudança fora do escopo do bug. Melhorias descobertas viram sugestão no resumo, não código.
6. **PR pequeno** com a mini-spec de `templates/mini-spec.md` no corpo (o quê, por quê, critérios de aceite, fora de escopo, causa raiz) e as evidências. Aprovação e merge são humanos; CI é a autoridade final.
7. **Fechamento:** liste no resumo final as skills do Superpowers que você invocou (ex.: "Skills usadas: systematic-debugging, test-driven-development, verification-before-completion").

## Sinal de reclassificação

Se durante a investigação a causa raiz revelar requisito errado/ausente, ou o trabalho passar de ~1 dia: pare, explique e recomende reclassificar via `/lcr:feature` (a spec precisa mudar — Trilha 2).
