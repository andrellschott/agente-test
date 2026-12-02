#!/usr/bin/env bash
# setup.sh — instala TUDO que o processo agentic precisa, num comando.
#
# Uso (dentro do repositório do projeto — novo ou existente):
#   curl -fsSL https://raw.githubusercontent.com/andrellschott/agente-test/main/setup.sh | bash
#   # ou, com o kit já clonado:
#   /caminho/do/kit/setup.sh [/caminho/do/projeto]
#
# Idempotente: pode rodar de novo sem estragar nada. Detecta sozinho o modo:
#
#   MODO ADOÇÃO  (repo ainda sem o kit — quem adota o processo, 1x por projeto)
#     1. Instala o que faltar: uv, Claude Code, Spec Kit (specify), o plugin Superpowers e o
#        plugin `lcr` (comandos lcr:bug, lcr:feature, lcr:modulo, lcr:config-validate, lcr:painel)
#        via marketplace do kit (atualização: claude plugin marketplace update)
#     2. Cria a branch `adota-agentic` (se você estiver em main/master)
#     3. Roda `specify init` e copia o kit para o projeto SEM sobrescrever arquivos
#     4. Faz merge automático do CLAUDE.md existente (acrescenta o bloco do kit)
#     5. Instala a constitution e já preenche o que dá para detectar (stack)
#     6. Cria o .mcp.json versionado (sem credenciais) e o .claude/settings.json do projeto
#        (declara o marketplace e os plugins para o time herdar). Tokens: painel /lcr:painel
#     7. Roda a validação e lista, ao final, só o que depende de decisão humana
#
#   MODO DEV     (repo já adotado — dev novo entrando no time)
#     Só instala as ferramentas na máquina, confere o .mcp.json e mostra o onboarding.
#     Não cria branch, não copia arquivos, não toca na constitution.
#
# Nunca faz commit, push, merge nem sobrescreve arquivo existente.
#
# Opções:
#   --mcp <lista>     MCPs do .mcp.json, separados por vírgula
#                     (padrão: github,azure-devops,newrelic,sqlserver,postgres)
#   --no-mcp          não cria/confere o .mcp.json
#   --skip-tools      não instala ferramentas (só estrutura do projeto)
#   --no-branch       não cria a branch de adoção
#   --ref <ref>       branch/tag do kit a usar (padrão: main)
#   --kit-dir <dir>   usa um kit local em vez de clonar
#   -h, --help        mostra esta ajuda
# Variáveis: AGENTIC_KIT_REPO, AGENTIC_KIT_REF, AGENTIC_KIT_DIR,
#            AGENTIC_MARKETPLACE (origem do marketplace: owner/repo, URL git ou caminho local;
#                                 padrão andrellschott/agente-test — migrar p/ a org = trocar aqui),
#            AGENTIC_MARKETPLACE_NAME (padrão lucere-agentic),
#            SPECKIT_REF (fixa a versão do Spec Kit, ex.: v0.4.0)
# Catálogo de MCPs: plugins/lcr/skills/painel/catalog.json (fonte única, sem credenciais).

set -euo pipefail

KIT_REPO="${AGENTIC_KIT_REPO:-https://github.com/andrellschott/agente-test.git}"
KIT_REF="${AGENTIC_KIT_REF:-main}"
KIT_DIR="${AGENTIC_KIT_DIR:-}"
SPECKIT_REF="${SPECKIT_REF:-}"
SKIP_TOOLS=0
NO_BRANCH=0
NO_MCP=0
MCPS="${AGENTIC_MCPS:-github,azure-devops,newrelic,sqlserver,postgres}"
MARKETPLACE_SRC="${AGENTIC_MARKETPLACE:-andrellschott/agente-test}"
MARKETPLACE_NAME="${AGENTIC_MARKETPLACE_NAME:-lucere-agentic}"
TARGET=""

while [ $# -gt 0 ]; do
  case "$1" in
    --mcp)        MCPS="${2:?--mcp exige uma lista (ex.: github,postgres)}"; shift ;;
    --no-mcp)     NO_MCP=1 ;;
    --skip-tools) SKIP_TOOLS=1 ;;
    --no-branch)  NO_BRANCH=1 ;;
    --ref)        KIT_REF="${2:?--ref exige um valor}"; shift ;;
    --kit-dir)    KIT_DIR="${2:?--kit-dir exige um valor}"; shift ;;
    -h|--help)    sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    -*)           echo "Opção desconhecida: $1 (use --help)"; exit 2 ;;
    *)            TARGET="$1" ;;
  esac
  shift
