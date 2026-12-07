from flask import Flask, abort, render_template_string, request, Response
from itertools import product
from xml.sax.saxutils import escape
import re

app = Flask(__name__)

WALLET = "0x2cfa7d8b09b311fa0a9fa9911c15f7773fc75b87"
EMAIL = "paymanshirazi@gmail.com"

SECTORS = {
"technology": ("Technology", "software products, SaaS tools and technology services", "technology buyers compare features, trust, product fit and clear use cases"),
"ecommerce": ("E-commerce", "online stores and direct-to-consumer products", "shoppers need clear product value, credibility and a simple route to purchase"),
"fashion": ("Fashion", "clothing, accessories and independent fashion labels", "style-led campaigns work best when the audience and product category are clearly defined"),
"beauty": ("Beauty", "skincare, cosmetics and personal-care brands", "buyers look for product details, credible claims and clear audience relevance"),
"fitness": ("Fitness", "gyms, trainers, fitness apps and sports products", "campaign briefs should define the audience, location and desired action"),
"education": ("Education", "courses, training providers and learning platforms", "prospective learners need transparent course details, outcomes and eligibility"),
"travel": ("Travel", "travel services, accommodation and destination experiences", "travel campaigns should specify origin markets, destination and booking window"),
"hospitality": ("Hospitality", "hotels, restaurants and hospitality groups", "locality, seasonality and booking intent shape a useful campaign brief"),
"real-estate": ("Real Estate", "property agencies, developers and property services", "campaigns should identify the property type, location and qualified enquiry goal"),
"automotive": ("Automotive", "vehicle dealers, parts suppliers and mobility services", "audience, vehicle segment and service area should be explicit"),
"finance": ("Finance", "financial technology and business finance services", "financial promotions require careful compliance review and accurate claims"),
"insurance": ("Insurance", "insurance brokers and insurance technology providers", "campaign scope must respect local advertising and financial-promotion rules"),
"healthcare": ("Healthcare", "clinics, health services and healthcare technology", "health-related claims and targeting require additional compliance review"),
"wellness": ("Wellness", "wellness services and non-medical wellbeing products", "campaign messaging should remain factual and avoid unsupported health claims"),
"food": ("Food and Beverage", "food brands, specialty products and beverage businesses", "product category, distribution area and buyer type help define the right brief"),
"beverages": ("Beverages", "non-alcoholic beverage brands and distributors", "campaigns should clarify product category, geography and retail or consumer audience"),
"home": ("Home and Living", "homeware, furniture and interior products", "visual presentation, price range and customer segment are key campaign inputs"),
"interiors": ("Interior Design", "interior studios, decorators and design products", "campaign briefs should identify project type, location and ideal client"),
"construction": ("Construction", "construction firms, contractors and building suppliers", "business campaigns should specify project type, service region and buyer role"),
"architecture": ("Architecture", "architecture studios and built-environment services", "the portfolio, project category and client geography should guide campaign planning"),
"manufacturing": ("Manufacturing", "manufacturers, industrial suppliers and factories", "B2B campaigns need precise sectors, procurement roles and service territories"),
"industrial": ("Industrial Services", "industrial maintenance, engineering and technical suppliers", "a useful brief names the industry, equipment category and decision-maker"),
"logistics": ("Logistics", "freight, delivery and supply-chain providers", "campaigns should define route coverage, shipment type and business customer profile"),
"automotive-parts": ("Auto Parts", "vehicle parts, accessories and aftermarket suppliers", "vehicle compatibility, geography and buyer type should be clear"),
"software": ("Software", "business software, applications and digital tools", "campaigns should state the use case, target role and supported markets"),
"cybersecurity": ("Cybersecurity", "security software and cyber-risk services", "messaging should be precise, evidence-based and reviewed for compliance"),
"telecom": ("Telecommunications", "connectivity, telecom and communications services", "target market, coverage and customer type are central to the campaign brief"),
"gaming": ("Gaming", "video games, gaming accessories and gaming services", "campaigns should identify platform, player segment and age-appropriate targeting"),
"entertainment": ("Entertainment", "events, entertainment brands and creative projects", "campaign details should include audience, territory and event or release dates"),
"music": ("Music", "artists, labels, music services and releases", "promotion plans should identify the release, target listeners and authorized assets"),
"publishing": ("Publishing", "publishers, authors and digital publications", "campaigns should define the title, readership and distribution markets"),
"media": ("Media", "publishers, content platforms and media businesses", "the audience profile, content category and commercial objective should be stated"),
"events": ("Events", "conferences, exhibitions and live events", "date, venue, audience and registration goal are essential campaign details"),
"nonprofit": ("Nonprofits", "charities and mission-led organizations", "fundraising and cause-related messages must be transparent and substantiated"),
"recruitment": ("Recruitment", "recruiters, staffing firms and employers", "campaigns should identify role categories, locations and applicant requirements"),
"professional-services": ("Professional Services", "consultancies, agencies and specialist firms", "B2B campaigns should name the service, target company and decision-maker"),
"legal-services": ("Legal Services", "law firms and legal technology providers", "legal advertising is subject to local professional and jurisdictional rules"),
"accounting": ("Accounting", "accountants, tax services and finance consultancies", "campaigns should specify business size, jurisdiction and service type"),
"agriculture": ("Agriculture", "agricultural suppliers, equipment and farm services", "audience and geography should reflect the relevant crop, livestock or equipment market"),
"pets": ("Pet Products", "pet-care brands, accessories and animal services", "campaigns should identify animal category, product and customer segment"),
"jewelry": ("Jewelry", "jewelry brands, designers and retailers", "product category, price range and buyer profile help shape the campaign"),
"luxury": ("Luxury Goods", "premium products and luxury services", "brand positioning, market and customer profile should be agreed in advance"),
"environment": ("Sustainability", "environmental products and sustainability services", "environmental claims should be specific, measurable and supportable"),
"energy": ("Energy", "energy services, efficiency products and clean-energy providers", "campaigns should specify the technology, region and eligible customer type"),
"telehealth": ("Digital Health", "digital health platforms and non-emergency health technology", "health-related marketing needs careful claims, privacy and regulatory review"),
"hr": ("Human Resources", "HR software, employee services and workplace providers", "target roles, company size and region are useful campaign filters"),
"office": ("Office Products", "office equipment, supplies and workplace technology", "campaign briefs should define the buyer, business size and product category"),
"security": ("Security Services", "commercial security products and services", "campaigns should describe the service area, customer type and lawful use case"),
"design": ("Design", "design studios, creative services and design products", "portfolio type, client segment and project scope should guide the campaign"),
"photography": ("Photography", "photographers, studios and imaging products", "campaigns should identify the genre, service area and intended client"),
"consulting": ("Consulting", "business consultants and specialist advisory firms", "a clear brief names the business challenge, company profile and target decision-maker"),
}

