#!/usr/bin/env python3
"""lcr_panel.py - painel local para configurar os MCPs do time (Lucere).

Somente biblioteca padrao. Uso:
  lcr_panel.py [--project DIR] [--port N] [--open] [--idle-minutes N]   sobe o painel
  lcr_panel.py mcp-json --mcps github,postgres                          imprime um .mcp.json (sem credenciais)
  lcr_panel.py project-settings --dir DIR --repo OWNER/REPO ...         mescla .claude/settings.json do projeto

Seguranca (desenho):
  * escuta SOMENTE em 127.0.0.1 (porta aleatoria ou --port);
  * segredo de sessao aleatorio (na URL de abertura) exigido em toda requisicao;
  * cabecalho Host validado (anti DNS-rebinding) e Origin, quando presente, tem de ser o proprio painel;
  * POST so com Content-Type application/json (bloqueia formularios cross-site);
  * so grava variaveis que existem no catalogo (lista fechada);
  * valores de segredo nunca voltam para a tela nem vao para log (logs de acesso desligados);
  * os valores ficam no bloco "env" do settings.json do USUARIO (~/.claude ou CLAUDE_CONFIG_DIR),
    com permissao restrita; NADA e gravado em arquivo do repositorio.
"""
import argparse
import base64
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "0.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(HERE, "catalog.json")
VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")
MAX_VALUE = 4096

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------- catalogo
def load_catalog():
    with open(CATALOG_PATH, encoding="utf-8") as f:
        return json.load(f)["mcps"]


def catalog_by_id(cat):
    return {m["id"]: m for m in cat}


# ---------------------------------------------------------------- settings do usuario
def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def settings_path():
    return os.path.join(config_dir(), "settings.json")


class SettingsError(Exception):
    pass


def read_settings():
    p = settings_path()
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            txt = f.read()
        return json.loads(txt) if txt.strip() else {}
    except (OSError, ValueError) as e:
        raise SettingsError("nao consegui ler %s (%s). Corrija o arquivo; o painel nao o sobrescreve." % (p, type(e).__name__))


def restrict_permissions(path):
    """Somente o usuario le/escreve. POSIX: chmod 600. Windows: remove heranca e concede so ao usuario."""
    try:
        if os.name == "nt":
            user = os.environ.get("USERNAME")
            if user:
                subprocess.run(["icacls", path, "/inheritance:r", "/grant:r", "%s:(F)" % user],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        else:
            os.chmod(path, 0o600)
    except Exception:
        pass


def write_settings(data):
    p = settings_path()
    d = os.path.dirname(p)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        restrict_permissions(tmp)
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


_settings_lock = threading.Lock()


def stored_env():
    try:
        e = read_settings().get("env", {})
        return e if isinstance(e, dict) else {}
    except SettingsError:
        return {}


def effective_value(name):
    """(valor, origem) — painel (settings.json) tem precedencia sobre o ambiente do processo."""
    e = stored_env()
    if e.get(name):
        return str(e[name]), "painel"
    if os.environ.get(name):
        return os.environ[name], "ambiente"
    return None, None


def expand(s, getter):
    def rep(m):
        v = getter(m.group(1))
        if v:
            return v
        return m.group(2) if m.group(2) is not None else ""
    return VAR_RE.sub(rep, s)


# ---------------------------------------------------------------- operacoes
def encode_value(var, value):
    if var.get("encode") == "azdo-pat":
        return base64.b64encode(("lcr:" + value).encode("utf-8")).decode("ascii")
    return value


def valid_value(v):
    return isinstance(v, str) and 0 < len(v) <= MAX_VALUE and not re.search(r"[\x00-\x1f\x7f]", v)


def save_values(mcp, values, clear):
    names = {v["name"]: v for v in mcp["vars"]}
    for k in list(values) + list(clear):
        if k not in names:
            raise ValueError("variavel fora do catalogo: %r" % k)
    with _settings_lock:
        data = read_settings()
        env = data.get("env")
        if not isinstance(env, dict):
            env = {}
        for k, v in values.items():
            v = v.strip() if isinstance(v, str) else v
            if v == "":
                continue
            if not valid_value(v):
                raise ValueError("valor invalido para %s (vazio, longo demais ou com caracteres de controle)" % k)
            env[k] = encode_value(names[k], v)
        for k in clear:
            env.pop(k, None)
        data["env"] = env
        write_settings(data)


def project_mcp_path(project):
    return os.path.join(project, ".mcp.json")


def read_project_mcp(project):
    p = project_mcp_path(project)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def platform_server(server, windows=None):
    """No Windows o Claude Code exige o wrapper `cmd /c` para servidores iniciados por npx."""
    srv = json.loads(json.dumps(server))
    if (os.name == "nt" if windows is None else windows) and srv.get("command") == "npx":
        srv = dict(srv, command="cmd", args=["/c", "npx"] + srv["args"])
    return srv


def install_files(project, mcp):
    """Copia para o projeto os arquivos de apoio do MCP (campo "files" do catalogo: destino -> arquivo do plugin).
    Nao sobrescreve arquivo existente. Devolve os destinos criados."""
    created = []
    for dest, src in (mcp.get("files") or {}).items():
        target = os.path.normpath(os.path.join(project, dest))
        if not target.startswith(os.path.normpath(project) + os.sep):
            raise ValueError("destino invalido no catalogo: %s" % dest)
        if os.path.exists(target):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(HERE, src), target)
        created.append(dest)
    return created


