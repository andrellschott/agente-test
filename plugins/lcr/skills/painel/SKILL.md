---
description: Abre o painel local para configurar os MCPs do time (GitHub, Azure DevOps, New Relic, SQL Server, PostgreSQL) sem escrever tokens em arquivo versionado. Invocação manual.
disable-model-invocation: true
---

# /lcr:painel — painel gráfico de MCPs

Sobe um servidor LOCAL (somente 127.0.0.1) e abre o navegador. Os tokens digitados ficam no `settings.json` do USUÁRIO (`~/.claude/settings.json`, bloco `env`), nunca no repositório.

1. Rode, na raiz do projeto, em segundo plano (o painel fica ativo até o usuário fechar):

   ```bash
   uv run --no-project python "${CLAUDE_SKILL_DIR}/lcr_panel.py" --open
   ```

   - Se `${CLAUDE_SKILL_DIR}` aparecer literal (sem expandir), localize o arquivo: `find ~/.claude/plugins -name lcr_panel.py`.
   - Sem `uv`: use `python3` (ou `python`) no lugar de `uv run --no-project python`.
2. Leia a primeira linha da saída: ela traz a URL (`http://127.0.0.1:<porta>/?k=<segredo>`). Informe a URL ao usuário caso o navegador não abra sozinho.
3. Diga ao usuário: clique no MCP na grade, preencha o pop-up, clique em **Salvar** e **reinicie o `claude`** (as variáveis só são lidas na inicialização). O servidor deve ser aprovado no primeiro uso.
4. **Nunca** peça, leia, repita ou registre tokens no chat; **nunca** abra o `settings.json` do usuário para mostrar valores. O painel é o único lugar onde os tokens são digitados.
5. Para encerrar o painel, o usuário usa o botão "Encerrar" no painel ou fecha o processo.