GOALS = {
"brand-awareness": ("brand awareness", "introduce the brand and explain its offer to a relevant audience"),
"product-launch": ("product launch", "present a new product, its intended customer and launch timing"),
"lead-generation": ("lead generation", "invite qualified prospects to request details or a consultation"),
"website-traffic": ("website traffic", "encourage relevant visitors to explore a specific landing page"),
"event-promotion": ("event promotion", "share event details and invite the right audience to register"),
"app-downloads": ("app discovery", "explain the app's purpose, supported devices and intended users"),
"b2b-partnerships": ("B2B partnerships", "reach potential business partners with a clear collaboration proposal"),
"sales-campaign": ("sales campaign", "present a specific offer with clear terms, availability and dates"),
"seasonal-campaign": ("seasonal promotion", "align a timely offer with the relevant season and target market"),
"market-entry": ("market entry", "introduce the business to a new country or customer segment"),
"local-promotion": ("local promotion", "reach customers in a defined service area or city"),
"international-reach": ("international outreach", "evaluate suitable international audiences and eligible countries"),
"customer-acquisition": ("customer acquisition", "explain the value proposition and next step for prospective customers"),
"newsletter-growth": ("newsletter growth", "invite interested readers to subscribe with a clear privacy notice"),
"content-promotion": ("content promotion", "direct relevant readers to an article, guide, video or resource"),
"recruitment": ("recruitment campaign", "present a role, location and transparent application requirements"),
"store-visits": ("store visits", "promote a physical location and clarify its service area"),
"service-inquiries": ("service inquiries", "help potential customers understand the service and request a quote"),
"affiliate-partners": ("affiliate partnerships", "invite suitable publishers or partners to discuss referral terms"),
"reputation": ("brand credibility", "communicate verified credentials, customer information and brand story"),
}

def slugify(s):
    return re.sub(r"[^a-z0-9-]", "", s.lower())

