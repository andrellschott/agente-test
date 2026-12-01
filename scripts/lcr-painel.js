#!/usr/bin/env node
// lcr-painel.js — abre o painel de MCPs (plugin lcr) se faltar configurar algum MCP deste projeto.
// Uso: no package.json (abre só se faltar configurar; 1x/hora), "predev": "node scripts/lcr-painel.js"; manual: "painel": "node scripts/lcr-painel.js --force". Funciona em Windows, macOS e Linux
// (não depende de bash). Nunca falha nem atrasa o comando principal; LCR_PANEL_AUTO=0 desliga.
const fs = require('fs'), path = require('path'), os = require('os'), cp = require('child_process');
const force = process.argv.includes('--force');
try {
  const cfg = process.env.CLAUDE_CONFIG_DIR || path.join(os.homedir(), '.claude');
  const cache = path.join(cfg, 'plugins', 'cache');
  const found = [];
  for (const mk of fs.existsSync(cache) ? fs.readdirSync(cache) : []) {
    const lcr = path.join(cache, mk, 'lcr');
    for (const v of fs.existsSync(lcr) ? fs.readdirSync(lcr) : []) {
      const p = path.join(lcr, v, 'skills', 'painel', 'lcr_panel.py');
      if (fs.existsSync(p)) found.push({ v, p });
    }
  }
  found.sort((a, b) => a.v.localeCompare(b.v, undefined, { numeric: true }));
  if (!found.length) {
    console.log('lcr-painel: plugin lcr não instalado (claude plugin install lcr@lucere-agentic)');
  } else {
    const panel = found[found.length - 1].p;
    const tries = [['uv', ['run', '--no-project', 'python']], ['python3', []], ['python', []]];
    for (const [cmd, pre] of tries) {
      if (force) {
        // uso manual (npm run painel): abre SEMPRE, mostra a URL e fica no ar até Ctrl+C
        const r = cp.spawnSync(cmd, [...pre, '-I', panel, '--project', process.cwd(), '--open'], { stdio: 'inherit' });
        if (!r.error) break;
      } else {
        const r = cp.spawnSync(cmd, [...pre, '-I', panel, 'auto', '--project', process.cwd()], { stdio: 'ignore', timeout: 30000 });
        if (!r.error && r.status === 0) break;
      }
    }
  }
} catch (e) { /* nunca quebrar o dev */ }
process.exit(0);
