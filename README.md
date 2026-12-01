# agentic-template — Starter kit corporativo de Agentic Development

Template de repositório para desenvolvimento com agentes de IA: especificação como fonte de verdade, trilhas por porte/risco, gates humanos e validação automática de estrutura.

## Instalação em um comando

Na raiz do projeto (novo ou existente):

```bash
curl -fsSL https://raw.githubusercontent.com/andrellschott/agente-test/main/setup.sh | bash
```

Instala o que faltar (uv, Claude Code, Spec Kit, Superpowers e o **plugin `lcr`**, via marketplace do kit), roda `specify init`, copia o kit sem sobrescrever nada, faz merge do `CLAUDE.md`, instala a constitution e valida. No fim lista só o que depende de decisão humana. Cria também o `.mcp.json` versionado (GitHub, Azure DevOps, New Relic, SQL Server e PostgreSQL somente leitura; escolha com `--mcp`; sem credenciais no arquivo) e o `.claude/settings.json` do projeto, que declara o marketplace e os plugins para o time herdar. O modo é automático: repo sem o kit = adoção completa; repo já adotado = modo dev (instala só as ferramentas da máquina e mostra o onboarding). Detalhes: `./setup.sh --help`. Os guias abaixo continuam valendo como referência do que o script faz.

### Instalar o plugin `lcr` pelo painel do Claude Code (marketplace)

Os comandos `lcr:*` vêm de um plugin num marketplace do Claude Code (este próprio repositório):

1. No `claude`: `/plugin` → aba **Marketplaces** → **+ Add marketplace** → `andrellschott/agente-test`
   (ou direto: `/plugin marketplace add andrellschott/agente-test`).
2. Aba **Discover** → `lcr` → **Install**.
3. **Atualizar:** aba **Installed** → `lcr` → update (ou `claude plugin marketplace update` + `claude plugin update lcr`). Quem publica uma versão nova sobe o repo e aumenta o `version` em `plugins/lcr/.claude-plugin/plugin.json`.

Migrar o marketplace para a organização Lucere = trocar a URL (`andrellschott/agente-test` → `org/repo`) e a variável `AGENTIC_MARKETPLACE` do `setup.sh`; o nome do marketplace (`lucere-agentic`) e do plugin (`lcr`) não mudam.

## MCPs e painel de configuração

O painel abre sozinho ao iniciar o claude quando falta configurar algum MCP do projeto (desligar: `LCR_PANEL_AUTO=0`); manualmente: `/lcr:painel`. Ele sobe um painel LOCAL (só `127.0.0.1`) com menu lateral: aba **MCPs** (formulário por MCP, status configurado/não, testar conexão, adicionar ao `.mcp.json`), **Status** e **Sobre**. Os tokens digitados ficam no `settings.json` **do seu usuário** (`~/.claude/settings.json`, bloco `env`) — nunca no repositório; o `.mcp.json` versionado só tem `${VARIAVEL}`. Depois de salvar, reinicie o `claude`. Detalhes e modelo de segurança: `docs/mcp-painel.md`.

## Por onde começar

| Você é... | Leia |
|---|---|
| Tech lead montando a estrutura na empresa | **`SETUP.md`** (fases A–E, com validação em cada etapa) |
| Adotando o processo num projeto que JÁ EXISTE | **`ADOPTION.md`** (autocontido: instalação + adoção brownfield + calibragem) |
| Dev novo no time | **`ONBOARDING.md`** (setup + exercícios guiados) |
| Alguém querendo entender o processo | **`docs/agentic-manual.md`** (as 4 trilhas) |
| Planejando a evolução do processo (workflows do Spec Kit etc.) | **`ROADMAP.md`** (horizontes com gatilhos de avanço) |

## Instanciar em um projeto novo (resumo)

```bash
# 1. Crie o repo a partir deste template e clone
# 2. Inicialize o Spec Kit para o Claude Code:
specify init --here --integration claude
# 3. Cole e preencha a constitution:
cp templates/constitution-seed.md .specify/memory/constitution.md
# 4. Valide:
./scripts/validate-structure.sh
# → deve terminar com ESTRUTURA OK
```

## Comandos do dia a dia

Dentro do Claude Code, a metodologia inteira é orquestrada por cinco comandos (skills do plugin `lcr`, em `plugins/lcr/skills/`):

```
/lcr:feature "descrição da demanda"    # triagem + trilha 2/3 de ponta a ponta, parando nos gates humanos
/lcr:bug "descrição + reprodução"      # trilha 1: reproduzir com teste → causa raiz → corrigir → PR
/lcr:modulo "nome e objetivo"          # trilha 4: decomposição completa, sem implementar nada
/lcr:config-validate                  # roda ./scripts/validate-structure.sh e explica cada erro
/lcr:painel                           # painel local para configurar os MCPs (tokens fora do repo)
```

No terminal:

```bash
./scripts/new-feature.sh nome-da-feature   # cria specs/NNN-nome/ com os templates
./scripts/validate-structure.sh            # mesma validação que o CI roda no PR
```

## O que está mastigado aqui (e por quê)

- **`CLAUDE.md`** — o agente já sabe as regras da casa em toda sessão; ninguém precisa lembrar de "prompt de contexto".
- **`templates/constitution-seed.md`** — regras invioláveis prontas; só preencher os `[AJUSTAR]`.
- **`specs/000-exemplo-favoritar-itens/`** — uma feature completa (spec, plan, tasks, cenários) como gabarito e exercício.
- **`scripts/validate-structure.sh` + CI** — esquecimentos viram erro de pipeline, não descoberta em produção.
- **Templates de PR e issue** — evidências e triagem de trilha embutidas no fluxo do Git.