def enable_in_project(project, mcp):
    p = project_mcp_path(project)
    try:
        data = read_project_mcp(project)
    except ValueError:
        raise ValueError(".mcp.json do projeto nao e um JSON valido; corrija antes.")
    install_files(project, mcp)
    servers = data.setdefault("mcpServers", {})
    if mcp["id"] in servers:
        return False
    servers[mcp["id"]] = platform_server(mcp["server"])
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return True


def mcp_state(mcp, project):
    vs = []
    for v in mcp["vars"]:
        val, src = effective_value(v["name"])
        item = {k: v.get(k) for k in ("name", "label", "secret", "required", "help", "placeholder", "default")}
        item["is_set"] = bool(val)
        item["source"] = src
        if val and not v.get("secret") and not v.get("encode"):
            item["value"] = val
        vs.append(item)
    configured = all(x["is_set"] for x in vs if x["required"])
    try:
        in_project = mcp["id"] in read_project_mcp(project).get("mcpServers", {})
    except ValueError:
        in_project = False
    return {"id": mcp["id"], "title": mcp["title"], "description": mcp["description"], "kind": mcp["kind"],
            "oauth": bool(mcp.get("oauth")), "note": mcp.get("note"), "vars": vs,
            "configured": configured, "in_project": in_project}


def test_connection(mcp):
    t = mcp.get("test") or {}
    kind = t.get("type")
    if kind == "http-get":
        token, _ = effective_value(t["var"])
        if not token:
            return {"ok": False, "msg": "Falta preencher o token."}
        req = urllib.request.Request(t["url"], headers={t["auth_header"]: t.get("auth_prefix", "") + token,
                                                       "User-Agent": "lcr-panel", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return {"ok": True, "msg": "Conectado! O token funcionou (HTTP %d)." % r.status}
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return {"ok": False, "msg": "O token foi recusado (HTTP %d). Confira se ele está certo e se não expirou." % e.code}
            return {"ok": False, "msg": "O servidor respondeu com erro (HTTP %d). Tente de novo em instantes." % e.code}
        except Exception as e:
            return {"ok": False, "msg": "Não consegui falar com o servidor (%s). Verifique sua internet ou VPN." % type(e).__name__}
    if kind == "http-init":
        token, _ = effective_value(t["var"])
        if not token:
            return {"ok": False, "msg": "Falta preencher o token."}
        url = expand(mcp["server"]["url"], lambda n: effective_value(n)[0])
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "lcr-panel", "version": VERSION}}}).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            t["auth_header"]: t.get("auth_prefix", "") + token})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return {"ok": True, "msg": "Conectado! Tudo certo (HTTP %d)." % r.status}
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return {"ok": False, "msg": "O token foi recusado (HTTP %d). Confira se ele está certo e se não expirou." % e.code}
            return {"ok": False, "msg": "O servidor respondeu com erro (HTTP %d). Tente de novo em instantes." % e.code}
        except Exception as e:
            return {"ok": False, "msg": "Não consegui falar com o servidor (%s). Verifique sua internet ou VPN." % type(e).__name__}
    if kind == "tcp":
        host, port = t.get("host"), t.get("port")
        if "host_var" in t:
            host = effective_value(t["host_var"])[0]
            port = int(effective_value(t.get("port_var", ""))[0] or t.get("port_default", 0)) if t.get("port_var") else t.get("port_default")
        if "uri_var" in t:
            uri = effective_value(t["uri_var"])[0]
            if not uri:
                return {"ok": False, "msg": "Falta preencher a string de conexão."}
            u = urllib.parse.urlparse(uri)
            host, port = u.hostname, u.port or t.get("port_default")
        if "url_var" in t:
            u = urllib.parse.urlparse(effective_value(t["url_var"])[0] or "")
            host, port = u.hostname, u.port or 443
        if not host or not port:
            return {"ok": False, "msg": "Falta preencher o servidor e a porta."}
        try:
            socket.create_connection((host, int(port)), timeout=5).close()
            return {"ok": True, "msg": "O servidor %s:%s respondeu. O login (token ou senha) só é conferido quando o Claude usar a conexão." % (host, port)}
        except Exception as e:
            return {"ok": False, "msg": "Não consegui alcançar %s:%s (%s). Confira o endereço, a porta e se a VPN está ligada." % (host, port, type(e).__name__)}
    return {"ok": False, "msg": "Esta conexão não tem teste automático."}


