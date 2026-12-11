#!/usr/bin/env python3
"""
Digispark Flasher GUI — local web app, Python stdlib only.

Edit a payload .ino, Compile it, then Flash: it arms micronucleus and you
plug the board in to auto-flash. Live log streams into the page.

Run:   python3 gui.py     (then open http://127.0.0.1:8765)
Serves on localhost only; shells out to arduino-cli + micronucleus.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HOST = "127.0.0.1"
PORT = 8765
FQBN = "digistump:avr:digispark-tiny"
ROOT = os.path.dirname(os.path.abspath(__file__))  # repo folder; payloads live in ./payloads
PAYLOADS = os.path.join(ROOT, "payloads")
os.makedirs(PAYLOADS, exist_ok=True)

ARDUINO_CLI = shutil.which("arduino-cli")
MICRONUCLEUS = shutil.which("micronucleus")


class Job:
    """At most one compile/flash job at a time; streams output lines."""
    def __init__(self):
        self.lines = []
        self.running = False
        self.proc = None
        self.kind = None
        self.ok = None
        self.lock = threading.Lock()

    def emit(self, text):
        with self.lock:
            for ln in text.splitlines():
                self.lines.append(ln)

    def start(self, kind, target):
        with self.lock:
            if self.running:
                return False
            self.running = True
            self.kind = kind
            self.ok = None
            self.lines = []
        threading.Thread(target=self._run, args=(kind, target), daemon=True).start()
        return True

    def _compile(self, ino_path):
        """Returns hex path or None. Streams compiler output."""
        base = os.path.basename(ino_path)
        name = base[:-4] if base.endswith(".ino") else base
        bdir = tempfile.mkdtemp(prefix="digigui.")
        sdir = os.path.join(bdir, name)
        os.makedirs(sdir, exist_ok=True)
        shutil.copy(ino_path, os.path.join(sdir, name + ".ino"))
        outdir = os.path.join(sdir, "out")
        self.emit(f"> compiling {base} ...")
        p = subprocess.run(
            [ARDUINO_CLI, "compile", "--fqbn", FQBN, "--output-dir", outdir, sdir],
            capture_output=True, text=True,
        )
        for ln in (p.stdout + p.stderr).splitlines():
            if any(k in ln for k in ("Sketch uses", "Global variables", "error:", "Error")):
                self.emit(ln)
        hexf = os.path.join(outdir, name + ".ino.hex")
        if p.returncode != 0 or not os.path.isfile(hexf):
            self.emit(">> COMPILE FAILED")
            if p.returncode != 0:
                self.emit((p.stderr or p.stdout).strip()[-800:])
            return None
        self.emit(">> compile OK")
        return hexf

    def _run(self, kind, ino_path):
        try:
            if not ARDUINO_CLI:
                self.emit("error: arduino-cli not on PATH"); self.ok = False; return
            hexf = self._compile(ino_path)
            if not hexf:
                self.ok = False; return
            if kind == "compile":
                self.ok = True; return
            # flash
            if not MICRONUCLEUS:
                self.emit("error: micronucleus not on PATH"); self.ok = False; return
            self.emit(">> Arming flasher. Plug the board in (via the adapter) when prompted ...")
            self.proc = subprocess.Popen(
                [MICRONUCLEUS, "--no-ansi", "--run", hexf],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
            )
            last_pct = None
            for ln in self.proc.stdout:
                ln = ln.rstrip("\n")
                if "Device not configured" in ln:
                    continue  # macOS reconnect noise
                if "% complete" in ln:
                    # collapse spammy progress: keep one line per stage/10%
                    if ln == last_pct:
                        continue
                    last_pct = ln
                self.emit(ln)
            self.proc.wait()
            self.ok = (self.proc.returncode == 0)
            self.emit(">> flash done." if self.ok else ">> flash ended (timeout? replug and retry).")
        except Exception as e:
            self.emit(f"error: {e}")
            self.ok = False
        finally:
            self.running = False
            self.proc = None

    def stop(self):
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
            self.emit(">> stopped.")


JOB = Job()


def list_payloads():
    try:
        return sorted(f for f in os.listdir(PAYLOADS) if f.endswith(".ino"))
    except FileNotFoundError:
        return []


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass  # quiet

    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def _safe(self, name):
        name = os.path.basename(name or "")
        if not name.endswith(".ino"):
            name += ".ino"
        return os.path.join(PAYLOADS, name)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/":
            self._send(200, PAGE, "text/html; charset=utf-8"); return
        if u.path == "/payloads":
            self._send(200, {"files": list_payloads()}); return
        if u.path == "/load":
            p = self._safe(q.get("name", [""])[0])
            try:
                with open(p) as f:
                    self._send(200, {"name": os.path.basename(p), "code": f.read()})
            except OSError:
                self._send(404, {"error": "not found"})
            return
        if u.path == "/log":
            since = int(q.get("since", ["0"])[0])
            with JOB.lock:
                lines = JOB.lines[since:]
                total = len(JOB.lines)
            self._send(200, {"lines": lines, "next": total,
                             "running": JOB.running, "ok": JOB.ok, "kind": JOB.kind})
            return
        self._send(404, {"error": "no route"})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/save":
            b = self._body()
            p = self._safe(b.get("name"))
            if b.get("new") and os.path.exists(p):
                self._send(409, {"error": f"{os.path.basename(p)} already exists"}); return
            try:
                with open(p, "w") as f:
                    f.write(b.get("code", ""))
            except OSError as e:
                self._send(500, {"error": f"could not save {os.path.basename(p)}: {e.strerror}"}); return
            self._send(200, {"saved": os.path.basename(p), "files": list_payloads()})
            return
        if u.path in ("/compile", "/flash"):
            b = self._body()
            p = self._safe(b.get("name"))
            # persist current editor contents first
            if "code" in b:
                with open(p, "w") as f:
                    f.write(b["code"])
            if not os.path.isfile(p):
                self._send(400, {"error": "save a payload first"}); return
            kind = "compile" if u.path == "/compile" else "flash"
            if not JOB.start(kind, p):
                self._send(409, {"error": "a job is already running"}); return
            self._send(200, {"started": kind})
            return
        if u.path == "/stop":
            JOB.stop()
            self._send(200, {"stopped": True})
            return
        self._send(404, {"error": "no route"})


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Digispark Flasher</title>
<style>
  :root{
    --bg:#0f1115; --panel:#171a21; --edge:#272c37; --ink:#e6e9ef; --dim:#8b93a3;
    --accent:#4f9dff; --accent2:#2e7d32; --danger:#c0392b; --ok:#38c172; --warn:#e0a500;
    --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;}
  header{display:flex;align-items:center;gap:12px;padding:12px 16px;
    border-bottom:1px solid var(--edge);background:var(--panel);}
  header h1{font-size:15px;margin:0;font-weight:600;letter-spacing:.3px}
  header .sub{color:var(--dim);font-size:12px}
  .wrap{display:grid;grid-template-columns:1fr 1fr;gap:14px;padding:14px;
    height:calc(100vh - 54px);}
  @media(max-width:820px){.wrap{grid-template-columns:1fr;height:auto}}
  .card{background:var(--panel);border:1px solid var(--edge);border-radius:10px;
    display:flex;flex-direction:column;min-height:0;overflow:hidden}
  .card .hd{padding:10px 12px;border-bottom:1px solid var(--edge);display:flex;
    gap:8px;align-items:center;flex-wrap:wrap}
  select,input[type=text]{background:#0e1016;color:var(--ink);border:1px solid var(--edge);
    border-radius:6px;padding:6px 8px;font:13px var(--mono)}
  button{border:0;border-radius:6px;padding:7px 13px;font-weight:600;font-size:13px;
    cursor:pointer;color:#fff;background:#3a4151}
  button:hover{filter:brightness(1.1)}
  button:disabled{opacity:.45;cursor:not-allowed}
  .b-compile{background:var(--accent)} .b-flash{background:var(--accent2)}
  .b-stop{background:var(--danger)} .b-save{background:#3a4151}
  textarea{flex:1;border:0;outline:0;resize:none;background:#0e1016;color:var(--ink);
    padding:12px;font:13px/1.55 var(--mono);tab-size:2}
  .log{flex:1;overflow:auto;margin:0;padding:12px;background:#0b0d12;color:#cdd3df;
    font:12.5px/1.5 var(--mono);white-space:pre-wrap;word-break:break-word}
  .log .ok{color:var(--ok)} .log .err{color:#ff6b6b} .log .warn{color:var(--warn)}
  .status{margin-left:auto;font-size:12px;color:var(--dim)}
  .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#555;margin-right:6px;vertical-align:middle}
  .dot.run{background:var(--warn);animation:pulse 1s infinite}
  .dot.ok{background:var(--ok)} .dot.bad{background:var(--danger)}
  @keyframes pulse{50%{opacity:.3}}
  .spacer{flex:1}
  .hint{padding:6px 12px;color:var(--dim);font-size:11.5px;border-top:1px solid var(--edge)}
</style></head>
<body>
<header>
  <h1>⚡ Digispark Flasher</h1>
  <span class="sub">write · plug in · auto-flash</span>
</header>
<div class="wrap">
  <section class="card">
    <div class="hd">
      <select id="file" title="payload"></select>
      <input type="text" id="newname" placeholder="new-name" style="width:120px">
      <button class="b-save" id="new">+ New</button>
      <button class="b-save" id="save">Save</button>
      <span class="spacer"></span>
    </div>
    <textarea id="code" spellcheck="false" placeholder="// write your Digispark sketch here"></textarea>
    <div class="hint">Payloads live in ~/digispark/payloads. Save writes to disk; Compile/Flash auto-save first.</div>
  </section>
  <section class="card">
    <div class="hd">
      <button class="b-compile" id="compile">Compile</button>
      <button class="b-flash" id="flash">Flash ▸</button>
      <button class="b-stop" id="stop" disabled>Stop</button>
      <span class="status"><span class="dot" id="dot"></span><span id="state">idle</span></span>
    </div>
    <pre class="log" id="log"></pre>
    <div class="hint">Flash arms micronucleus — plug the board in via the adapter when the log says so. 60s window; replug to retry.</div>
  </section>
</div>
<script>
const $=s=>document.querySelector(s);
let since=0, poll=null;

async function j(url,opts){const r=await fetch(url,opts);return r.json();}
function body(){return JSON.stringify({name:$('#file').value||$('#newname').value||'untitled',code:$('#code').value});}

async function refreshFiles(sel,keepEditor){
  const d=await j('/payloads');
  const f=$('#file'); f.innerHTML='';
  d.files.forEach(n=>{const o=document.createElement('option');o.value=n;o.textContent=n;f.appendChild(o);});
  if(sel) f.value=sel;
  if(f.value && !keepEditor) load();
}
async function load(){
  const n=$('#file').value; if(!n)return;
  const d=await j('/load?name='+encodeURIComponent(n));
  if(d.code!=null) $('#code').value=d.code;
}
function note(msg,cls){
  const span=document.createElement('span'); span.className=cls||'';
  span.textContent=msg+'\n'; const log=$('#log'); log.appendChild(span); log.scrollTop=log.scrollHeight;
}
async function save(isNew){
  // A name typed in the new-name box wins ("save as"); otherwise save over the selected file.
  const nm=$('#newname').value.trim()||$('#file').value||'untitled';
  let d;
  try{
    d=await j('/save',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({name:nm,code:$('#code').value,new:!!isNew})});
  }catch(e){ note('save failed: GUI server not reachable (is gui.py still running?)','err'); return false; }
  if(d.error){ note('save failed: '+d.error,'err'); return false; }
  $('#newname').value='';
  await refreshFiles(d.saved,true);
  note('saved '+d.saved,'ok');
  return true;
}
function setRunning(r,ok){
  $('#compile').disabled=r; $('#flash').disabled=r; $('#stop').disabled=!r;
  $('#save').disabled=r; $('#new').disabled=r;
  const dot=$('#dot');
  dot.className='dot'+(r?' run':(ok===true?' ok':(ok===false?' bad':'')));
  $('#state').textContent = r? 'running…' : (ok===true?'success':(ok===false?'failed':'idle'));
}
function render(lines){
  const log=$('#log');
  for(const ln of lines){
    const span=document.createElement('span');
    if(/OK|done|complete|success|Thank you/.test(ln)) span.className='ok';
    else if(/FAIL|error|lost|Eep/i.test(ln)) span.className='err';
    else if(/plug|Arming|replug|timeout/i.test(ln)) span.className='warn';
    span.textContent=ln+'\n'; log.appendChild(span);
  }
  if(lines.length) log.scrollTop=log.scrollHeight;
}
async function tick(){
  const d=await j('/log?since='+since);
  if(d.lines&&d.lines.length){ render(d.lines); since=d.next; }
  setRunning(d.running,d.ok);
  if(!d.running && poll){ clearInterval(poll); poll=null; }
}
function startPoll(){ if(poll)return; poll=setInterval(tick,400); }
async function run(kind){
  $('#log').innerHTML=''; since=0;
  const r=await j('/'+kind,{method:'POST',headers:{'Content-Type':'application/json'},body:body()});
  if(r.error){ alert(r.error); return; }
  setRunning(true,null); startPoll();
}
$('#file').onchange=load;
$('#save').onclick=()=>save(false);
$('#new').onclick=()=>{const n=$('#newname').value.trim();
  if(!n){note('type a name in the new-name box first, then click + New','warn');$('#newname').focus();return;}
  $('#code').value='#include "DigiKeyboard.h"\n\nvoid setup(){\n  DigiKeyboard.delay(4000);\n  DigiKeyboard.sendKeyStroke(0);\n\n}\n\nvoid loop(){}\n';
  save(true).then(ok=>{ if(!ok) load(); });};  // on failure, put the selected file back in the editor
$('#compile').onclick=()=>run('compile');
$('#flash').onclick=()=>run('flash');
$('#stop').onclick=()=>j('/stop',{method:'POST'});
refreshFiles();
</script>
</body></html>
"""


def main():
    srv = ThreadingHTTPServer((HOST, PORT), H)
    print(f"Digispark Flasher GUI → http://{HOST}:{PORT}")
    print(f"  arduino-cli : {ARDUINO_CLI or 'NOT FOUND'}")
    print(f"  micronucleus: {MICRONUCLEUS or 'NOT FOUND'}")
    print(f"  payloads    : {PAYLOADS}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
