# MCPs do time e painel `/lcr:painel`

> Desenho de segurança sujeito a aprovação humana (CLAUDE.md: mudanças de segurança são decisão do time).

## Catálogo

Fonte única: `plugins/lcr/skills/painel/catalog.json` (sem credenciais). O `setup.sh` gera o `.mcp.json` do projeto a partir dele; o painel usa o mesmo arquivo.

| MCP | Tipo | Autenticação | Como configurar |
|---|---|---|---|
| `github` | HTTP remoto (`api.githubcopilot.com/mcp/`) | PAT no header (`GITHUB_PERSONAL_ACCESS_TOKEN`) | Painel: token fine-grained, só os repos necessários |
| `azure-devops` | local `npx @azure-devops/mcp@2.11.1 <org> --authentication pat` (Node 20+) | PAT; o servidor exige `PERSONAL_ACCESS_TOKEN` = base64(`<qualquer>:<PAT>`), o painel faz a codificação | Painel: organização + PAT (escopos Code e Work Items em leitura) |
| `newrelic` | HTTP remoto (`mcp.newrelic.com/mcp/`; EU/JP via `LCR_NEWRELIC_URL`) | **OAuth** (a doc atual do New Relic orienta só OAuth no Claude Code; API key "não funciona como descrito") | Sem token: no claude `/mcp` → `newrelic` → login no navegador |
| `sqlserver` | local `npx @connorbritain/mssql-mcp-server@0.7.0` com `READONLY=true` | login SQL (`SQL_AUTH_MODE=sql`) | Painel: servidor, banco, usuário, senha. **Use um login com só SELECT (`db_datareader`)**: o `READONLY` do servidor é uma camada, a permissão no banco é a garantia (constitution, regra 11) |
| `postgres` | local `uvx --python 3.12 --overrides scripts/postgres-mcp-overrides.txt postgres-mcp==0.3.0 --access-mode=restricted` | URI com senha (`DATABASE_URI`) | Painel: string de conexão; usuário do banco só com SELECT. O arquivo `scripts/postgres-mcp-overrides.txt` é copiado para o projeto pelo `setup.sh` e pelo botão "Adicionar ao .mcp.json": sem ele o pacote não instala (a `pglast==7.2.0` que ele fixa saiu do PyPI). No Windows use `127.0.0.1` em vez de `localhost` na string de conexão se o banco só escutar em IPv4 |

## Onde os tokens ficam

Bloco `env` do `settings.json` **do usuário** (`~/.claude/settings.json`, ou `$CLAUDE_CONFIG_DIR/settings.json`). O `.mcp.json` versionado só referencia `${VARIAVEL}` (inclusive com padrão, `${VAR:-valor}`). Provado em experimento: Claude Code expande `${VAR}` em `headers` (HTTP) e `args`/`env` (stdio) usando o `env` do `settings.json` do usuário; sem a variável, o servidor recebe o texto literal e o `claude mcp list` avisa `Missing environment variables`. Alternativa sem painel: variável de ambiente do sistema (o painel respeita e mostra "vem do ambiente").

## Modelo de segurança do painel (`lcr_panel.py`, só biblioteca padrão)

- Escuta só em `127.0.0.1`, porta aleatória (ou `--port`); encerra por inatividade (60 min) ou pelo botão.
- Segredo de sessão aleatório na URL de abertura, exigido em toda requisição (`X-LCR-Token`); cabeçalho `Host` validado (anti DNS-rebinding); `Origin`, se presente, tem de ser o próprio painel; POST só `application/json`.
- Só grava variáveis do catálogo (lista fechada), sem caracteres de controle; nunca devolve segredos à tela depois de salvos (mostra apenas "já configurado"); não há log de acesso.
- Escrita atômica do `settings.json` preservando as demais chaves; recusa sobrescrever arquivo inválido. Permissão restrita: POSIX `chmod 600`; Windows `icacls` remove a herança e concede só ao usuário (melhor esforço).
- Nenhum token é gravado em arquivo do repositório.

## Riscos conhecidos (decisão humana)

1. Variáveis no `env` do `settings.json` ficam visíveis a **qualquer processo que o claude execute** (por exemplo, comandos de shell do agente podem ler `$GITHUB_PERSONAL_ACCESS_TOKEN`). Mitigação: tokens com o mínimo de escopo, logins de banco só-leitura, prazo curto de validade.
2. O arquivo guarda os valores em texto (como o `~/.claude.json` do próprio Claude Code); não usa o chaveiro do sistema operacional.
3. `.mcp.json` gerado no Windows usa `cmd /c npx` (exigência do Claude Code no Windows); em time misto, gere no SO da maioria e ajuste.
4. O botão "Testar conexão" envia o token ao serviço correspondente (GitHub: `api.github.com/user`); nos demais testa só alcance de rede.

## Atualizar

`claude plugin marketplace update` e `claude plugin update lcr` (ou aba **Installed** do `/plugin`). Para publicar uma versão: suba o repositório e aumente `version` em `plugins/lcr/.claude-plugin/plugin.json` e no `marketplace.json`.

## Abertura automática

O plugin traz um hook `SessionStart` (`plugins/lcr/hooks/hooks.json`) que roda `lcr_panel.py auto` ao iniciar o claude. Ele abre o painel no navegador **somente** se o `.mcp.json` do projeto tiver algum MCP com variável obrigatória ainda sem valor (no painel ou no ambiente), no máximo uma vez por hora (carimbo de hora em `~/.claude/lcr-panel-auto.json`, sem segredo). Tudo configurado = não abre nada. Desligar: variável de ambiente `LCR_PANEL_AUTO=0`. O hook é silencioso (a saída de hooks entra no contexto do agente) e nunca bloqueia a sessão.

## Abrir o painel ao subir o front (npm)

`scripts/lcr-painel.js` (copiado pelo `adopt.sh`) localiza o plugin instalado e roda o mesmo `auto`. No `package.json` do projeto:

```json
"scripts": { "predev": "node scripts/lcr-painel.js", "dev": "..." }
```

Assim, `npm run dev` abre o painel antes do servidor, só se faltar configurar algum MCP (no máx. 1x/hora; `LCR_PANEL_AUTO=0` desliga). Nunca falha o `npm run dev`.
