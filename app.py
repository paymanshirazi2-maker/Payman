import hmac
import json
import logging
import os
import re
import secrets
import smtplib
import ssl
import sqlite3
from email.message import EmailMessage
import psycopg
from psycopg import connect as pg_connect
from psycopg.rows import dict_row
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from urllib.error import URLError
from urllib.request import Request, urlopen

from flask import Flask, jsonify, request, render_template_string

APP_NAME = "Payman"
DB_PATH = os.getenv("DATABASE_PATH", "payman.sqlite3")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
REQUIRE_PERSISTENT_DB = os.getenv("REQUIRE_PERSISTENT_DB", "false").lower() == "true"
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
EMAIL_TO = os.getenv("EMAIL_TO", "").strip()
EMAIL_FROM = os.getenv("EMAIL_FROM", "").strip() or SMTP_USER
RPC_URL = os.getenv("ETH_RPC_URL", "").strip()
RECEIVING_ADDRESS = os.getenv("RECEIVING_ADDRESS", "").strip()
ADMIN_KEY = os.getenv("ADMIN_KEY", "")
CHAIN_ID = int(os.getenv("CHAIN_ID", "1"))
MIN_CONFIRMATIONS = max(1, int(os.getenv("MIN_CONFIRMATIONS", "12")))
RPC_TIMEOUT = max(3, int(os.getenv("RPC_TIMEOUT", "15")))
MAX_CONTENT_LENGTH = 16 * 1024

PRODUCTS = {
    "robot_delivery": {"name": "تحویل ربات", "eth": "10"},
    "hardware_delivery": {"name": "تحویل سخت‌افزار", "eth": "5"},
    "chip_integration": {"name": "ادغام تراشه با ربات یا جسم فیزیکی", "eth": "20"},
    "not_a_robot": {"name": "خدمات «من ربات نیستم»", "eth": "1"},
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger(APP_NAME)

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class PostgresCompat:
    def __init__(self, connection):
        self.connection = connection
    def __enter__(self):
        self.connection.__enter__()
        return self
    def __exit__(self, exc_type, exc, tb):
        return self.connection.__exit__(exc_type, exc, tb)
    def execute(self, sql, params=()):
        return self.connection.execute(sql.replace("?", "%s"), params)

def db():
    if DATABASE_URL:
        url = DATABASE_URL
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        return PostgresCompat(pg_connect(url, row_factory=dict_row, connect_timeout=10))
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=20000")
    return conn

def init_db():
    with db() as conn:
        if not DATABASE_URL:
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
        raise RuntimeError("ETH_RPC_URL تنظیم نشده است.")
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = Request(RPC_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=RPC_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, ValueError) as exc:
        log.warning("Ethereum RPC request failed: %s", type(exc).__name__)
        raise RuntimeError("ارتباط با شبکه اتریوم برقرار نشد؛ بعداً دوباره تلاش کنید.") from exc
    if data.get("error"):
        raise RuntimeError("پاسخ شبکه اتریوم نامعتبر بود.")
    return data.get("result")

def verify_payment(tx_hash, expected_wei, expected_to):
    network_id = rpc("eth_chainId", [])
    if not network_id or int(network_id, 16) != CHAIN_ID:
        raise RuntimeError("شبکه RPC با شبکه تنظیم‌شده مطابقت ندارد.")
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

def send_admin_email(subject, body):
    if not (SMTP_USER and SMTP_PASSWORD and EMAIL_TO):
        log.warning("Order email notification skipped: SMTP settings are incomplete.")
        return "not_configured"
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = EMAIL_FROM
    message["To"] = EMAIL_TO
    message.set_content(body)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(message)
        return "sent"
    except Exception as exc:
        log.warning("Order email notification failed: %s", type(exc).__name__)
        return "failed"


def admin_required():
    supplied = request.headers.get("X-Admin-Key", "")
    return bool(ADMIN_KEY) and hmac.compare_digest(supplied, ADMIN_KEY)

def order_dict(row):
    item = dict(row)
    item.pop("customer_token", None)
    return item

@app.errorhandler(413)
def too_large(_):
    return jsonify(error="درخواست بیش از حد بزرگ است."), 413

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
        "email_notifications_configured": bool(SMTP_USER and SMTP_PASSWORD and EMAIL_TO),
        "persistent_storage_configured": bool(DATABASE_URL),
    })