def find_bash():
    b = shutil.which("bash")
    if b and "system32" not in b.lower():
        return b
    for c in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
        if os.path.exists(c):
            return c
    return b


def status_info(project):
    def tool(n):
        return shutil.which(n)
    p = settings_path()
    perm = None
    if os.path.exists(p) and os.name != "nt":
        perm = oct(os.stat(p).st_mode & 0o777)
    plugin = None
    sp = os.path.join(project, ".claude", "settings.json")
    if os.path.exists(sp):
        try:
            with open(sp, encoding="utf-8") as f:
                ep = json.load(f).get("enabledPlugins", {})
            plugin = any(k.startswith("lcr@") and ep[k] for k in ep)
        except Exception:
            plugin = None
    try:
        servers = sorted(read_project_mcp(project).get("mcpServers", {}))
    except ValueError:
        servers = None
    return {
        "project": project, "settings_path": p, "settings_exists": os.path.exists(p), "settings_perm": perm,
        "tools": {n: bool(tool(n)) for n in ("claude", "uv", "uvx", "node", "npx", "git", "bash")},
        "project_mcp_servers": servers, "project_plugin_enabled": plugin,
        "has_validate_script": os.path.exists(os.path.join(project, "scripts", "validate-structure.sh")),
    }


def run_validate(project):
    script = os.path.join(project, "scripts", "validate-structure.sh")
    bash = find_bash()
    if not os.path.exists(script) or not bash:
        return {"ok": False, "output": "scripts/validate-structure.sh ou bash nao encontrado."}
    try:
        r = subprocess.run([bash, "scripts/validate-structure.sh"], cwd=project, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=90)
        return {"ok": r.returncode == 0, "output": (r.stdout + r.stderr)[-6000:]}
    except Exception as e:
        return {"ok": False, "output": "falha ao executar: %s" % type(e).__name__}