done

# ---------- util ----------
step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }
ok()   { printf '  ✅ %s\n' "$1"; }
info() { printf '  ·  %s\n' "$1"; }
warn() { printf '  ⚠️  %s\n' "$1"; }
die()  { printf '  ❌ %s\n' "$1" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

PENDING=()
pend() { PENDING+=("$1"); }

IS_WINDOWS=0
case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) IS_WINDOWS=1 ;; esac

refresh_path() { export PATH="$HOME/.local/bin:$HOME/.claude/local/bin:$PATH"; }
refresh_path

run_ps() { powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$1"; }

# with_timeout <segundos> <comando...>: usa `timeout` quando existe (macOS puro não tem)
with_timeout() { local s="$1"; shift; if have timeout; then timeout "$s" "$@"; else "$@"; fi; }

# ---------- Python (para o catálogo de MCPs e o painel) ----------
# uv vem primeiro: já é pré-requisito do kit e provisiona o Python (no Windows `python` costuma ser um atalho da Store).
PYRUN=()
resolve_py() {
  [ ${#PYRUN[@]} -gt 0 ] && return 0
  if have uv; then PYRUN=(uv run --no-project python)
  elif python3 -c '' >/dev/null 2>&1; then PYRUN=(python3)
  elif python -c '' >/dev/null 2>&1; then PYRUN=(python)
  else return 1; fi
}
# caminho entendido pelo Python nativo (no Git Bash do Windows: C:/...)
native_path() { if have cygpath; then cygpath -m "$1"; else printf '%s' "$1"; fi; }

# ---------- MCPs ----------
# O catálogo (plugins/lcr/skills/painel/catalog.json) é a fonte única. NUNCA coloque credenciais nele:
# só ${VARIAVEL}; os valores são digitados no painel (/lcr:painel) e ficam no settings.json do usuário.
setup_mcp() {
  if [ "$NO_MCP" -eq 1 ]; then info "--no-mcp: pulando MCPs"; return 0; fi
  if [ -f .mcp.json ]; then
    ok ".mcp.json já existe (não alterado)"
  elif [ "$ADOPTED" -eq 1 ] || [ -z "${KIT_DIR:-}" ]; then
    pend "Este repo não tem .mcp.json: peça ao tech lead (ou rode setup.sh em modo adoção) para criá-lo."
  else
    local panel="$KIT_DIR/plugins/lcr/skills/painel/lcr_panel.py"
    if [ -f "$panel" ] && resolve_py; then
      local win=""; [ "$IS_WINDOWS" -eq 1 ] && win="--windows"
      if "${PYRUN[@]}" -I "$(native_path "$panel")" mcp-json --mcps "$MCPS" $win --files-dir "$(native_path "$PWD")" > .mcp.json.tmp 2>.mcp.err \
         && grep -q '"mcpServers"' .mcp.json.tmp; then
        mv .mcp.json.tmp .mcp.json
        ok ".mcp.json criado (versionado, sem credenciais) com: $MCPS"
        [ -s .mcp.err ] && sed 's/^/  ⚠️  /' .mcp.err
        [ "$IS_WINDOWS" -eq 1 ] && info "gerado para Windows (cmd /c npx). Se o time mistura Windows e macOS/Linux, gere o .mcp.json com o OS da maioria e ajuste o 'command' dos MCPs npx."
      else
        rm -f .mcp.json.tmp; warn "não consegui gerar o .mcp.json"; pend "Gerar o .mcp.json: copie as entradas de plugins/lcr/skills/painel/catalog.json (campo \"server\")."
      fi
      rm -f .mcp.err
    else
      warn "catálogo ou Python indisponível — .mcp.json não gerado"
      pend "Gerar o .mcp.json a partir de plugins/lcr/skills/painel/catalog.json (precisa de uv/python)."
    fi
  fi
  pend "MCPs: dentro do claude rode /lcr:painel e preencha os tokens na aba MCPs (ficam no SEU settings.json, nunca no repo); reinicie o claude e aprove os servidores. New Relic usa login OAuth: /mcp → newrelic."
}

# .claude/settings.json do projeto: declara marketplace + plugins para o time herdar (sem segredos)
setup_project_settings() {
  local panel="${KIT_DIR:+$KIT_DIR/plugins/lcr/skills/painel/lcr_panel.py}"
  if [ -n "$panel" ] && [ -f "$panel" ] && resolve_py; then
    if "${PYRUN[@]}" -I "$(native_path "$panel")" project-settings --dir "$(native_path "$PWD")" --repo "$MARKETPLACE_SRC" --marketplace "$MARKETPLACE_NAME" >/dev/null 2>&1; then
      ok ".claude/settings.json: marketplace '$MARKETPLACE_NAME' e plugins lcr + superpowers declarados"
    else
      warn ".claude/settings.json existente e inválido"
      pend "Declarar em .claude/settings.json o marketplace '$MARKETPLACE_NAME' (extraKnownMarketplaces) e enabledPlugins lcr@$MARKETPLACE_NAME."
    fi
  else
    pend "Criar .claude/settings.json declarando o marketplace '$MARKETPLACE_NAME' e enabledPlugins lcr@$MARKETPLACE_NAME (ver SETUP.md)."
  fi
}

# ---------- validação + resumo ----------
finish() {
  step "Validação"
  set +e
  VAL="$(bash scripts/validate-structure.sh 2>&1)"; VAL_RC=$?
  set -e
  echo "$VAL" | grep -E "❌|⚠️|Resultado|ESTRUTURA" | sed 's/^/  /'

  printf '\n\033[1m== Pronto ==\033[0m\n'
  if [ "$VAL_RC" -eq 0 ]; then ok "ESTRUTURA OK — nada mais bloqueia o uso de /lcr:feature, /lcr:bug e /lcr:modulo"
  elif [ "$ADOPTED" -eq 1 ]; then warn "a validação reprova neste repo: avise o tech lead antes de começar."
  else info "validação ainda reprova: é esperado até você fechar os itens abaixo."; fi

  if [ ${#PENDING[@]} -gt 0 ]; then
    printf '\n\033[1mO que sobra para você:\033[0m\n'
    local i=1 p; for p in "${PENDING[@]}"; do printf '  %d. %s\n' "$i" "$p"; i=$((i+1)); done
  fi

  if [ "$ADOPTED" -eq 1 ]; then
    cat <<'EOF'

Nada foi alterado no repositório (modo dev).
EOF
  else
    cat <<'EOF'

Depois: ./scripts/validate-structure.sh (até ESTRUTURA OK) → git add -A && git commit → abra o PR da adoção.
Nada foi commitado ou enviado pelo setup.
EOF
  fi
  cat <<'EOF'

== Primeiros passos no dia a dia (dentro do `claude`) ==
  /lcr:bug "descrição + como reproduzir"   bug ou ajuste pequeno (reproduz com teste antes de corrigir)
  /lcr:feature "descrição"                 feature: propõe a trilha e para nos gates humanos
  /lcr:modulo "nome e objetivo"            módulo inteiro: só decompõe, não implementa
  /lcr:config-validate                     valida a estrutura e explica os erros
  /lcr:painel                              painel local para configurar os MCPs (tokens fora do repo)
Atualizar o kit: claude plugin marketplace update ; claude plugin update lcr  (ou aba Installed do /plugin)
Novo no time? Siga o ONBOARDING.md (exercícios guiados com a feature-exemplo).
EOF
}

# ---------- 0. pré-requisitos ----------
step "0/6 Pré-requisitos"
have git || die "git não encontrado. Instale o Git e rode de novo."
ok "git $(git --version | awk '{print $3}')"

TARGET="${TARGET:-$PWD}"
[ -d "$TARGET" ] || die "diretório alvo não existe: $TARGET"
TARGET="$(cd "$TARGET" && pwd)"
ok "projeto alvo: $TARGET"

# Modo automático: repo que já tem o kit instalado = dev novo entrando (modo dev)
ADOPTED=0
if [ -f "$TARGET/CLAUDE.md" ] && grep -q "agentic-manual" "$TARGET/CLAUDE.md" \
   && [ -f "$TARGET/.specify/memory/constitution.md" ] && grep -qs '"lcr@' "$TARGET/.claude/settings.json"; then
  ADOPTED=1
  ok "repo já adotado → MODO DEV (só ferramentas, MCP e onboarding)"
else
  ok "repo sem o kit → MODO ADOÇÃO (estrutura completa)"
fi

# ---------- 1. ferramentas ----------
step "1/6 Ferramentas"
if [ "$SKIP_TOOLS" -eq 1 ]; then
  info "--skip-tools: pulando instalação"
else
  # uv (também provisiona o Python necessário ao Spec Kit — não exige Python prévio)
  if have uv; then ok "uv já instalado ($(uv --version))"; else
    info "instalando uv..."
    if [ "$IS_WINDOWS" -eq 1 ]; then run_ps "irm https://astral.sh/uv/install.ps1 | iex" || true
    else curl -LsSf https://astral.sh/uv/install.sh | sh || true; fi
    refresh_path
    have uv && ok "uv instalado" || { warn "uv não instalou"; pend "Instalar uv manualmente (https://docs.astral.sh/uv/) e rodar setup.sh de novo."; }
  fi

  # Claude Code
  if have claude; then ok "Claude Code já instalado ($(claude --version 2>/dev/null | head -1))"; else
    info "instalando Claude Code..."
    if [ "$IS_WINDOWS" -eq 1 ]; then run_ps "irm https://claude.ai/install.ps1 | iex" || true
    else curl -fsSL https://claude.ai/install.sh | bash || true; fi
    refresh_path
    have claude && ok "Claude Code instalado" || { warn "Claude Code não instalou"; pend "Instalar Claude Code (https://claude.ai/install.sh) e rodar setup.sh de novo."; }
  fi

  # Spec Kit
  if have specify; then ok "Spec Kit já instalado"; elif have uv; then
    info "instalando Spec Kit (specify)..."
    if [ -n "$SPECKIT_REF" ]; then
      uv tool install specify-cli --from "git+https://github.com/github/spec-kit.git@${SPECKIT_REF}" || true
    else
      uv tool install specify-cli 2>/dev/null \
        || uv tool install specify-cli --from "git+https://github.com/github/spec-kit.git" || true
    fi
    refresh_path
    have specify && ok "Spec Kit instalado" || { warn "Spec Kit não instalou"; pend "Instalar Spec Kit: uv tool install specify-cli (ou --from git+https://github.com/github/spec-kit.git)."; }
  fi

  # Superpowers
  if have claude; then
    if claude plugin list 2>/dev/null | grep -qi superpowers; then ok "plugin superpowers já instalado"
    elif { claude plugin marketplace add anthropics/claude-plugins-official >/dev/null 2>&1 || true; } \
         && claude plugin install superpowers@claude-plugins-official >/dev/null 2>&1; then ok "plugin superpowers instalado"
    else
      warn "não consegui instalar o plugin superpowers automaticamente"
      pend "Dentro do claude, rodar: /plugin install superpowers@claude-plugins-official"
    fi
    # Plugin lcr (comandos lcr:*), via marketplace do kit. Idempotente; em reexecução atualiza o catálogo.
    if claude plugin list 2>/dev/null | grep -q "lcr@$MARKETPLACE_NAME"; then
      claude plugin marketplace update "$MARKETPLACE_NAME" >/dev/null 2>&1 || true
      claude plugin update "lcr@$MARKETPLACE_NAME" >/dev/null 2>&1 || true
      ok "plugin lcr já instalado (marketplace atualizado)"
    elif { claude plugin marketplace add "$MARKETPLACE_SRC" >/dev/null 2>&1 || true; }          && claude plugin install "lcr@$MARKETPLACE_NAME" >/dev/null 2>&1; then ok "plugin lcr instalado (marketplace $MARKETPLACE_NAME)"
    else
      warn "não consegui instalar o plugin lcr automaticamente"
      pend "Dentro do claude: /plugin → Marketplaces → + Add marketplace → $MARKETPLACE_SRC; depois Discover → lcr → Install. (ou: claude plugin marketplace add $MARKETPLACE_SRC && claude plugin install lcr@$MARKETPLACE_NAME)"
    fi
    if ! claude auth status >/dev/null 2>&1; then
      pend "Rodar 'claude' uma vez e fazer login com a conta corporativa (não dá para automatizar)."
    fi
  fi
fi

# Modo dev: o repo já tem tudo. Só confere o MCP e encerra com o onboarding.
if [ "$ADOPTED" -eq 1 ]; then
  cd "$TARGET"
  step "MCPs"
  setup_mcp
  finish
  exit 0
fi

# ---------- 2. kit ----------
step "2/6 Obtendo o kit"
CLEANUP=""
SELF_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
if [ -z "$KIT_DIR" ] && [ -n "$SELF_DIR" ] && [ -f "$SELF_DIR/scripts/adopt.sh" ]; then
  KIT_DIR="$SELF_DIR"
fi
if [ -z "$KIT_DIR" ]; then
  CLEANUP="$(mktemp -d)"
  trap '[ -n "$CLEANUP" ] && rm -rf "$CLEANUP"' EXIT
  info "clonando $KIT_REPO ($KIT_REF)..."
  git clone --quiet --depth 1 --branch "$KIT_REF" "$KIT_REPO" "$CLEANUP/kit" \
    || die "falha ao clonar o kit. Repo privado? Garanta acesso git (login/SSH) ou use --kit-dir."
  KIT_DIR="$CLEANUP/kit"
fi
KIT_DIR="$(cd "$KIT_DIR" && pwd)"
[ -f "$KIT_DIR/scripts/adopt.sh" ] || die "kit inválido (scripts/adopt.sh ausente em $KIT_DIR)"
[ "$KIT_DIR" != "$TARGET" ] || die "o alvo é o próprio kit. Rode a partir do repositório do PROJETO."
ok "kit: $KIT_DIR"

cd "$TARGET"

# ---------- 3. branch ----------
step "3/6 Branch de adoção"
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  CUR="$(git symbolic-ref --short HEAD 2>/dev/null || echo '')"
  if [ "$NO_BRANCH" -eq 1 ]; then info "--no-branch: ficando em '$CUR'"
  elif [ "$CUR" = "main" ] || [ "$CUR" = "master" ]; then
    if git rev-parse --verify --quiet adota-agentic >/dev/null; then git checkout --quiet adota-agentic
    else git checkout --quiet -b adota-agentic; fi
    ok "branch adota-agentic (a regra do processo: nada vai direto na $CUR)"
  else ok "já em branch de trabalho: $CUR"; fi
else
  warn "$TARGET não é um repositório git"
  pend "Inicializar/ligar o repositório git (git init) — o processo e o CI dependem de PR."
fi

# ---------- 4. spec kit + arquivos do kit ----------
step "4/6 Spec Kit e arquivos do processo"
if [ -d .specify ]; then ok ".specify/ já existe — pulando specify init"
elif have specify; then
  info "specify init..."
  # --non-interactive: sem ele o specify espera input num terminal e trava no Windows.
  # O timeout garante que o setup nunca fique pendurado; sem a flag = versões antigas.
  with_timeout 180 specify init --here --integration claude --force --non-interactive </dev/null >/dev/null 2>&1 \
    || with_timeout 180 specify init --here --integration claude --force </dev/null >/dev/null 2>&1 || true
  [ -d .specify ] && ok "specify init concluído" \
    || { warn "specify init falhou"; pend "Rodar manualmente na raiz do projeto: specify init --here --integration claude"; }
else
  warn "specify indisponível — pulando specify init"
  pend "Instalar o Spec Kit e rodar: specify init --here --integration claude"
fi

HAD_CLAUDE_MD=0; [ -f CLAUDE.md ] && HAD_CLAUDE_MD=1
HAD_ROADMAP=0;   [ -f ROADMAP.md ] && HAD_ROADMAP=1
HAD_PR_TPL=0;    [ -f .github/PULL_REQUEST_TEMPLATE.md ] && HAD_PR_TPL=1

ADOPT_OUT="$(ADOPT_QUIET=1 bash "$KIT_DIR/scripts/adopt.sh" "$TARGET")" || { echo "$ADOPT_OUT"; die "adopt.sh falhou"; }
echo "$ADOPT_OUT" | grep -E "Adoção:" | sed 's/^/  /'
chmod +x scripts/*.sh 2>/dev/null || true

# overview.md: o adopt não copia (brownfield gera do código); aqui entra o esqueleto
if [ ! -f docs/architecture/overview.md ]; then
  mkdir -p docs/architecture
  cp "$KIT_DIR/docs/architecture/overview.md" docs/architecture/overview.md
  ok "docs/architecture/overview.md (esqueleto)"
fi

# CLAUDE.md: merge automático em vez de "merge manual"
if [ "$HAD_CLAUDE_MD" -eq 1 ] && ! grep -q "agentic-manual" CLAUDE.md; then
  {
    printf '\n\n<!-- agentic-kit:begin (adicionado por setup.sh) -->\n'
    cat "$KIT_DIR/CLAUDE.md"
    printf '\n<!-- agentic-kit:end -->\n'
  } >> CLAUDE.md
  ok "CLAUDE.md existente: bloco do processo acrescentado ao final"
elif [ "$HAD_CLAUDE_MD" -eq 1 ]; then ok "CLAUDE.md já contém o processo"; fi

if [ "$HAD_PR_TPL" -eq 1 ] && ! grep -qi "spec" .github/PULL_REQUEST_TEMPLATE.md; then
  pend "Mesclar seções de trilha/spec/evidências do kit ($KIT_DIR/.github/PULL_REQUEST_TEMPLATE.md) ao seu PULL_REQUEST_TEMPLATE.md."
fi
if [ -f .gitlab-ci.yml ] || [ -f azure-pipelines.yml ]; then
  pend "CI não é GitHub Actions: adicione um passo que rode ./scripts/validate-structure.sh em todo PR."
fi

if [ "$HAD_ROADMAP" -eq 0 ] && [ -f ROADMAP.md ]; then
  sed "s|\[AJUSTAR: data de adoção do kit\]|$(date +%Y-%m-%d)|" ROADMAP.md > ROADMAP.md.tmp && mv ROADMAP.md.tmp ROADMAP.md
fi

# ---------- 5. constitution ----------
step "5/6 Constitution"
CONST=".specify/memory/constitution.md"
detect_stack() {
  local s=""
  add() { case ", $s," in *", $1,"*) ;; *) s="${s:+$s, }$1" ;; esac; }
  local f
  f() { find . -maxdepth 3 -name node_modules -prune -o -name "$1" -print 2>/dev/null | head -1; }
  [ -n "$(f package.json)" ]      && { if [ -n "$(f tsconfig.json)" ]; then add "TypeScript/Node.js"; else add "JavaScript/Node.js"; fi; }
  [ -n "$(f '*.csproj')$(f '*.sln')" ] && add ".NET/C#"
  [ -n "$(f pom.xml)" ]           && add "Java (Maven)"
  [ -n "$(f 'build.gradle*')" ]   && add "Java/Kotlin (Gradle)"
  [ -n "$(f pyproject.toml)$(f requirements.txt)" ] && add "Python"
  [ -n "$(f go.mod)" ]            && add "Go"
  [ -n "$(f Cargo.toml)" ]        && add "Rust"
  [ -n "$(f Gemfile)" ]           && add "Ruby"
  [ -n "$(f composer.json)" ]     && add "PHP"
  [ -n "$(f Dockerfile)$(f docker-compose.yml)" ] && add "Docker"
  printf '%s' "$s"
}

if [ -d .specify ]; then
  mkdir -p .specify/memory
  if [ ! -f "$CONST" ] || grep -qE '\[PROJECT_NAME\]|\[PRINCIPLE_1_NAME\]' "$CONST"; then
    cp "$KIT_DIR/templates/constitution-seed.md" "$CONST"
    ok "constitution instalada a partir da seed"
    STACK="$(detect_stack)"
    if [ -n "$STACK" ]; then
      awk -v s="$STACK" '/^- Stack: \[AJUSTAR/ { print "- Stack: " s " (detectado por setup.sh — revise)"; next } { print }' "$CONST" > "$CONST.tmp" && mv "$CONST.tmp" "$CONST"
      ok "stack detectada: $STACK"
    fi
  else
    ok "constitution já existe e está customizada — mantida"
  fi
  N=$(grep -c "\[AJUSTAR" "$CONST" || true)
  if [ "${N:-0}" -gt 0 ]; then
    pend "Constitution: preencher $N campo(s) [AJUSTAR] com os padrões que o código JÁ segue ($CONST). São decisões suas — o setup não inventa."
  fi
else
  pend "Instalar a constitution após o specify init: cp templates/constitution-seed.md .specify/memory/constitution.md"
fi
if grep -q "\[AJUSTAR" docs/architecture/overview.md 2>/dev/null; then
  pend "docs/architecture/overview.md: gerar a partir do código real. No claude: \"Analise este repositório e escreva docs/architecture/overview.md descrevendo a arquitetura ATUAL; não proponha melhorias.\" — depois revise."
fi
pend "Registrar em docs/adr/ as 3–5 decisões estruturais que já existem (template: docs/adr/ADR-000-template.md) e preencher decisores/data do ADR-001."

# ---------- 6. MCPs ----------
step "6/7 MCPs e plugins do projeto"
setup_project_settings
setup_mcp

# ---------- 7. validação e resumo ----------
finish