PAGES = []
for (sector_slug, sector), (goal_slug, goal) in product(SECTORS.items(), GOALS.items()):
    title, description, context = sector
    goal_name, goal_text = goal
    slug = f"{sector_slug}-{goal_slug}"
    PAGES.append({
        "slug": slug, "sector": title, "description": description,
        "context": context, "goal": goal_name, "goal_text": goal_text
    })
PAGE_MAP = {p["slug"]: p for p in PAGES}

BASE = """
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }}</title><meta name="description" content="{{ description }}">
<meta name="robots" content="index,follow"><link rel="canonical" href="{{ canonical }}">
<style>
:root{color-scheme:dark;--bg:#0b1020;--panel:#17223a;--line:#30415f;--txt:#f5f7ff;--muted:#b3bfd4;--accent:#becaff;--gold:#e8c77c}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 75% -10%,#293967 0,transparent 42%),var(--bg);color:var(--txt);font:16px/1.7 Arial,sans-serif}
.wrap{width:min(980px,calc(100% - 36px));margin:auto}.nav{padding:22px 0;border-bottom:1px solid #ffffff20;display:flex;justify-content:space-between}.brand{font-weight:900;letter-spacing:.14em}.nav a{color:var(--muted);text-decoration:none}
.hero{padding:72px 0 42px;max-width:780px}.eyebrow{color:var(--gold);font-size:12px;letter-spacing:.15em;text-transform:uppercase;font-weight:700}
h1{font-size:clamp(36px,6vw,64px);line-height:1.08;letter-spacing:-.035em;margin:16px 0}.lead{font-size:19px;color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin:26px 0}.card{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:22px}.card h2,.card h3{margin-top:0}.card p{color:var(--muted);margin-bottom:0}
.btn{display:inline-block;background:var(--accent);color:#11182b;padding:13px 20px;border-radius:10px;text-decoration:none;font-weight:800;margin:8px 8px 8px 0}
.section{padding:26px 0 52px}.section h2{font-size:30px}.muted{color:var(--muted)}.wallet{font:14px/1.6 monospace;direction:ltr;overflow-wrap:anywhere;background:#0b1325;border:1px solid var(--line);padding:13px;border-radius:10px}
.notice{border-left:3px solid var(--gold);background:#292416;color:#f2dfad;padding:13px 16px;border-radius:8px}
input,textarea{width:100%;padding:12px;border:1px solid var(--line);border-radius:9px;background:#0c1426;color:white;margin:6px 0 12px;font:inherit}
footer{border-top:1px solid #ffffff20;padding:26px 0 40px;color:var(--muted);font-size:13px}
@media(max-width:650px){.grid{grid-template-columns:1fr}.hero{padding-top:48px}}
</style></head><body><header class="wrap nav"><div class="brand">PAYMAN</div><a href="/">All campaign categories</a></header>
<main class="wrap">{{ body|safe }}</main><footer><div class="wrap">Payman · International advertising inquiries · Iran excluded</div></footer></body></html>
"""

@app.get("/")
def home():
    links = "".join(f'<a href="/advertising/{p["slug"]}">{escape(p["sector"])} — {escape(p["goal"].title())}</a>' for p in PAGES)
    body = f"""
    <section class="hero"><div class="eyebrow">Payman · International advertising</div>
    <h1>Plan an advertising campaign for your business.</h1>
    <p class="lead">Choose a campaign category to send Payman a brief. We review the target market, objective, timing and deliverables before confirming availability and price.</p>
    <p><b>Minimum campaign budget: 50 USDT</b></p>
    <div class="notice">Coverage excludes Iran. No audience size, placement or result is guaranteed unless it is expressly confirmed in a written campaign agreement.</div></section>
    <section class="section"><h2>Explore campaign pages</h2><p class="muted">A directory of 1,000 campaign-specific pages across 50 business sectors and 20 campaign objectives.</p>
    <div class="grid">{links}</div></section>
    <section class="section"><h2>How ordering works</h2><div class="grid">
    <article class="card"><h3>1. Send a brief</h3><p>Tell us your company, website, target country, campaign objective and preferred dates.</p></article>
    <article class="card"><h3>2. Approve a quote</h3><p>Payman confirms whether the request can be delivered and sends the scope, terms and price in writing.</p></article>
    <article class="card"><h3>3. Pay and start</h3><p>After written approval, pay at least 50 USDT on BNB Smart Chain (BEP20) and send the transaction hash.</p></article>
    <article class="card"><h3>4. Delivery and report</h3><p>Delivery details and any reporting are defined in the approved campaign agreement.</p></article></div></section>
    <section class="section"><h2>Payment details</h2><p>USDT · BNB Smart Chain (BEP20) · Minimum 50 USDT</p><div class="wallet">{WALLET}</div><p class="notice">Do not transfer funds until you have received and accepted a written campaign quote. Verify the network and address before sending. Transfers to the wrong network or address may be unrecoverable.</p></section>
    <section class="section"><h2>Contact</h2><p>Business inquiries: <a href="mailto:{EMAIL}">{EMAIL}</a></p></section>"""
    return render_template_string(BASE, title="Payman | International Advertising Campaigns", description="Explore 1,000 campaign-specific pages for international advertising inquiries.", canonical=request.url, body=body)