# ---------------------------------------------------------------- HTTP
PAGE = r"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Painel lcr</title><style>
:root{color-scheme:light;--bg:#f5f7fa;--fg:#1c2330;--mut:#5f6b7c;--card:#fff;--bd:#e1e5ea;--pri:#2f5bea;--pri-soft:#eef2fe;--ok:#0f8a4f;--ok-soft:#e8f6ee;--bad:#c0392b;--bad-soft:#fdeeec}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--fg);display:flex;min-height:100vh}
nav{width:210px;background:#fff;border-right:1px solid var(--bd);padding:20px 0;flex:none;display:flex;flex-direction:column}nav h1{font-size:15px;margin:0 20px 18px;color:var(--fg)}
nav h1 span{color:var(--pri)}nav .item{margin:0 10px;padding:9px 12px;border-radius:8px;background:var(--pri-soft);color:var(--pri);font-weight:600}nav .end{margin-top:auto;padding:0 16px}
nav .end button{width:100%;background:#fff;border:1px solid var(--bd);color:var(--mut);border-radius:8px;padding:8px;font:inherit;cursor:pointer}nav .end button:hover{background:var(--bg);color:var(--fg)}
main{flex:1;padding:24px;max-width:1100px}h2{margin:0 0 6px}.mut{color:var(--mut)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;margin-top:18px}
.tile{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px;cursor:pointer;text-align:left;font:inherit;color:inherit;display:flex;flex-direction:column;gap:8px;min-height:140px;transition:border-color .15s,transform .15s}
.tile:hover,.tile:focus-visible{border-color:var(--pri);transform:translateY(-1px);outline:none}.tile strong{font-size:15px}
.tile .d{color:var(--mut);font-size:13px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}.tile .row{margin-top:auto}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.badge{font-size:12px;padding:2px 8px;border-radius:99px;border:1px solid var(--bd);color:var(--mut)}
.badge.ok{color:var(--ok);border-color:transparent;background:var(--ok-soft)}.badge.no{color:var(--bad);border-color:transparent;background:var(--bad-soft)}
.tile .top{display:flex;justify-content:space-between;align-items:center;gap:8px}.tile .go{color:var(--pri);font-size:13px;white-space:nowrap;flex:none;align-self:flex-start}
dialog{border:1px solid var(--bd);border-radius:14px;background:var(--card);color:var(--fg);padding:0;width:min(560px,calc(100vw - 32px));box-shadow:0 20px 50px #1018281f}dialog::backdrop{background:#10182859}
.actions{display:flex;gap:8px;justify-content:flex-end;align-items:center;flex-wrap:wrap;margin-top:20px;padding-top:14px;border-top:1px solid var(--bd)}
.dh{display:flex;align-items:center;gap:10px;padding:16px 18px;border-bottom:1px solid var(--bd)}.dh strong{flex:1;font-size:16px}.x{background:none;border:0;color:var(--mut);font-size:20px;cursor:pointer;line-height:1}
.db{padding:4px 18px 18px;max-height:70vh;overflow:auto}
label{display:block;font-size:12px;color:var(--mut);margin:12px 0 3px}input.sec{-webkit-text-security:disc;text-security:disc}input{width:100%;padding:9px 11px;border:1px solid var(--bd);border-radius:8px;background:#fff;color:var(--fg);font:inherit}input:focus{outline:2px solid var(--pri-soft);border-color:var(--pri)}
button.b{background:var(--pri);color:#fff;border:1px solid var(--pri);border-radius:8px;padding:8px 16px;font:inherit;font-weight:600;cursor:pointer}button.b:hover{filter:brightness(1.08)}
button.s{background:#fff;color:var(--fg);border:1px solid var(--bd);font-weight:500}button.s:hover{background:var(--bg);filter:none}button.d{color:var(--bad)}
.msg{margin-top:10px;font-size:13px}.msg.ok{color:var(--ok)}.msg.no{color:var(--bad)}small{color:var(--mut)}
@media(max-width:640px){body{flex-direction:column}nav{width:auto;flex-direction:row;align-items:center;padding:8px}nav h1{margin:0 12px}nav .item{display:none}nav .end{margin:0 0 0 auto}main{padding:16px}}
</style></head><body><nav><h1><span>lcr</span> · painel</h1><div class="item">Conexões (MCPs)</div><div class="end"><button id="quit">Fechar o painel</button></div></nav>
<main id="m"></main><dialog id="dlg"></dialog><script>
const K=(new URLSearchParams(location.search).get('k'))||sessionStorage.getItem('k')||'';
try{sessionStorage.setItem('k',K)}catch(e){}history.replaceState(null,'',location.pathname);
const $=(t,a={},...c)=>{const e=document.createElement(t);for(const k in a){if(k==='class')e.className=a[k];else if(k.startsWith('on'))e[k]=a[k];else e.setAttribute(k,a[k])}for(const x of c.flat())e.append(x);return e};
async function api(p,b){const r=await fetch(p,{method:b?'POST':'GET',headers:{'X-LCR-Token':K,...(b?{'Content-Type':'application/json'}:{})},body:b?JSON.stringify(b):undefined});
 let j={};try{j=await r.json()}catch(e){}if(!r.ok)throw new Error(j.error||('HTTP '+r.status));return j}
const M=document.getElementById('m'),D=document.getElementById('dlg');let S=null;
function msg(el,ok,t){el.className='msg '+(ok?'ok':'no');el.textContent=t}
function badges(m){return [m.oauth?$('span',{class:'badge'},'Login pelo navegador'):$('span',{class:'badge '+(m.configured?'ok':'no')},m.configured?'✓ Pronto':'Falta configurar'),$('span',{class:'badge'},m.in_project?'Ativo neste projeto':'Desativado neste projeto')]}
async function render(keep,note){try{S=await api('/api/state')}catch(e){M.replaceChildren($('p',{class:'msg no'},e.message));return}
 M.replaceChildren($('h2',{},'Conexões do Claude'),$('p',{class:'mut'},'Escolha uma ferramenta para conectar ao Claude. Seus tokens ficam guardados só no seu computador ('+S.settings_path+') e nunca vão para o repositório. Depois de salvar, feche e abra o Claude de novo.'),
  $('div',{class:'grid'},...S.mcps.map(m=>$('button',{class:'tile',onclick:()=>openMcp(m.id)},$('div',{class:'top'},$('strong',{},m.title),$('span',{class:'go'},'Configurar →')),$('div',{class:'d'},m.description),$('div',{class:'row'},...badges(m))))));
 if(keep&&D.open)openMcp(keep,note)}
function openMcp(id,note){const m=S.mcps.find(x=>x.id===id);const inputs={};const res=$('div',{class:'msg'});
 const body=$('div',{class:'db'},$('p',{class:'mut'},m.description));if(m.note)body.append($('p',{},m.note));
 for(const v of m.vars){const i=$('input',{type:'text',class:v.secret?'sec':'',name:'lcr-'+Math.random().toString(36).slice(2),autocomplete:'off','data-lpignore':'true','data-1p-ignore':'true','data-form-type':'other',spellcheck:'false',placeholder:v.is_set&&(v.secret||!('value' in v))?'•••••••• já salvo (deixe em branco para manter)':(v.placeholder||v.default||'')});
  if(!v.secret&&'value' in v)i.value=v.value;inputs[v.name]=i;
  body.append($('label',{},v.label+(v.required?' *':'')+(v.source==='ambiente'?' · já definido no Windows/sistema':'')),i);if(v.help)body.append($('small',{},v.help))}
 const act=$('div',{class:'actions'});
 if(m.vars.some(v=>v.is_set&&v.source==='painel'))act.append($('button',{class:'b s d',onclick:async()=>{if(!confirm('Apagar os dados salvos de '+m.title+'?'))return;try{await api('/api/save',{id:m.id,values:{},clear:m.vars.map(v=>v.name)});await render(m.id,'Pronto, os dados foram apagados.')}catch(e){msg(res,false,e.message)}}},'Apagar dados'));
 if(!m.in_project)act.append($('button',{class:'b s',onclick:async()=>{try{const r=await api('/api/enable',{id:m.id});await render(m.id,r.added?'Ativado neste projeto. Nenhum token foi gravado no repositório.':'Já estava ativo neste projeto.')}catch(e){msg(res,false,e.message)}}},'Ativar neste projeto'));
 act.append($('button',{class:'b s',onclick:async()=>{msg(res,true,'Testando a conexão…');try{const r=await api('/api/test',{id:m.id});msg(res,r.ok,r.msg)}catch(e){msg(res,false,e.message)}}},'Testar conexão'));
 act.append($('button',{class:'b',onclick:async()=>{const values={};for(const k in inputs)if(inputs[k].value.trim())values[k]=inputs[k].value;
   try{await api('/api/save',{id:m.id,values});for(const k in inputs)if(m.vars.find(v=>v.name===k).secret)inputs[k].value='';await render(m.id,'Tudo salvo! Feche e abra o Claude de novo para usar.')}catch(e){msg(res,false,e.message)}}},'Salvar'));
 body.append(act,res);if(note)msg(res,true,note);
 D.replaceChildren($('div',{class:'dh'},$('strong',{},m.title),...badges(m),$('button',{class:'x',title:'Fechar',onclick:()=>D.close()},'×')),body);
 if(!D.open){D.showModal();const first=body.querySelector('input');if(first)first.focus()}}
D.addEventListener('click',e=>{if(e.target===D)D.close()});
document.getElementById('quit').onclick=async()=>{if(!confirm('Fechar o painel?'))return;try{await api('/api/quit',{})}catch(e){}document.body.textContent='Painel fechado. Já pode fechar esta aba.'};
render();</script></body></html>"""


class Server(ThreadingHTTPServer):
    daemon_threads = True


def make_handler(ctx):
    class H(BaseHTTPRequestHandler):
        server_version = "lcr-panel"
        sys_version = ""

        def log_message(self, *a):  # nunca registrar nada (evita vazar valores)
            pass

        def _send(self, code, body, ctype="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _guard(self, need_json=False, allow_query=False):
            host = self.headers.get("Host", "")
            if host not in ctx["hosts"]:
                self._send(403, {"error": "host invalido"})
                return None
            origin = self.headers.get("Origin")
            if origin is not None and origin not in ctx["origins"]:
                self._send(403, {"error": "origin invalido"})
                return None
            tok = self.headers.get("X-LCR-Token", "")
            if not tok and allow_query:
                tok = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("k", [""])[0]
            if not hmac.compare_digest(tok.encode(), ctx["token"].encode()):
                self._send(403, {"error": "Sessão do painel expirada. Abra o painel de novo pelo link do terminal."})
                return None
            if need_json and not self.headers.get("Content-Type", "").lower().startswith("application/json"):
                self._send(415, {"error": "use application/json"})
                return None
            ctx["last"] = time.time()
            return True

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path == "/":
                if self._guard(allow_query=True):
                    self._send(200, PAGE.encode("utf-8"), "text/html")
                return
            if not self._guard():
                return
            try:
                if path == "/api/state":
                    st = [mcp_state(m, ctx["project"]) for m in ctx["catalog"]]
                    return self._send(200, {"mcps": st, "settings_path": settings_path()})
                if path == "/api/status":
                    return self._send(200, status_info(ctx["project"]))
            except Exception as e:
                return self._send(500, {"error": "erro interno (%s)" % type(e).__name__})
            self._send(404, {"error": "Não encontrado."})

        def do_POST(self):
            if not self._guard(need_json=True):
                return
            path = urllib.parse.urlparse(self.path).path
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 65536:
                    return self._send(413, {"error": "corpo grande demais"})
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("corpo invalido")
                if path == "/api/quit":
                    self._send(200, {"ok": True})
                    threading.Thread(target=ctx["server"].shutdown, daemon=True).start()
                    return
                if path == "/api/validate":
                    return self._send(200, run_validate(ctx["project"]))
                mcp = ctx["by_id"].get(body.get("id"))
                if not mcp:
                    return self._send(404, {"error": "Conexão desconhecida."})
                if path == "/api/save":
                    vals, clr = body.get("values") or {}, body.get("clear") or []
                    if not isinstance(vals, dict) or not isinstance(clr, list):
                        raise ValueError("formato invalido")
                    save_values(mcp, vals, clr)
                    return self._send(200, {"ok": True})
                if path == "/api/test":
                    return self._send(200, test_connection(mcp))
                if path == "/api/enable":
                    return self._send(200, {"ok": True, "added": enable_in_project(ctx["project"], mcp)})
            except (ValueError, SettingsError) as e:
                return self._send(400, {"error": str(e)})
            except Exception as e:
                return self._send(500, {"error": "erro interno (%s)" % type(e).__name__})
            self._send(404, {"error": "Não encontrado."})

    return H


def serve(args):
    project = os.path.abspath(args.project)
    cat = load_catalog()
    token = secrets.token_urlsafe(32)
    ctx = {"token": token, "project": project, "catalog": cat, "by_id": catalog_by_id(cat), "last": time.time()}
    srv = Server(("127.0.0.1", args.port), None)
    port = srv.server_address[1]
    ctx["hosts"] = {"127.0.0.1:%d" % port, "localhost:%d" % port}
    ctx["origins"] = {"http://127.0.0.1:%d" % port, "http://localhost:%d" % port}
    ctx["server"] = srv
    srv.RequestHandlerClass = make_handler(ctx)
    url = "http://127.0.0.1:%d/?k=%s" % (port, token)
    print("LCR_PANEL_URL=" + url, flush=True)
    print("Painel lcr em http://127.0.0.1:%d (somente local). Ctrl+C ou botao 'Fechar o painel' para sair." % port, flush=True)

    def idle_watch():
        while True:
            time.sleep(30)
            if time.time() - ctx["last"] > args.idle_minutes * 60:
                srv.shutdown()
                return
    threading.Thread(target=idle_watch, daemon=True).start()
    if args.open:
        threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    srv.server_close()


# ---------------------------------------------------------------- subcomandos de apoio ao setup.sh
def cmd_mcp_json(args):
    by_id = catalog_by_id(load_catalog())
    out, bad = {}, []
    for n in [x.strip() for x in args.mcps.split(",") if x.strip()]:
        if n in by_id:
            out[n] = platform_server(by_id[n]["server"], True if args.windows else None)
            if args.files_dir:
                for dest in install_files(args.files_dir, by_id[n]):
                    print("arquivo de apoio criado: %s" % dest, file=sys.stderr)
        else:
            bad.append(n)
    for n in bad:
        print("MCP desconhecido: %s (disponiveis: %s)" % (n, ",".join(by_id)), file=sys.stderr)
    print(json.dumps({"mcpServers": out}, indent=2, ensure_ascii=False))
    return 0


def cmd_mcp_ids(args):
    print(" ".join(m["id"] for m in load_catalog()))
    return 0


def cmd_project_settings(args):
    p = os.path.join(args.dir, ".claude", "settings.json")
    data = {}
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except ValueError:
            print("INVALIDO", file=sys.stderr)
            return 2
    mk = data.setdefault("extraKnownMarketplaces", {})
    if os.path.isdir(args.repo):
        src = {"source": "directory", "path": os.path.abspath(args.repo)}
    elif args.repo.startswith(("http://", "https://", "git@", "ssh://")):
        src = {"source": "git", "url": args.repo}
    else:
        src = {"source": "github", "repo": args.repo}
    mk.setdefault(args.marketplace, {"source": src})
    pl = data.setdefault("enabledPlugins", {})
    pl.setdefault("lcr@%s" % args.marketplace, True)
    pl.setdefault("superpowers@claude-plugins-official", True)
    mk.setdefault("claude-plugins-official", {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}})
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("ok")
    return 0


def cmd_auto(args):
    """Chamado pelo hook SessionStart: abre o painel so se faltar configurar algum MCP do projeto.
    Silencioso (a saida de hooks entra no contexto do agente) e sempre sai com 0."""
    try:
        if os.environ.get("LCR_PANEL_AUTO") == "0":
            return 0
        project = os.path.abspath(args.project)
        try:
            servers = read_project_mcp(project).get("mcpServers", {})
        except ValueError:
            return 0
        pending = []
        for m in load_catalog():
            if m["id"] in servers and not mcp_state(m, project)["configured"]:
                pending.append(m["id"])
        if not pending:
            return 0
        state = os.path.join(config_dir(), "lcr-panel-auto.json")  # so um carimbo de hora, sem segredo
        now = time.time()
        try:
            with open(state, encoding="utf-8") as f:
                if now - json.load(f).get("last", 0) < args.cooldown_minutes * 60:
                    return 0
        except (OSError, ValueError):
            pass
        os.makedirs(config_dir(), exist_ok=True)
        with open(state, "w", encoding="utf-8") as f:
            json.dump({"last": now}, f)
        cmd = [sys.executable, os.path.abspath(__file__), "--project", project, "--open"]
        kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if os.name == "nt":
            kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP
        else:
            kw["start_new_session"] = True
        subprocess.Popen(cmd, **kw)
    except Exception:
        pass
    return 0


def main():
    ap = argparse.ArgumentParser(description="Painel lcr de MCPs")
    sub = ap.add_subparsers(dest="cmd")
    ap.add_argument("--project", default=os.getcwd())
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--open", action="store_true", help="abre o navegador")
    ap.add_argument("--idle-minutes", type=int, default=60)
    a = sub.add_parser("mcp-json")
    a.add_argument("--mcps", required=True)
    a.add_argument("--windows", action="store_true", help="forca o wrapper cmd /c npx")
    a.add_argument("--files-dir", help="projeto onde copiar os arquivos de apoio dos MCPs (campo files do catalogo)")
    sub.add_parser("mcp-ids")
    c = sub.add_parser("auto", help="uso do hook SessionStart")
    c.add_argument("--project", dest="project", default=os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    c.add_argument("--cooldown-minutes", type=int, default=60)
    b = sub.add_parser("project-settings")
    b.add_argument("--dir", required=True)
    b.add_argument("--repo", required=True)
    b.add_argument("--marketplace", default="lucere-agentic")
    args = ap.parse_args()
    if args.cmd == "mcp-json":
        sys.exit(cmd_mcp_json(args))
    if args.cmd == "auto":
        sys.exit(cmd_auto(args))
    if args.cmd == "mcp-ids":
        sys.exit(cmd_mcp_ids(args))
    if args.cmd == "project-settings":
        sys.exit(cmd_project_settings(args))
    serve(args)


if __name__ == "__main__":
    main()
