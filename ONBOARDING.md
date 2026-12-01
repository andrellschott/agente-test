# ONBOARDING — Agentic Development (dev novo no time)

Bem-vindo! Este roteiro te deixa operacional no nosso processo de desenvolvimento com agentes. Tempo estimado: **30 minutos de setup + 1 dia de exercício guiado**. Siga na ordem e não pule as validações — cada ✅ confirma que o passo anterior funcionou.

## Como funciona aqui (2 minutos de contexto)

Nós não pedimos código direto para a IA. Toda demanda segue uma **trilha** conforme porte e risco (bug/pequena → maior → complexa → módulo), com especificação, plano, tarefas, implementação com TDD, convergência e PR com evidências. O agente decide *como* implementar; humanos decidem regras de negócio, arquitetura e segurança. A referência completa é `docs/agentic-manual.md` — leia as seções 1, 2 e 4 antes do exercício; o resto você consulta quando precisar.

---

## Passo 1 — Pré-requisitos (≈ 5 min)

Você só precisa de duas coisas. Todo o resto o setup instala.

- **Git** instalado (`git --version`). No Windows, o Git for Windows já traz o **Git Bash** — use-o nos comandos abaixo.
- **Conta Claude corporativa** paga (Pro, Max, Team ou Enterprise). O plano gratuito não inclui o Claude Code.

## Passo 2 — Clone o repo de treino e rode o setup (≈ 15 min)

Clone o **repo de treino indicado pelo tech lead** (`agentic-training`) — não o repositório-template cru:

```bash
git clone <URL-DO-REPO-DE-TREINO>    # peça a URL ao tech lead
cd <repo>
```

Rode o setup **na raiz do repo**:

```bash
curl -fsSL https://raw.githubusercontent.com/andrellschott/agente-test/main/setup.sh | bash
```

Ele instala o que faltar na sua máquina (uv, Claude Code, Spec Kit e o plugin Superpowers) e confere a estrutura do repo. Rodar de novo é seguro: o que já existe é pulado.

No final ele lista o que sobra. No repo de treino, que já vem preparado, a única coisa que costuma sobrar é o **login**:

```bash
claude        # abre o navegador; entre com a conta corporativa
```

**✅ Valide** (em um terminal **novo**, para o PATH atualizar):

```bash
claude --version        # imprime a versão
uv --version            # imprime a versão
specify --help          # imprime o banner do Spec Kit
claude plugin list      # lista superpowers como habilitado
./scripts/validate-structure.sh    # termina com ESTRUTURA OK
```

Dentro do `claude`, digite `/lcr` e confirme que aparecem `/lcr:feature`, `/lcr:bug`, `/lcr:modulo`, `/lcr:config-validate` e `/lcr:painel`. Se não aparecerem: `/plugin` → **Marketplaces** → **+ Add marketplace** → `andrellschott/agente-test`, depois **Discover** → `lcr` → Install. Para atualizar: aba **Installed**.

Depois, configure os MCPs: `/lcr:painel` abre o painel local; clique em cada MCP e preencha o token no pop-up (ficam só no seu usuário), reinicie o `claude` e aprove os servidores. Para o New Relic: `/mcp` → `newrelic` → login no navegador (OAuth).

> Algo falhou? Rode o setup de novo (é idempotente) e leia o que ele lista como pendente. Se persistir, consulte "Solução de problemas" no `SETUP.md` ou chame o tech lead. Não siga adiante com validação vermelha.
>
> Se `validate-structure.sh` reprovar por `[AJUSTAR` num clone do **template cru**, é o guard-rail funcionando: use o repo de treino, que já tem a constitution preenchida.

Agora conheça os arquivos que mandam em tudo:

| Arquivo | O que é |
|---|---|
| `CLAUDE.md` (raiz) | Instruções permanentes do agente — você quase nunca precisa "prompt de contexto": está aqui |
| `.specify/memory/constitution.md` | Regras invioláveis do projeto |
| `docs/agentic-manual.md` | O processo (as 4 trilhas) |
| `specs/000-exemplo-favoritar-itens/` | Uma feature completa especificada, para você ver o padrão |
| `templates/` | Modelos prontos (mini-spec, example mapping, clarification) |
| `.github/PULL_REQUEST_TEMPLATE.md` | O que todo PR precisa apresentar |