@app.get("/api/catalog")
def catalog():
    return jsonify([
        {"code": code, "name": item["name"], "price_eth": item["eth"]}
        for code, item in PRODUCTS.items()
    ])

@app.post("/api/orders")
def create_order():
    if REQUIRE_PERSISTENT_DB and not DATABASE_URL:
        return jsonify(error="ثبت سفارش تا زمان فعال‌سازی پایگاه داده دائمی موقتاً غیرفعال است."), 503
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="بدنه درخواست معتبر نیست."), 400
    code = data.get("product_code")
    if not isinstance(code, str) or code not in PRODUCTS:
        return jsonify(error="خدمت انتخاب‌شده معتبر نیست."), 400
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
    email_status = send_admin_email(
        f"سفارش جدید Payman: {order_id}",
        f"سفارش جدید ثبت شد.\nشناسه: {order_id}\nخدمت: {product['name']}\nمبلغ: {product['eth']} ETH\nآدرس دریافت: {RECEIVING_ADDRESS}\nوضعیت: pending_payment"
    )
    return jsonify({
        "order_id": order_id,
        "customer_token": customer_token,
        "product": product["name"],
        "amount_eth": product["eth"],
        "receiving_address": RECEIVING_ADDRESS,
        "status": "pending_payment",
        "email_notification": email_status,
        "message": "مبلغ دقیق را به آدرس نمایش‌داده‌شده ارسال کنید؛ سپس هش تراکنش را ثبت کنید."
    }), 201

@app.post("/api/orders/<order_id>/payment")
def submit_payment(order_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="بدنه درخواست معتبر نیست."), 400
    token = request.headers.get("X-Order-Token", "")
    tx_hash = data.get("tx_hash", "")
    if not valid_tx_hash(tx_hash):
        return jsonify(error="هش تراکنش معتبر نیست."), 400
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row or not hmac.compare_digest(row["customer_token"], token):
            return jsonify(error="سفارش پیدا نشد یا دسترسی معتبر نیست."), 404
        if row["status"] in ("paid", "processing", "completed"):
            return jsonify(error="پرداخت این سفارش قبلاً تأیید شده است.", status=row["status"]), 409
        existing = conn.execute("SELECT id FROM orders WHERE tx_hash=?", (tx_hash.lower(),)).fetchone()
        if existing and existing["id"] != order_id:
            return jsonify(error="این تراکنش قبلاً برای سفارش دیگری ثبت شده است."), 409
    try:
        result = verify_payment(tx_hash, row["amount_wei"], row["receiving_address"])
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 503
    state = result["state"]
    messages = {
        "not_found": "تراکنش در شبکه پیدا نشد.",
        "wrong_recipient": "آدرس مقصد تراکنش با آدرس دریافت وجه مطابقت ندارد.",
        "wrong_amount": "مبلغ تراکنش دقیقاً با مبلغ سفارش برابر نیست.",
        "wrong_network": "تراکنش روی شبکه صحیح انجام نشده است.",
        "failed": "تراکنش در شبکه ناموفق شده است.",
    }
    if state != "confirmed":
        status = 202 if state == "confirming" else 400
        return jsonify(error=messages.get(state, "تراکنش هنوز تأیید نهایی نشده است."),
                       state=state, confirmations=result.get("confirmations", 0)), status
    stamp = now()
    with db() as conn:
        try:
            conn.execute("""
            UPDATE orders SET status='paid', tx_hash=?, sender=?, updated_at=?
            WHERE id=? AND status='pending_payment'
            """, (tx_hash.lower(), result["sender"], stamp, order_id))
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            return jsonify(error="این تراکنش قبلاً ثبت شده است."), 409
        updated = conn.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
    if not updated or updated["status"] != "paid":
        return jsonify(error="وضعیت سفارش تغییر کرده است؛ صفحه را تازه‌سازی کنید."), 409
    send_admin_email(
        f"پرداخت تأیید شد: {order_id}",
        f"پرداخت سفارش با موفقیت در شبکه اتریوم تأیید شد.\nشناسه سفارش: {order_id}\nهش تراکنش: {tx_hash}\nوضعیت: paid"
    )
    return jsonify(message="پرداخت با موفقیت روی شبکه تأیید شد.", status="paid"), 200

