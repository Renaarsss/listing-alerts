import json, os, re, time, random, hashlib
from urllib.parse import urlparse, parse_qsl, urljoin
import requests
from bs4 import BeautifulSoup

TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ["TG_CHAT_ID"]
FB_STATE = os.environ.get("FB_STATE", "").strip()
SEEN_FILE = "seen.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

seen = json.load(open(SEEN_FILE)) if os.path.exists(SEEN_FILE) else {}
cfg = json.load(open("searches.json"))
sent = 0


def tg(text):
    """Send a Telegram message. Returns True if it was delivered."""
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            data={"chat_id": CHAT, "text": text},
            timeout=20,
        )
        if r.status_code != 200:
            print("Telegram error:", r.status_code, r.text[:200])
            return False
        return True
    except Exception as e:
        print("Telegram error:", e)
        return False


def warn(src, msg):
    """Warn on Telegram, at most once per 24h per source."""
    key = f"warn:{src}"
    if time.time() - seen.get(key, 0) > 86400:
        seen[key] = int(time.time())
        tg(f"Alert script problem ({src}): {msg}")


def first_number(text):
    t = str(text).replace("\u202f", " ").replace("\xa0", " ")
    m = re.search(r"\d[\d .,]*", t)
    if not m:
        return None
    s = m.group(0).strip().replace(" ", "")
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
        s = re.sub(r"[.,]", "", s)
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def process(src, s, items):
    """items: list of (id, title, price, link, text)"""
    global sent
    if not items:
        print(f"{src} / {s['name']}: no items found")
        return
    key = "seeded:" + hashlib.md5((src + s["url"]).encode()).hexdigest()[:10]
    first = key not in seen  # first time we see this search: just record, no alerts
    if first:
        seen[key] = int(time.time())
    now = int(time.time())
    for iid, title, price, link, text in items:
        k = f"{src}:{iid}"
        if k in seen:
            if now - seen[k] > 86400:  # still listed: refresh daily so it never expires
                seen[k] = now
            continue
        if first:
            seen[k] = now
            continue
        if s.get("max_price") and price is not None and price > s["max_price"]:
            seen[k] = now
            continue
        if s.get("min_price") and price is not None and price < s["min_price"]:
            seen[k] = now
            continue
        kws = s.get("must_contain")
        if kws and not any(w.lower() in (title + " " + text).lower() for w in kws):
            seen[k] = now
            continue
        if tg(f"[{src}] {s['name']}\n{title}\n{link}"):
            seen[k] = now  # only remembered once the alert was delivered
            sent += 1


def run_ss(s):
    r = requests.get(s["url"], headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    items = []
    for tr in soup.select('tr[id^="tr_"]'):
        iid = tr["id"][3:]
        if not iid.isdigit():
            continue
        a = tr.select_one("a.am") or tr.select_one("a[href*='/msg/']")
        if not a:
            continue
        tds = tr.find_all("td")
        price = first_number(tds[-1].get_text(" ", strip=True)) if tds else None
        price_txt = tds[-1].get_text(" ", strip=True) if tds else ""
        title = f"{a.get_text(' ', strip=True)} - {price_txt}".strip(" -")
        items.append((iid, title, price, urljoin(s["url"], a["href"]),
                      tr.get_text(" ", strip=True)))
    process("ss.com", s, items)


def run_vinted(s):
    u = urlparse(s["url"])
    base = f"{u.scheme}://{u.netloc}"
    params = [(k, v) for k, v in parse_qsl(u.query)
              if k not in ("time", "search_id", "page")]
    if not any(k == "order" for k, _ in params):
        params.append(("order", "newest_first"))
    params.append(("per_page", "40"))
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    sess.get(base + "/", timeout=30)  # picks up the session cookie
    r = sess.get(base + "/api/v2/catalog/items", params=params,
                 headers={"Accept": "application/json"}, timeout=30)
    r.raise_for_status()
    items = []
    for it in r.json().get("items", []):
        p = it.get("price")
        cur = it.get("currency", "")
        if isinstance(p, dict):
            cur = p.get("currency_code", cur)
            p = p.get("amount")
        price = first_number(p) if p is not None else None
        title = f"{it.get('title', '')} - {p} {cur}".strip()
        link = it.get("url") or f"{base}/items/{it['id']}"
        text = f"{it.get('title', '')} {it.get('brand_title', '')} {it.get('size_title', '')}"
        items.append((str(it["id"]), title, price, link, text))
    process("Vinted", s, items)


def run_facebook(searches):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=json.loads(FB_STATE), locale="en-US")
        page = ctx.new_page()
        for s in searches:
            try:
                page.goto(s["url"], wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(5000)
                if "login" in page.url or "checkpoint" in page.url:
                    warn("Facebook", "login expired - redo save_login.py and update FB_STATE")
                    break
                page.mouse.wheel(0, 2500)
                page.wait_for_timeout(2000)
                raw = page.eval_on_selector_all(
                    'a[href*="/marketplace/item/"]',
                    "els => els.map(e => ({href: e.href, text: e.innerText}))",
                )
                best = {}
                for it in raw:
                    m = re.search(r"/marketplace/item/(\d+)", it["href"])
                    if not m:
                        continue
                    if m.group(1) not in best or len(it["text"]) > len(best[m.group(1)]["text"]):
                        best[m.group(1)] = it
                items = []
                for iid, it in best.items():
                    lines = [l.strip() for l in it["text"].split("\n") if l.strip()]
                    if not lines:
                        continue  # image-only link, no info to show
                    title = " | ".join(lines[:3])
                    price = first_number(lines[0])
                    items.append((iid, title, price,
                                  f"https://www.facebook.com/marketplace/item/{iid}/",
                                  it["text"]))
                process("Facebook", s, items)
            except Exception as e:
                print("Facebook error:", e)
                warn("Facebook", str(e)[:150])
            time.sleep(random.uniform(2, 5))
        browser.close()


for s in cfg.get("ss", []):
    if s["url"].startswith("http"):
        try:
            run_ss(s)
        except Exception as e:
            print("ss error:", e)
            warn("ss.com", str(e)[:150])
        time.sleep(random.uniform(1, 3))

for s in cfg.get("vinted", []):
    if s["url"].startswith("http"):
        try:
            run_vinted(s)
        except Exception as e:
            print("vinted error:", e)
            warn("Vinted", str(e)[:150])
        time.sleep(random.uniform(1, 3))

fb = [s for s in cfg.get("facebook", []) if s["url"].startswith("http")]
fb_every = cfg.get("settings", {}).get("facebook_every_minutes", 60)
fb_due = time.time() - seen.get("last:facebook", 0) >= fb_every * 60 - 120
if fb and FB_STATE and fb_due:
    seen["last:facebook"] = int(time.time())
    run_facebook(fb)

cutoff = time.time() - 30 * 86400
seen = {k: v for k, v in seen.items()
        if k.startswith(("seeded:", "warn:", "last:")) or v > cutoff}
json.dump(seen, open(SEEN_FILE, "w"))
print(f"done, {sent} new alerts")
