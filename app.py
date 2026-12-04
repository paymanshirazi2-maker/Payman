import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from urllib.error import URLError
from urllib.request import Request, urlopen

from flask import Flask, jsonify, request, render_template_string
from ai_marketplace import marketplace_bp
from admin_panel import admin_panel_bp

APP_NAME = "Payman"
DB_PATH = os.getenv("DATABASE_PATH", "payman.sqlite3")
RPC_URL = os.getenv("ETH_RPC_URL", "").strip()
RECEIVING_ADDRESS = os.getenv("RECEIVING_ADDRESS", "").strip()
ADMIN_KEY = os.getenv("ADMIN_KEY", "")
CHAIN_ID = int(os.getenv("CHAIN_ID", "1"))
MIN_CONFIRMATIONS = max(1, int(os.getenv("MIN_CONFIRMATIONS", "12")))
RPC_TIMEOUT = max(3, int(os.getenv("RPC_TIMEOUT", "15")))
MAX_CONTENT_LENGTH = 16 * 1024

PRODUCTS = {
    "robot_delivery": {"name": "Robot Delivery Service", "eth": "10"},
    "hardware_delivery": {"name": "Hardware Delivery Service", "eth": "5"},
    "chip_integration": {"name": "Chip Integration with a Robot or Physical Device", "eth": "20"},
    "not_a_robot": {"name": "Non-Robot Service", "eth": "1"},
}

app = Flask(__name__)
app.register_blueprint(marketplace_bp)
app.register_blueprint(admin_panel_bp)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger(APP_NAME)

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def db():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=20000")
    return conn

def init_db():
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            customer_token TEXT NOT NULL,
            product_code TEXT NOT NULL,
            product_name TEXT NOT NULL,
            amount_wei TEXT NOT NULL,
            receiving_address TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending_payment',
            tx_hash TEXT UNIQUE,
            sender TEXT,
            assigned_to TEXT,
            delivery_result TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")

def eth_to_wei(eth_value):
    return str(int(Decimal(eth_value) * Decimal(10 ** 18)))

def valid_address(value):
    return isinstance(value, str) and re.fullmatch(r"0x[a-fA-F0-9]{40}", value) is not None

def valid_tx_hash(value):
    return isinstance(value, str) and re.fullmatch(r"0x[a-fA-F0-9]{64}", value) is not None

def rpc(method, params):
    if not RPC_URL:
        raise RuntimeError("ETH_RPC_URL is not configured.")
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = Request(RPC_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=RPC_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, ValueError) as exc:
        log.warning("Ethereum RPC request failed: %s", type(exc).__name__)
        raise RuntimeError("Could not connect to the Ethereum network. Please try again later.") from exc
    if data.get("error"):
        raise RuntimeError("Invalid response from the Ethereum network.")
    return data.get("result")

def verify_payment(tx_hash, expected_wei, expected_to):
    network_id = rpc("eth_chainId", [])
    if not network_id or int(network_id, 16) != CHAIN_ID:
        raise RuntimeError("The RPC network does not match the configured network.")
    tx = rpc("eth_getTransactionByHash", [tx_hash])
    if not tx:
        return {"state": "not_found"}
    if (tx.get("to") or "").lower() != expected_to.lower():
        return {"state": "wrong_recipient"}
    if int(tx.get("value", "0x0"), 16) != int(expected_wei):
        return {"state": "wrong_amount"}
    if tx.get("chainId") and int(tx["chainId"], 16) != CHAIN_ID:
        return {"state": "wrong_network"}
    receipt = rpc("eth_getTransactionReceipt", [tx_hash])
    if not receipt or receipt.get("blockNumber") is None:
        return {"state": "confirming"}
    if int(receipt.get("status", "0x0"), 16) != 1:
        return {"state": "failed"}
    latest = rpc("eth_blockNumber", [])
    confirmations = max(0, int(latest, 16) - int(receipt["blockNumber"], 16) + 1)
    if confirmations < MIN_CONFIRMATIONS:
        return {"state": "confirming", "confirmations": confirmations}
    return {"state": "confirmed", "sender": tx.get("from", "")}

def admin_required():
    supplied = request.headers.get("X-Admin-Key", "")
    return bool(ADMIN_KEY) and hmac.compare_digest(supplied, ADMIN_KEY)

def order_dict(row):
    item = dict(row)
    item.pop("customer_token", None)
    return item

@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Request payload is too large."), 413

@app.get("/")
def home():
    return render_template_string(PUBLIC_PAGE, products=PRODUCTS, receiving_address=RECEIVING_ADDRESS)

@app.get("/health")
def health():
    return jsonify({
        "service": APP_NAME,
        "status": "online",
        "network": "Ethereum Mainnet" if CHAIN_ID == 1 else f"Chain {CHAIN_ID}",
        "payment_verification_configured": bool(RPC_URL and valid_address(RECEIVING_ADDRESS)),
        "admin_configured": bool(ADMIN_KEY),
    })