@app.get("/advertising/<slug>")
def campaign(slug):
    p = PAGE_MAP.get(slug)
    if not p: abort(404)
    title = f'{p["goal"].title()} for {p["sector"]} | Payman'
    desc = f'Plan {p["goal"]} for {p["description"]}. Send Payman an international advertising brief. Minimum campaign budget 50 USDT.'
    subject = f"Payman campaign inquiry: {p['sector']} - {p['goal']}"
    mailbody = f"Company:\nWebsite:\nTarget country:\nCampaign objective: {p['goal']}\nSector: {p['sector']}\nTimeline:\nBudget:\n"
    body = f"""
    <section class="hero"><div class="eyebrow">International campaign inquiry · {escape(p["sector"])}</div>
    <h1>{escape(p["goal"].title())} for {escape(p["sector"])}</h1>
    <p class="lead">Discuss a campaign designed for {escape(p["description"])}. This page focuses on {escape(p["goal"])} and helps define a useful brief before any commitment.</p>
    <a class="btn" href="mailto:{EMAIL}?subject={__import__('urllib.parse').parse.quote(subject)}&body={__import__('urllib.parse').parse.quote(mailbody)}">Request a campaign quote</a>
    </section>
    <section class="grid">
    <article class="card"><h2>Campaign objective</h2><p>Use this campaign to {escape(p["goal_text"])}. The final objective, audience and call to action are agreed in the written brief.</p></article>
    <article class="card"><h2>Sector context</h2><p>For {escape(p["description"])}, {escape(p["context"])}. Share your product, market and customer profile so feasibility can be assessed.</p></article>
    <article class="card"><h2>What to include</h2><p>Company name, official website, target country, intended audience, campaign dates, creative assets and the action you want customers to take.</p></article>
    <article class="card"><h2>Transparent delivery</h2><p>Channels, placements, schedule, reporting and deliverables are confirmed in writing before payment. Availability is not assumed.</p></article></section>
    <section class="section"><h2>Minimum campaign budget</h2><h2 style="color:#e8c77c">50 USDT</h2>
    <p class="muted">Payment is due only after Payman confirms the scope and you accept the written quote.</p>
    <p>Network: <b>BNB Smart Chain (BEP20)</b></p><div class="wallet">{WALLET}</div>
    <div class="notice">Verify that your wallet is sending USDT on BEP20. Do not send funds before receiving written confirmation of campaign availability, deliverables and total price.</div>
    <p>To request a quote, email <a href="mailto:{EMAIL}?subject={__import__('urllib.parse').parse.quote(subject)}">{EMAIL}</a>.</p>
    <a class="btn" href="mailto:{EMAIL}?subject={__import__('urllib.parse').parse.quote(subject)}&body={__import__('urllib.parse').parse.quote(mailbody)}">Order this campaign</a>
    </section>
    """
    return render_template_string(BASE, title=title, description=desc, canonical=request.url, body=body)

@app.get("/sitemap.xml")
def sitemap():
    host = request.url_root.rstrip("/")
    urls = [f"<url><loc>{escape(host)}/</loc></url>"]
    urls.extend(f"<url><loc>{escape(host)}/advertising/{p['slug']}</loc></url>" for p in PAGES)
    xml = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(urls) + "</urlset>"
    return Response(xml, mimetype="application/xml")

@app.get("/robots.txt")
def robots():
    host = request.url_root.rstrip("/")
    return Response(f"User-agent: *\nAllow: /\nSitemap: {host}/sitemap.xml\n", mimetype="text/plain")

@app.get("/health")
def health():
    return {"ok": True, "campaign_pages": len(PAGES)}

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
