import json, os, re, time, random, hashlib
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ["TG_CHAT_ID"]
SEEN_FILE = "seen.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

PRICES_FILE = "prices.json"
seen = json.load(open(SEEN_FILE)) if os.path.exists(SEEN_FILE) else {}
prices = (json.load(open(PRICES_FILE)) if os.path.exists(PRICES_FILE)
          else {"hist": {}, "last": {}})
cfg = json.load(open("searches.json"))
# how long since the previous check? (GitHub sometimes starts runs very late)
_prev_run = seen.get("last:run")
lag_min = (time.time() - _prev_run) / 60 if _prev_run else 0
seen["last:run"] = int(time.time())
LATE_AFTER = cfg.get("settings", {}).get("late_warning_minutes", 30)
sent = 0


def tg(text):
    """Send a Telegram message. Returns True if it was delivered."""
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            data={"chat_id": CHAT, "text": text, "disable_web_page_preview": "true"},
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


def to_latvian(text):
    """Translate Russian text to Latvian (free Google endpoint). None if not Russian or on failure."""
    if not re.search("[А-Яа-яЁё]", text):
        return None
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "ru", "tl": "lv", "dt": "t", "q": text},
            headers={"User-Agent": UA}, timeout=10,
        )
        r.raise_for_status()
        out = "".join(part[0] for part in r.json()[0] if part and part[0])
        return out.strip() or None
    except Exception as e:
        print("translate error:", e)
        return None


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def eur(x):
    return f"{x:.0f}" if abs(x - round(x)) < 0.005 else f"{x:.2f}"


def passes(rules, price, title, text):
    blob = " " + (title + " " + text).lower()  # leading space lets " 4080" match whole numbers only
    if rules.get("exclude_words") and any(w.lower() in blob for w in rules["exclude_words"]):
        return False
    if rules.get("require_price") and price is None:
        return False
    if rules.get("max_price") and price is not None and price > rules["max_price"]:
        return False
    if rules.get("min_price") and price is not None and price < rules["min_price"]:
        return False
    kws = rules.get("must_contain")
    if kws and not any(w.lower() in blob for w in kws):
        return False
    also = rules.get("also_contain")
    if also and not any(w.lower() in blob for w in also):
        return False
    return True


def match(s, title, text):
    """Which item of this search does the listing belong to?
    Returns (group_name, rules), or (None, None) if it matches none of the items."""
    subs = s.get("items")
    if not subs:
        return "", s  # a normal search without items: the whole search is one group
    blob = " " + (title + " " + text).lower()
    for it in subs:
        kws = it.get("must_contain")
        if not kws or any(w.lower() in blob for w in kws):
            rules = dict(it)
            rules["exclude_words"] = list(s.get("exclude_words", [])) + list(it.get("exclude_words", []))
            if "require_price" not in rules and s.get("require_price"):
                rules["require_price"] = True  # search-level setting also applies to each item
            return it["name"], rules
    return None, None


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
    last = prices["last"]
    drop_pct = cfg.get("settings", {}).get("price_drop_percent", 5)
    now = int(time.time())
    new_prices = {}

    for iid, title, price, link, text in items:
        k = f"{src}:{iid}"
        grp, rules = match(s, title, text)
        if grp is None:  # belongs to none of your items: ignore it
            if k in seen:
                if now - seen[k] > 86400:
                    seen[k] = now
            else:
                seen[k] = now
            continue
        hkey = key if not grp else f"{key}:{grp}"
        hist = prices["hist"].setdefault(hkey, [])
        typical = median(hist) if len(hist) >= 15 else None  # needs some history first
        old = last.get(k)
        has_price = price is not None and price > 0
        header = None

        if k in seen:
            if now - seen[k] > 86400:  # still listed: refresh daily so it never expires
                seen[k] = now
            if has_price:
                last[k] = price
            dropped = (not first and has_price and old is not None and price < old
                       and (old - price) / old * 100 >= drop_pct)
            if not dropped or not passes(rules, price, title, text):
                continue
            header = f"Price drop: {eur(old)} -> {eur(price)} EUR"
        else:
            if has_price:
                last[k] = price
                no_price_rules = {a: b for a, b in rules.items()
                                  if a not in ("max_price", "min_price")}
                if passes(no_price_rules, price, title, text):
                    new_prices.setdefault(hkey, []).append(price)
            if first or not passes(rules, price, title, text):
                seen[k] = now
                continue

        name, _, rest = title.partition("\n")
        lv = to_latvian(name)
        if lv and lv.lower() != name.lower():
            title = lv + ("\n" + rest if rest else "")
        msg = (header + "\n" if header else "") + title
        if typical and has_price:
            diff = (typical - price) / typical * 100
            msg += (f"\nTypical: ~{eur(typical)} EUR "
                    f"({abs(diff):.0f}% {'below' if diff >= 0 else 'above'})")
            if diff >= 50:
                msg += "\nVery cheap - check condition, and watch for scams"
        if src == "ss.com":
            posted = ss_posted(link)
            if posted:
                msg += f"\nPosted: {posted}"
        if lag_min >= LATE_AFTER:
            msg += f"\nNote: previous check was {lag_min:.0f} min ago, so this alert may be late"
        if tg(f"{msg}\n{link}"):
            seen[k] = now  # only remembered once the alert was delivered
            sent += 1
        elif header and old is not None:
            last[k] = old  # alert failed: try the price drop again next run

    for hk, vals in new_prices.items():
        h = prices["hist"].setdefault(hk, [])
        h.extend(vals)
        del h[:-300]


