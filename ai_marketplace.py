import os
import re
import hmac
import sqlite3
import uuid
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request, render_template_string

marketplace_bp = Blueprint("ai_marketplace", __name__)
DB_PATH = os.getenv("DATABASE_PATH", "payman.sqlite3")
ADMIN_KEY = os.getenv("ADMIN_KEY", "")

AGENTS = [
    {"id":"research","name":"Research & Analysis Agent","description":"Research, source synthesis, and structured reports","deliverable":"Evidence-based report and source list","price_note":"Quote after scope review"},
    {"id":"documents","name":"Document Processing Agent","description":"Extract, classify, and transform documents","deliverable":"Output file and quality report","price_note":"Pricing based on file size and type"},
    {"id":"support","name":"Customer Support Agent","description":"Build an AI assistant based on your business information","deliverable":"Assistant prototype and deployment configuration","price_note":"Quote based on channel and volume"},
    {"id":"automation","name":"Workflow Automation Agent","description":"Automate repetitive tasks across software tools","deliverable":"Documented, testable workflow","price_note":"Quote after tool review"},
    {"id":"data","name":"Data Analysis Agent","description":"Clean, analyze, and summarize business data","deliverable":"Data output and analytical report","price_note":"Pricing based on dataset and questions"}
]

def _db():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=20000")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS agent_requests (
            id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            brief TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'new',
            created_at TEXT NOT NULL
        )
    """)
    return conn

PAGE = r"""
<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Agent Marketplace | Payman</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#182230;font-family:Arial,Helvetica,sans-serif;line-height:1.9}
header{background:#101d33;color:white;padding:28px 18px}main{max-width:980px;margin:24px auto;padding:0 16px}
h1{margin:0 0 8px;font-size:25px}.sub{color:#d5deeb}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}
.card{background:white;border:1px solid #e0e5ec;border-radius:14px;padding:18px}.card h2{font-size:18px;margin:0 0 8px}
button,input,textarea,select{font:inherit;padding:11px;border:1px solid #cbd4df;border-radius:8px;width:100%;margin:5px 0}
button{background:#17345c;color:white;border:0;cursor:pointer}.muted{color:#657286;font-size:13px}
form{background:white;border:1px solid #e0e5ec;border-radius:14px;padding:18px;margin-top:22px}
#msg{overflow-wrap:anywhere}.tag{display:inline-block;background:#eaf0f8;border-radius:20px;padding:2px 10px;font-size:12px}
</style>
<header><main><span class="tag">PAYMAN · AI MARKETPLACE</span><h1>AI Agent Marketplace</h1>
<div class="sub">Choose an agent, describe your task, and receive a project proposal.</div></main></header>
<main><div id="agents" class="grid"></div>
<form id="requestForm"><h2>Submit a Project Request</h2>
<label>Select an agent</label><select id="agent" required></select>
<label>Name</label><input id="name" maxlength="100" required>
<label>Contact email</label><input id="email" type="email" maxlength="254" required>
<label>Task description</label><textarea id="brief" rows="5" maxlength="4000" required placeholder="Describe the task and expected outcome."></textarea>
<button type="submit">Submit Request</button><p class="muted">This version records project requests only. Automated agent execution and payments remain disabled until pricing, delivery capacity, and administration are fully configured.</p>
<div id="msg" role="status"></div></form></main>
<script>
(async()=>{
 const r=await fetch('/api/agents'),items=await r.json(),grid=document.getElementById('agents'),sel=document.getElementById('agent');
 items.forEach((a,i)=>{const c=document.createElement('article');c.className='card';
 const h=document.createElement('h2');h.textContent=a.name;c.append(h);
 const p=document.createElement('p');p.textContent=a.description;c.append(p);
 const d=document.createElement('p');d.textContent='Deliverable: '+a.deliverable;c.append(d);
 const price=document.createElement('p');price.className='muted';price.textContent=a.price_note;c.append(price);grid.append(c);
 const o=document.createElement('option');o.value=a.id;o.textContent=a.name;sel.append(o);
 });
})();
document.getElementById('requestForm').addEventListener('submit',async e=>{
 e.preventDefault();const msg=document.getElementById('msg'),b=e.target.querySelector('button');b.disabled=true;msg.textContent='Submitting...';
 try{const r=await fetch('/api/agent-requests',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
 agent_id:document.getElementById('agent').value,name:document.getElementById('name').value.trim(),
 email:document.getElementById('email').value.trim(),brief:document.getElementById('brief').value.trim()
 })});const d=await r.json();if(!r.ok)throw Error(d.error||'Request submission failed');
 msg.textContent='Request submitted. Tracking ID: '+d.request_id;e.target.reset();
 }catch(err){msg.textContent=err.message}finally{b.disabled=false}
});
</script></html>
"""

@marketplace_bp.get("/agents")
def agents_page():
    return render_template_string(PAGE)

@marketplace_bp.get("/api/agents")
def agents_api():
    return jsonify(AGENTS)

@marketplace_bp.post("/api/agent-requests")
def create_agent_request():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Invalid request."), 400
    agent_id = data.get("agent_id", "")
    name = data.get("name", "").strip() if isinstance(data.get("name"), str) else ""
    email = data.get("email", "").strip() if isinstance(data.get("email"), str) else ""
    brief = data.get("brief", "").strip() if isinstance(data.get("brief"), str) else ""
    if agent_id not in {a["id"] for a in AGENTS}:
        return jsonify(error="Selected agent is invalid."), 400
    if not name or len(name) > 100 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254:
        return jsonify(error="Name or email is invalid."), 400
    if len(brief) < 10 or len(brief) > 4000:
        return jsonify(error="The task description must be between 10 and 4,000 characters."), 400
    request_id = uuid.uuid4().hex
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with _db() as conn:
            conn.execute("INSERT INTO agent_requests (id,agent_id,name,email,brief,status,created_at) VALUES (?,?,?,?,?,'new',?)",
                         (request_id, agent_id, name, email, brief, stamp))
    except sqlite3.Error:
        return jsonify(error="Unable to save your request right now. Please try again later."), 503
    return jsonify(request_id=request_id, status="new"), 201


def _admin_ok():
    supplied = request.headers.get("X-Admin-Key", "")
    return bool(ADMIN_KEY) and hmac.compare_digest(supplied, ADMIN_KEY)

@marketplace_bp.get("/admin/api/agent-requests")
def admin_agent_requests():
    if not _admin_ok():
        return jsonify(error="Unauthorized."), 401
    with _db() as conn:
        rows = conn.execute("SELECT id,agent_id,name,email,brief,status,created_at FROM agent_requests ORDER BY created_at DESC LIMIT 300").fetchall()
    return jsonify([dict(row) for row in rows])