@app.get("/admin")
def admin_page():
    return render_template_string(ADMIN_PAGE)

@app.get("/admin/api/orders")
def admin_orders():
    if not admin_required():
        return jsonify(error="دسترسی غیرمجاز است."), 401
    with db() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 500").fetchall()
    return jsonify([order_dict(row) for row in rows])

@app.patch("/admin/api/orders/<order_id>")
def admin_update_order(order_id):
    if not admin_required():
        return jsonify(error="دسترسی غیرمجاز است."), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="بدنه درخواست معتبر نیست."), 400
    allowed_status = {"pending_payment", "paid", "processing", "completed", "cancelled"}
    status = data.get("status")
    assigned = data.get("assigned_to", "")
    result = data.get("delivery_result", "")
    if status not in allowed_status:
        return jsonify(error="وضعیت درخواستی معتبر نیست."), 400
    if not isinstance(assigned, str) or len(assigned) > 200:
        return jsonify(error="نام مسئول بیش از حد طولانی است."), 400
    if not isinstance(result, str) or len(result) > 5000:
        return jsonify(error="گزارش تحویل بیش از حد طولانی است."), 400
    with db() as conn:
        row = conn.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            return jsonify(error="سفارش پیدا نشد."), 404
        current = row["status"]
        transitions = {
            "pending_payment": {"cancelled"},
            "paid": {"processing", "cancelled"},
            "processing": {"completed", "cancelled"},
            "completed": set(),
            "cancelled": set(),
        }
        if status != current and status not in transitions.get(current, set()):
            return jsonify(error="تغییر وضعیت درخواستی مجاز نیست."), 409
        conn.execute("""
        UPDATE orders SET status=?, assigned_to=?, delivery_result=?, updated_at=? WHERE id=?
        """, (status, assigned.strip(), result.strip(), now(), order_id))
    return jsonify(status=status)

PUBLIC_PAGE = r"""
<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payman | سفارش خدمات</title>
<style>
body{font-family:Tahoma,Arial;background:#f4f6f8;color:#18202a;margin:0;padding:24px}
main{max-width:680px;margin:auto;background:white;padding:24px;border-radius:14px}
h1{margin-top:0} .service{display:block;border:1px solid #d8dee6;padding:14px;margin:10px 0;border-radius:9px}
button,input{font:inherit;padding:12px;border-radius:8px;border:1px solid #ccd3dc}
button{background:#172b4d;color:white;cursor:pointer;width:100%;margin-top:12px}
input{width:calc(100% - 26px);direction:ltr}
#result{margin-top:18px;overflow-wrap:anywhere;line-height:2}
small{color:#5d6875}
</style><main><h1>Payman</h1><p>ثبت سفارش خدمات</p>
<form id="orderForm">
{% for code,p in products.items() %}
<label class="service"><input style="width:auto" type="radio" name="product_code" value="{{code}}" required>
<strong>{{p.name}}</strong> — {{p.eth}} ETH</label>
{% endfor %}
<button type="submit">ایجاد سفارش</button></form>
<section id="result" hidden></section>
<script>
const form=document.getElementById('orderForm'),out=document.getElementById('result');
form.addEventListener('submit',async e=>{
 e.preventDefault();const code=new FormData(form).get('product_code');
 const b=form.querySelector('button');b.disabled=true;b.textContent='در حال ثبت سفارش...';
 try{
  const r=await fetch('/api/orders',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({product_code:code})});
  const d=await r.json();if(!r.ok)throw Error(d.error||'خطا در ثبت سفارش');
  out.hidden=false;out.innerHTML='';
  const p=document.createElement('p');p.textContent='سفارش: '+d.order_id;out.append(p);
  const a=document.createElement('p');a.textContent='مبلغ دقیق: '+d.amount_eth+' ETH';out.append(a);
  const addr=document.createElement('p');addr.textContent='آدرس دریافت: '+d.receiving_address;out.append(addr);
  const copy=document.createElement('button');copy.type='button';copy.textContent='کپی آدرس';copy.onclick=()=>navigator.clipboard.writeText(d.receiving_address);out.append(copy);
  const note=document.createElement('p');note.textContent='پس از ارسال مبلغ دقیق، هش تراکنش را وارد کنید. تأیید فقط پس از بررسی خودکار شبکه و تعداد تأییدهای لازم انجام می‌شود.';out.append(note);
  const input=document.createElement('input');input.placeholder='هش تراکنش 0x...';input.id='txHash';out.append(input);
  const send=document.createElement('button');send.type='button';send.textContent='بررسی و ثبت پرداخت';out.append(send);
  const msg=document.createElement('p');out.append(msg);
  send.onclick=async()=>{send.disabled=true;msg.textContent='در حال بررسی شبکه...';
   try{const pr=await fetch('/api/orders/'+d.order_id+'/payment',{method:'POST',headers:{'Content-Type':'application/json','X-Order-Token':d.customer_token},body:JSON.stringify({tx_hash:input.value.trim()})});
    const pd=await pr.json();msg.textContent=pd.message||pd.error||'نتیجه نامشخص';
   }catch(err){msg.textContent=err.message}finally{send.disabled=false}
  };
 }catch(err){out.hidden=false;out.textContent=err.message}
 finally{b.disabled=false;b.textContent='ایجاد سفارش'}
});
</script></main></html>
"""