Leia `specs/000-exemplo-favoritar-itens/spec.md` de ponta a ponta — é o seu gabarito de "como uma spec boa se parece".

## Seus comandos do dia a dia

| Situação | Comando no `claude` |
|---|---|
| Bug ou ajuste pequeno | `/lcr:bug "descrição + como reproduzir"` |
| Feature | `/lcr:feature "descrição"` — ele propõe a trilha e **para para você confirmar** |
| Módulo inteiro | `/lcr:modulo "nome e objetivo"` — só decompõe, não implementa |

Chamar um comando **sem descrição** é seguro: o agente pede o que falta em vez de inventar.

---

## Passo 3 — Exercício guiado A: Trilha 2 (≈ meio dia)

Você vai refazer a feature-exemplo **Favoritar itens** no repo de treino, do zero, usando o processo real. Os prompts prontos estão em `SETUP.md`, Fase D. Nesta primeira vez faça **etapa por etapa** para aprender; no dia a dia o `/lcr:feature` conduz tudo isso e para nos mesmos gates.

1. `claude` na raiz do repo
2. `/speckit-specify` com a descrição da feature (copie do SETUP.md, Fase D1)
3. `/speckit-clarify` → responda às perguntas do agente (respostas de referência estão no exemplo)
4. `/speckit-plan` → **pare e peça revisão do plan a um colega/tech lead** (este é o gate humano)
5. `/speckit-tasks` → confira se todo FR tem task
6. `/speckit-implement` → observe o agente trabalhar com TDD; intervenha se ele sair do escopo
7. `/speckit-converge` → feche os gaps até `CONVERGED`
8. Abra o PR e preencha o template com as evidências reais

**✅ Valide (com o tech lead):** para cada FR da sua spec, você consegue apontar a task e o teste que o cobre; o CI passou; o converge terminou `CONVERGED`.

## Passo 4 — Exercício guiado B: Trilha 1 (≈ 1–2 h)

O tech lead vai introduzir (ou apontar) um bug no repo de treino. Conduza com o comando `/lcr:bug "descrição + como reproduzir"` e confira que o agente:

1. **Reproduz o bug com um teste automatizado que falhe** — antes de qualquer correção
2. Apresenta a **causa raiz** por escrito
3. Só então corrige → suíte completa verde → PR pequeno com a causa raiz descrita

Se ele corrigir antes de reproduzir, ou chutar a causa, interrompa: é exatamente o desvio que o exercício treina você a pegar.

**✅ Valide:** o PR contém o teste de reprodução, a causa raiz e nenhuma mudança fora do escopo.

---

## Passo 5 — Regras que você precisa saber de cor

1. **Nunca peça código antes de especificar** (exceto Trilha 1, que tem mini-spec no PR).
2. **Dúvida de negócio não se decide — se pergunta**, no formato `CLARIFICATION REQUIRED` (template em `templates/clarification.md`). A resposta entra na spec.
3. **Toca autenticação, autorização, pagamento, dados pessoais ou migração destrutiva → é Trilha 3**, por menor que pareça.
4. **Evidência ou não aconteceu:** "testes passando" = saída real da execução no PR, e o CI reconfere.
5. **O agente nunca comita na main** e nunca executa ação destrutiva/produção — isso é sempre humano.
6. **Uma sessão por tarefa:** o contexto vive nos arquivos do repo, não no histórico do chat.

## Critério de habilitação

Você está liberado para demandas reais quando: os dois exercícios foram validados pelo tech lead, você sabe classificar uma demanda nas 4 trilhas (o tech lead vai te dar 5 demandas de exemplo para triar) e sabe explicar a cadeia de rastreabilidade (Apêndice B do manual) sem consultar. Em caso de dúvida no dia a dia: primeiro o manual, depois o tech lead.