@app.get("/api/catalog")
def catalog():
    return jsonify([
        {"code": code, "name": item["name"], "price_eth": item["eth"]}
        for code, item in PRODUCTS.items()
    ])

@app.post("/api/orders")
def create_order():
    if not valid_address(RECEIVING_ADDRESS):
        return jsonify(error="The receiving address is not configured on the server."), 503
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Invalid request body."), 400
    code = data.get("product_code")
    if not isinstance(code, str) or code not in PRODUCTS:
        return jsonify(error="Selected service is invalid."), 400
    product = PRODUCTS[code]
    order_id = uuid.uuid4().hex
    customer_token = secrets.token_urlsafe(32)
    stamp = now()
    with db() as conn:
        conn.execute("""
        INSERT INTO orders
        (id, customer_token, product_code, product_name, amount_wei, receiving_address,
         status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'pending_payment', ?, ?)
        """, (order_id, customer_token, code, product["name"],
              eth_to_wei(product["eth"]), RECEIVING_ADDRESS, stamp, stamp))
    return jsonify({
        "order_id": order_id,
        "customer_token": customer_token,
        "product": product["name"],
        "amount_eth": product["eth"],
        "receiving_address": RECEIVING_ADDRESS,
        "status": "pending_payment",
        "message": "Send the exact amount to the displayed address, then submit the transaction hash."
    }), 201

