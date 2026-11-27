# agentic-template — Starter kit corporativo de Agentic Development

Template de repositório para desenvolvimento com agentes de IA: especificação como fonte de verdade, trilhas por porte/risco, gates humanos e validação automática de estrutura.

## Instalação em um comando

Na raiz do projeto (novo ou existente):

```bash
curl -fsSL https://raw.githubusercontent.com/andrellschott/agente-test/main/setup.sh | bash
```

Instala o que faltar (uv, Claude Code, Spec Kit, Superpowers), roda `specify init`, copia o kit sem sobrescrever nada, faz merge do `CLAUDE.md`, instala a constitution e valida. No fim lista só o que depende de decisão humana. Cria também um `.mcp.json` versionado (padrão: GitHub; escolha com `--mcp`, sem credenciais no arquivo). O modo é automático: repo sem o kit = adoção completa; repo já adotado = modo dev (instala só as ferramentas da máquina e mostra o onboarding). Detalhes: `./setup.sh --help`. Os guias abaixo continuam valendo como referência do que o script faz.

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

Dentro do Claude Code, a metodologia inteira é orquestrada por três comandos (skills em `.claude/skills/`):

```
/feature "descrição da demanda"    # triagem + trilha 2/3 de ponta a ponta, parando nos gates humanos
/bug "descrição + reprodução"      # trilha 1: reproduzir com teste → causa raiz → corrigir → PR
/modulo "nome e objetivo"          # trilha 4: decomposição completa, sem implementar nada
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