ADMIN_PAGE = r"""
<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>مدیریت Payman</title><style>
body{font-family:Tahoma,Arial;background:#f4f6f8;padding:20px;color:#18202a}
main{max-width:1000px;margin:auto}input,textarea,select,button{font:inherit;padding:9px;margin:5px;border:1px solid #ccd3dc;border-radius:6px}
.card{background:white;padding:15px;margin:12px 0;border-radius:10px;overflow-wrap:anywhere}
button{cursor:pointer} .wide{width:95%}
</style><main><h2>مدیریت سفارش‌های Payman</h2>
<p>کلید مدیریت را وارد کنید. کلید فقط در حافظه همین صفحه نگهداری می‌شود.</p>
<input id="key" type="password" placeholder="کلید مدیریت" class="wide">
<button onclick="loadOrders()">ورود و بارگذاری سفارش‌ها</button><div id="orders"></div></main>
<script>
async function loadOrders(){
 const key=document.getElementById('key').value,box=document.getElementById('orders');box.textContent='در حال بارگذاری...';
 try{const r=await fetch('/admin/api/orders',{headers:{'X-Admin-Key':key}});const data=await r.json();if(!r.ok)throw Error(data.error||'خطا');
 box.innerHTML='';data.forEach(o=>{
  const card=document.createElement('section');card.className='card';
  const title=document.createElement('h3');title.textContent=o.product_name+' | '+o.amount_wei+' wei';card.append(title);
  const info=document.createElement('p');info.textContent='شناسه: '+o.id+' | وضعیت: '+o.status+' | زمان: '+o.created_at;card.append(info);
  const tx=document.createElement('p');tx.textContent='تراکنش: '+(o.tx_hash||'ثبت نشده');card.append(tx);
  const assigned=document.createElement('input');assigned.placeholder='مسئول اجرا';assigned.value=o.assigned_to||'';card.append(assigned);
  const report=document.createElement('textarea');report.placeholder='گزارش تحویل';report.value=o.delivery_result||'';report.className='wide';card.append(report);
  const status=document.createElement('select');['pending_payment','paid','processing','completed','cancelled'].forEach(s=>{const op=document.createElement('option');op.value=s;op.textContent=s;status.append(op)});status.value=o.status;card.append(status);
  const save=document.createElement('button');save.textContent='ذخیره تغییرات';save.onclick=async()=>{
   const u=await fetch('/admin/api/orders/'+o.id,{method:'PATCH',headers:{'Content-Type':'application/json','X-Admin-Key':key},body:JSON.stringify({status:status.value,assigned_to:assigned.value,delivery_result:report.value})});
   const d=await u.json();alert(u.ok?'ذخیره شد':(d.error||'خطا'));if(u.ok)loadOrders()
  };card.append(save);box.append(card)
 });
 }catch(e){box.textContent=e.message}
}
</script></html>
"""

init_db()

if __name__ == "__main__":
    if not ADMIN_KEY:
        log.warning("ADMIN_KEY is not configured; admin API remains locked.")
    if not valid_address(RECEIVING_ADDRESS):
        log.warning("RECEIVING_ADDRESS is missing or invalid; order creation is disabled.")
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")), debug=False)
