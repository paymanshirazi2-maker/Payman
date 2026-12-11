from flask import Blueprint, render_template_string

admin_panel_bp = Blueprint("admin_panel", __name__)

PAGE = r"""
<!doctype html><html lang="en" dir="ltr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payman Admin Dashboard</title>
<style>
*{box-sizing:border-box}body{font-family:Arial,Helvetica,sans-serif;background:#f3f5f8;color:#182230;margin:0;padding:20px}
main{max-width:1100px;margin:auto}section{background:white;border:1px solid #dfe5ec;border-radius:12px;padding:16px;margin:12px 0}
input,button{font:inherit;padding:11px;border:1px solid #cbd4df;border-radius:8px}input{width:min(100%,520px)}button{cursor:pointer;background:#17345c;color:white}
nav{display:flex;gap:8px;flex-wrap:wrap;margin:15px 0}.item{border-top:1px solid #e5e9ef;padding:12px 0;overflow-wrap:anywhere}
small{color:#687588}.muted{color:#687588}
</style><main><h1>Payman Admin Dashboard</h1>
<section><p>Enter your admin key. It is not stored by this page.</p>
<input id="secret" type="password" autocomplete="off" placeholder="Admin key">
<button id="connect">Connect securely</button><p id="status" class="muted" role="status" aria-live="polite">آماده اتصال</p></section>
<nav><button data-tab="orders">Orders</button><button data-tab="leads">AI Agent Requests</button></nav>
<section><h2 id="heading">Orders</h2><div id="list"></div></section>
<script>
let adminKey="",active="orders";
const statusEl=document.getElementById("status"),list=document.getElementById("list");
function el(tag,txt,cls){const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n}
async function load(tab=active){
 active=tab;
 document.getElementById("heading").textContent=tab==="orders"?"Orders":"AI Agent Requests";
 list.replaceChildren(el("p","در حال دریافت اطلاعات...","muted"));
 statusEl.textContent="در حال بررسی اتصال...";
 try{
  const path=tab==="orders"?"/admin/api/orders":"/admin/api/agent-requests";
  const r=await fetch(path,{headers:{"X-Admin-Key":adminKey},cache:"no-store"});
  const raw=await r.text();
  let data;
  try{data=JSON.parse(raw)}catch(_){throw Error("پاسخ سرور قابل‌خواندن نیست (HTTP "+r.status+").")}
  if(!r.ok)throw Error((data.error||"خطای سرور")+" (HTTP "+r.status+").");
  if(!Array.isArray(data))throw Error("ساختار پاسخ سرور نامعتبر است.");
  list.replaceChildren();
  if(!data.length){
   list.append(el("p","No records found."));
   statusEl.textContent="با موفقیت متصل شد؛ هنوز رکوردی ثبت نشده است.";
   return;
  }
  data.forEach(x=>{
   const card=el("article",undefined,"item");
   if(tab==="orders"){
    card.append(el("strong",x.product_name+" | "+x.status));
    card.append(el("p","ID: "+x.id));
    card.append(el("p","Amount: "+x.amount_wei+" wei"));
    card.append(el("p","Transaction hash: "+(x.tx_hash||"Not provided")));
    card.append(el("p","Assigned to: "+(x.assigned_to||"Unassigned")));
    card.append(el("p","Delivery report: "+(x.delivery_result||"None")));
   }else{
    card.append(el("strong",x.agent_id+" | "+x.status));
    card.append(el("p","Name: "+x.name+" | Email: "+x.email));
    card.append(el("p","Tracking ID: "+x.id));
    card.append(el("p","Request details: "+x.brief));
   }
   card.append(el("small","Created: "+x.created_at));list.append(card);
  });
  statusEl.textContent="با موفقیت انجام شد؛ "+data.length+" رکورد دریافت شد.";
 }catch(e){
  list.replaceChildren(el("p",e.message));
  statusEl.textContent="با شکست مواجه شد: "+e.message;
 }
}
document.getElementById("connect").onclick=async()=>{
 adminKey=document.getElementById("secret").value.trim();
 if(!adminKey){statusEl.textContent="ابتدا کلید مدیریت را وارد کنید.";return}
 await load("orders");
};
document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=()=>{if(adminKey)load(b.dataset.tab)});
</script></main></html>
"""

@admin_panel_bp.get("/admin/dashboard")
def admin_dashboard():
    return render_template_string(PAGE)
