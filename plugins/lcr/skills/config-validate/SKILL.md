---
description: Valida a estrutura do processo agentic no projeto (roda ./scripts/validate-structure.sh) e explica cada erro com a correção. Invocação manual.
disable-model-invocation: true
---

# /lcr:config-validate — valida a estrutura do processo

1. Na raiz do projeto, rode `./scripts/validate-structure.sh` (se não existir, avise que o kit não foi adotado e indique `setup.sh`; não crie o script).
2. Mostre a saída real e o resultado final (N erro(s), N aviso(s)).
3. Para CADA ❌ e ⚠️, explique em uma frase o que significa e qual é a correção — mas **não corrija sozinho** o que depende de decisão humana (preencher `[AJUSTAR]` da constitution, registrar ADRs, regra de negócio): apenas aponte o arquivo e quem decide.
4. Correções mecânicas e seguras (ex.: `chmod +x scripts/*.sh`) podem ser propostas; execute só com confirmação do usuário.
5. Termine dizendo se está `ESTRUTURA OK` ou `ESTRUTURA REPROVADA`. Nunca declare OK sem ter rodado o script nesta sessão.