def ss_posted(link):
    """Read the 'Datums: dd.mm.yyyy hh:mm' line from the ad page, if present."""
    try:
        r = requests.get(link, headers={"User-Agent": UA}, timeout=20)
        m = re.search(r"(?:Datums|Дата):\s*([\d.]+\s+[\d:]+)", r.text)
        return m.group(1) if m else None
    except Exception:
        return None


def ss_get(url):
    """Fetch an ss.com page, trying twice before giving up."""
    for attempt in (1, 2):
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=(10, 30))
            r.raise_for_status()
            return r
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3)


def run_ss(s):
    r = ss_get(s["url"])
    soup = BeautifulSoup(r.text, "html.parser")
    items = []
    # on a category page, only keep ads that belong to that category
    # (ss.com also shows ads from other categories there, e.g. repair services)
    cat = None
    path = urlparse(s["url"]).path
    if "search-result" not in path and "/lv/" in path:
        cat = path.split("/lv/", 1)[1].strip("/")
    for tr in soup.select('tr[id^="tr_"]'):
        iid = tr["id"][3:]
        if not iid.isdigit():
            continue
        a = tr.select_one("a.am") or tr.select_one("a[href*='/msg/']")
        if not a:
            continue
        if cat and cat not in a["href"]:
            continue
        tds = tr.find_all("td")
        price = first_number(tds[-1].get_text(" ", strip=True)) if tds else None
        price_txt = tds[-1].get_text(" ", strip=True) if tds else ""
        extra = [td.get_text(" ", strip=True) for td in tds[:-1]
                 if "msga2-o" in (td.get("class") or [])]
        extra = [e for e in extra if e]
        title = " ".join(a.get_text(" ", strip=True).split())  # one tidy line
        if len(title) > 110:
            title = title[:107].rstrip() + "..."
        if price_txt:
            title += f"\nPrice: {price_txt}"
        if extra:
            title += "\nDetails: " + " | ".join(extra)
        items.append((iid, title, price, urljoin(s["url"], a["href"]),
                      tr.get_text(" ", strip=True)))
    process("ss.com", s, items)


for s in cfg.get("ss", []):
    if s["url"].startswith("http"):
        fkey = "fails:" + s["name"]
        try:
            run_ss(s)
            if seen.get(fkey):
                seen[fkey] = 0
        except Exception as e:
            print("ss error:", e)
            seen[fkey] = seen.get(fkey, 0) + 1
            if seen[fkey] >= 3:  # one-off timeouts are normal; only warn if it keeps failing
                warn("ss.com", f"{s['name']} failed {seen[fkey]} runs in a row: {str(e)[:120]}")
        time.sleep(random.uniform(1, 3))

cutoff = time.time() - 30 * 86400
seen = {k: v for k, v in seen.items()
        if k.startswith(("seeded:", "warn:", "last:", "fails:")) or v > cutoff}
json.dump(seen, open(SEEN_FILE, "w"))
prices["last"] = {k: v for k, v in prices["last"].items() if k in seen}
json.dump(prices, open(PRICES_FILE, "w"))
print(f"done, {sent} new alerts")
