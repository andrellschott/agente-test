#!/usr/bin/env bash
# lcr-painel.sh — abre o painel de MCPs (plugin lcr) se faltar configurar algum MCP deste projeto.
# Pensado para rodar antes do front: no package.json, "predev": "bash scripts/lcr-painel.sh".
# Nunca falha nem atrasa o comando principal; LCR_PANEL_AUTO=0 desliga; no máximo 1 abertura por hora.
cfg="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
panel="$(ls -d "$cfg"/plugins/cache/*/lcr/*/skills/painel/lcr_panel.py 2>/dev/null | sort -V | tail -1)"
[ -n "$panel" ] || { echo "lcr-painel: plugin lcr não instalado (claude plugin install lcr@lucere-agentic)"; exit 0; }
if command -v cygpath >/dev/null 2>&1; then panel="$(cygpath -m "$panel")"; proj="$(cygpath -m "$PWD")"; else proj="$PWD"; fi
if command -v uv >/dev/null 2>&1; then py=(uv run --no-project python)
elif command -v python3 >/dev/null 2>&1; then py=(python3)
elif command -v python >/dev/null 2>&1; then py=(python)
else exit 0; fi
"${py[@]}" -I "$panel" auto --project "$proj" >/dev/null 2>&1 || true
exit 0