@app.post("/api/orders/<order_id>/payment")
def submit_payment(order_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Invalid request body."), 400
    token = request.headers.get("X-Order-Token", "")
    tx_hash = data.get("tx_hash", "")
    if not valid_tx_hash(tx_hash):
        return jsonify(error="Invalid transaction hash."), 400
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row or not hmac.compare_digest(row["customer_token"], token):
            return jsonify(error="Order not found or access token is invalid."), 404
        if row["status"] in ("paid", "processing", "completed"):
            return jsonify(error="Payment for this order has already been confirmed.", status=row["status"]), 409
        existing = conn.execute("SELECT id FROM orders WHERE tx_hash=?", (tx_hash.lower(),)).fetchone()
        if existing and existing["id"] != order_id:
            return jsonify(error="This transaction has already been submitted for another order."), 409
    try:
        result = verify_payment(tx_hash, row["amount_wei"], row["receiving_address"])
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 503
    state = result["state"]
    messages = {
        "not_found": "Transaction not found on the network.",
        "wrong_recipient": "Transaction recipient does not match the receiving address.",
        "wrong_amount": "Transaction amount does not exactly match the order amount.",
        "wrong_network": "Transaction was not made on the configured network.",
        "failed": "Transaction failed on the network.",
    }
    if state != "confirmed":
        status = 202 if state == "confirming" else 400
        return jsonify(error=messages.get(state, "Transaction has not received the required confirmations yet."),
                       state=state, confirmations=result.get("confirmations", 0)), status
    stamp = now()
    with db() as conn:
        try:
            conn.execute("""
            UPDATE orders SET status='paid', tx_hash=?, sender=?, updated_at=?
            WHERE id=? AND status='pending_payment'
            """, (tx_hash.lower(), result["sender"], stamp, order_id))
        except sqlite3.IntegrityError:
            return jsonify(error="This transaction has already been recorded."), 409
        updated = conn.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
    if not updated or updated["status"] != "paid":
        return jsonify(error="Order status has changed. Please refresh the page."), 409
    return jsonify(message="Payment successfully confirmed on the network.", status="paid"), 200

@app.get("/admin")
def admin_page():
    return render_template_string(ADMIN_PAGE)

@app.get("/admin/api/orders")
def admin_orders():
    if not admin_required():
        return jsonify(error="Unauthorized."), 401
    with db() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 500").fetchall()
    return jsonify([order_dict(row) for row in rows])

@app.patch("/admin/api/orders/<order_id>")
def admin_update_order(order_id):
    if not admin_required():
        return jsonify(error="Unauthorized."), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Invalid request body."), 400
    allowed_status = {"pending_payment", "paid", "processing", "completed", "cancelled"}
    status = data.get("status")
    assigned = data.get("assigned_to", "")
    result = data.get("delivery_result", "")
    if status not in allowed_status:
        return jsonify(error="Requested status is invalid."), 400
    if not isinstance(assigned, str) or len(assigned) > 200:
        return jsonify(error="Assignee name is too long."), 400
    if not isinstance(result, str) or len(result) > 5000:
        return jsonify(error="Delivery report is too long."), 400
    with db() as conn:
        row = conn.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            return jsonify(error="Order not found."), 404
        current = row["status"]
        transitions = {
            "pending_payment": {"cancelled"},
            "paid": {"processing", "cancelled"},
            "processing": {"completed", "cancelled"},
            "completed": set(),
            "cancelled": set(),
        }
        if status != current and status not in transitions.get(current, set()):
            return jsonify(error="Requested status transition is not allowed."), 409
        conn.execute("""
        UPDATE orders SET status=?, assigned_to=?, delivery_result=?, updated_at=? WHERE id=?
        """, (status, assigned.strip(), result.strip(), now(), order_id))
    return jsonify(status=status)

PUBLIC_PAGE = r"""
<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payman | Service Orders</title>
<style>
body{font-family:Arial,Helvetica,sans-serif;background:#f4f6f8;color:#18202a;margin:0;padding:24px}
main{max-width:680px;margin:auto;background:white;padding:24px;border-radius:14px}
h1{margin-top:0} .service{display:block;border:1px solid #d8dee6;padding:14px;margin:10px 0;border-radius:9px}
button,input{font:inherit;padding:12px;border-radius:8px;border:1px solid #ccd3dc}
button{background:#172b4d;color:white;cursor:pointer;width:100%;margin-top:12px}
input{width:calc(100% - 26px);direction:ltr}
#result{margin-top:18px;overflow-wrap:anywhere;line-height:2}
small{color:#5d6875}
</style><main><h1>Payman</h1><p>Place a Service Order</p>
<form id="orderForm">
{% for code,p in products.items() %}
<label class="service"><input style="width:auto" type="radio" name="product_code" value="{{code}}" required>
<strong>{{p.name}}</strong> — {{p.eth}} ETH</label>
{% endfor %}
<button type="submit">Create Order</button></form>
<section id="result" hidden></section>
<script>
const form=document.getElementById('orderForm'),out=document.getElementById('result');
form.addEventListener('submit',async e=>{
 e.preventDefault();const code=new FormData(form).get('product_code');
 const b=form.querySelector('button');b.disabled=true;b.textContent='Creating order...';
 try{
  const r=await fetch('/api/orders',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({product_code:code})});
  const d=await r.json();if(!r.ok)throw Error(d.error||'Order creation failed');
  out.hidden=false;out.innerHTML='';
  const p=document.createElement('p');p.textContent='Order: '+d.order_id;out.append(p);
  const a=document.createElement('p');a.textContent='Exact amount: '+d.amount_eth+' ETH';out.append(a);
  const addr=document.createElement('p');addr.textContent='Receiving address: '+d.receiving_address;out.append(addr);
  const copy=document.createElement('button');copy.type='button';copy.textContent='Copy Address';copy.onclick=()=>navigator.clipboard.writeText(d.receiving_address);out.append(copy);
  const note=document.createElement('p');note.textContent='After sending the exact amount, enter the transaction hash. Payment is confirmed only after automatic network verification and the required confirmations.';out.append(note);
  const input=document.createElement('input');input.placeholder='Transaction hash 0x...';input.id='txHash';out.append(input);
  const send=document.createElement('button');send.type='button';send.textContent='Verify and Submit Payment';out.append(send);
  const msg=document.createElement('p');out.append(msg);
  send.onclick=async()=>{send.disabled=true;msg.textContent='Verifying on the network...';
   try{const pr=await fetch('/api/orders/'+d.order_id+'/payment',{method:'POST',headers:{'Content-Type':'application/json','X-Order-Token':d.customer_token},body:JSON.stringify({tx_hash:input.value.trim()})});
    const pd=await pr.json();msg.textContent=pd.message||pd.error||'Unknown result';
   }catch(err){msg.textContent=err.message}finally{send.disabled=false}
  };
 }catch(err){out.hidden=false;out.textContent=err.message}
 finally{b.disabled=false;b.textContent='Create Order'}
});
</script></main></html>
"""

ADMIN_PAGE = r"""
<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payman Admin</title><style>
body{font-family:Arial,Helvetica,sans-serif;background:#f4f6f8;padding:20px;color:#18202a}
main{max-width:1000px;margin:auto}input,textarea,select,button{font:inherit;padding:9px;margin:5px;border:1px solid #ccd3dc;border-radius:6px}
.card{background:white;padding:15px;margin:12px 0;border-radius:10px;overflow-wrap:anywhere}
button{cursor:pointer} .wide{width:95%}
</style><main><h2>Payman Order Management</h2>
<p>Enter your admin key. It is kept only in this page session.</p>
<input id="key" type="password" placeholder="Admin key" class="wide">
<button onclick="loadOrders()">Sign In and Load Orders</button><div id="orders"></div></main>
<script>
async function loadOrders(){
 const key=document.getElementById('key').value,box=document.getElementById('orders');box.textContent='Loading...';
 try{const r=await fetch('/admin/api/orders',{headers:{'X-Admin-Key':key}});const data=await r.json();if(!r.ok)throw Error(data.error||'Error');
 box.innerHTML='';data.forEach(o=>{
  const card=document.createElement('section');card.className='card';
  const title=document.createElement('h3');title.textContent=o.product_name+' | '+o.amount_wei+' wei';card.append(title);
  const info=document.createElement('p');info.textContent='ID: '+o.id+' | Status: '+o.status+' | Time: '+o.created_at;card.append(info);
  const tx=document.createElement('p');tx.textContent='Transaction: '+(o.tx_hash||'Not submitted');card.append(tx);
  const assigned=document.createElement('input');assigned.placeholder='Assigned to';assigned.value=o.assigned_to||'';card.append(assigned);
  const report=document.createElement('textarea');report.placeholder='Delivery report';report.value=o.delivery_result||'';report.className='wide';card.append(report);
  const status=document.createElement('select');['pending_payment','paid','processing','completed','cancelled'].forEach(s=>{const op=document.createElement('option');op.value=s;op.textContent=s;status.append(op)});status.value=o.status;card.append(status);
  const save=document.createElement('button');save.textContent='Save Changes';save.onclick=async()=>{
   const u=await fetch('/admin/api/orders/'+o.id,{method:'PATCH',headers:{'Content-Type':'application/json','X-Admin-Key':key},body:JSON.stringify({status:status.value,assigned_to:assigned.value,delivery_result:report.value})});
   const d=await u.json();alert(u.ok?'Saved':(d.error||'Error'));if(u.ok)loadOrders()
  };card.append(save);box.append(card)
 });
 }catch(e){box.textContent=e.message}
}
</script></html>
"""


@app.get("/platform")
def platform_directory():
    try:
        with open(os.path.join(os.path.dirname(__file__), "sites_catalog.json"), encoding="utf-8") as catalog_file:
            sites = json.load(catalog_file).get("sites", [])
    except (OSError, ValueError):
        return jsonify(error="Site catalog is unavailable."), 503
    return render_template_string(PLATFORM_PAGE, sites=sites, total=len(sites))


@app.get("/sites/<slug>")
def platform_site(slug):
    try:
        with open(os.path.join(os.path.dirname(__file__), "sites_catalog.json"), encoding="utf-8") as catalog_file:
            sites = json.load(catalog_file).get("sites", [])
    except (OSError, ValueError):
        return jsonify(error="Site catalog is unavailable."), 503
    site = next((item for item in sites if item.get("slug") == slug), None)
    if not site:
        return jsonify(error="This site was not found in the catalog."), 404
    return render_template_string(SITE_PAGE, site=site)


PLATFORM_PAGE = r"""
<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payman | Multi-Site Platform</title>
<style>
body{font-family:Arial,Helvetica,sans-serif;background:#f3f5f8;color:#172033;margin:0;padding:22px}
main{max-width:1100px;margin:auto}header,.site{background:#fff;border:1px solid #e0e5ec;border-radius:12px;padding:18px}
header{margin-bottom:18px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
.site a{color:#1457a6;text-decoration:none;font-weight:bold}.meta{color:#657184;font-size:13px}
</style><main><header><h1>Payman</h1><h2>Central Platform for Online Businesses</h2>
<p>Directory of planned brands and services: {{total}} sites on one shared infrastructure.</p>
<p class="meta">Payments are enabled only for services that are ready to deliver under defined terms.</p></header>
<div class="grid">{% for site in sites %}<section class="site">
<div class="meta">#{{site.id}} · {{site.category}}</div><h3><a href="/sites/{{site.slug}}">{{site.name}}</a></h3>
<p>{{site.description}}</p><div class="meta">Stage: Planned</div>
</section>{% endfor %}</div></main></html>
"""


SITE_PAGE = r"""
<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{site.name}} | Payman</title>
<style>body{font-family:Arial,Helvetica,sans-serif;background:#f3f5f8;padding:24px;color:#172033}
main{max-width:650px;margin:8vh auto;background:white;padding:26px;border-radius:14px}
a{color:#1457a6}small{color:#657184}</style><main>
<p><a href="/platform">Back to Payman Directory</a></p><h1>{{site.name}}</h1>
<p>{{site.description}}</p><p>This brand is listed in the Payman launch directory.</p>
<p><strong>Status: Not yet available for sale or payment.</strong></p>
<small>Payments will not be accepted until the service, delivery team, and fulfillment terms are ready.</small>
</main></html>
"""

init_db()

if __name__ == "__main__":
    if not ADMIN_KEY:
        log.warning("ADMIN_KEY is not configured; admin API remains locked.")
    if not valid_address(RECEIVING_ADDRESS):
        log.warning("RECEIVING_ADDRESS is missing or invalid; order creation is disabled.")
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")), debug=False)
