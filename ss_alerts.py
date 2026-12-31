"""Watches ss.com, Vita Lombards and Banknote for the things in items.py and sends detailed alerts to Telegram.

Runs once and exits. GitHub Actions starts it every few minutes. No AI, no browser.
"""
import html
import json
import os
import re
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

import items as cfg

SITE = os.environ.get("SS_SITE", "https://www.ss.com")
VITA_FEED = os.environ.get("VITA_FEED", "https://vitalombards.lv/inc/xmlshop.php")  # their product feed, open to bots
VITA_EVERY = 55            # minutes between reads. It is a big file and changes slowly
VITA = "Vita Lombards"
BANKNOTE = "Banknote"
BN_SITE = os.environ.get("BN_SITE", "https://veikals.banknote.lv")
BN_NEW_EVERY = 55          # minutes between looks at the newest products
BN_FULL_EVERY = 8 * 60     # minutes between full reads, which find price drops and sold items
# Category numbers with the lowest and highest price to read: consoles, iPhones, iPads, Samsung tablets, speakers, monitors
BN_FULL = [((60, 328, 329, 330), 120, 900), ((35,), 500, 1400), ((43,), 100, 900), ((44,), 200, 900), ((286,), 90, 500), ((11,), 150, 700)]
SHOPS = (VITA, BANKNOTE)
TELEGRAM = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
STATE_FILE = Path(os.environ.get("STATE_FILE", "state/state.json"))
PAUSE = float(os.environ.get("PAUSE", "1.5"))  # seconds between pages

RIGA = ZoneInfo("Europe/Riga")
FIRST_RUN_PAGES = 5       # read more pages the first time, to learn the usual prices
MAX_PAGES = 3             # later runs stop once they reach ads they already know
MAX_ALERTS = 12           # detailed alerts per check, the rest come as one short list
KEEP_DAYS = 45            # how long ads are remembered for price comparison
GOOD_UNDER_LIMIT = 25     # % under your limit that counts as a really good deal
GOOD_UNDER_USUAL = 20     # % under the usual price that counts as a really good deal
TOO_CHEAP = 45            # below this % of the usual price an ad gets a scam warning
QUIET = [[9, 18]]           # alerts between these hours arrive without sound. Change it with /quiet in Telegram

NOW = datetime.now(RIGA)


class Blocked(Exception):
    pass


# ---------------------------------------------------------------- reading ss.com

web = requests.Session()
web.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"
web.headers["Accept-Language"] = "lv,en;q=0.8"


def get(url, **options):
    time.sleep(PAUSE)
    for attempt in (1, 2):
        try:
            r = web.get(url, timeout=25, **options)
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(5)
            continue
        if r.status_code in (403, 429):
            raise Blocked(f"{requests.utils.urlparse(url).hostname.removeprefix('www.')} answered {r.status_code}")
        if r.status_code >= 500 and attempt == 1:
            time.sleep(5)
            continue
        r.raise_for_status()
        r.encoding = "utf-8"
        return r


def tidy(text):
    return re.sub(r"\s+", " ", text or "").strip()


def to_price(text):
    m = re.search(r"(\d[\d ,.\u00a0]*)\s*€", text)
    if not m:
        return None
    n = re.sub(r"[ \u00a0]", "", m[1]).rstrip(".,")
    n = re.sub(r"[.,](?=\d{3}(\D|$))", "", n)  # 1,112 -> 1112
    try:
        return round(float(n.replace(",", ".")))
    except ValueError:
        return None


def read_list(page_html):
    """Every ad on a category page: id, link, title, region, price and the table columns."""
    soup = BeautifulSoup(page_html, "html.parser")
    ads = {}
    for row in soup.find_all("tr"):
        if row.find("tr"):
            continue  # an outer layout table
        links = [a for a in row.find_all("a", href=True) if "/msg/" in a["href"] and tidy(a.get_text())]
        if not links:
            continue
        link = max(links, key=lambda a: len(tidy(a.get_text())))
        ad_id = link["href"].rstrip("/").split("/")[-1].removesuffix(".html")
        title = tidy(link.get_text())
        cell = link.find_parent("td") or row
        region = tidy(tidy(cell.get_text(" ")).replace(tidy(link.get_text(" ")), "", 1))
        cols = [tidy(td.get_text(" ")) for td in cell.find_next_siblings("td")]
        if distance(region)[0] is None:  # the place may sit in a column of its own
            region = next((c for c in cols if distance(c)[0] is not None), region)
        price = next((p for p in (to_price(c) for c in reversed(cols)) if p), None)
        ads[ad_id] = dict(
            id=ad_id, url=requests.compat.urljoin(SITE, link["href"]), title=title, region=region, price=price,
            cols=[c for c in cols if c and "€" not in c and c != "-"],
        )
    return list(ads.values())


def read_ad(url):
    """Full text, date and photo of one ad."""
    page = get(url).text
    soup = BeautifulSoup(page, "html.parser")
    body = soup.find(id="msg_div_msg")
    text = tidy((body or soup.body or soup).get_text(" "))
    m = re.search(r"Datums:\s*(\d{2}\.\d{2}\.\d{4})\s+(\d{1,2}:\d{2})", tidy(soup.get_text(" ")))
    listed = datetime.strptime(f"{m[1]} {m[2]}", "%d.%m.%Y %H:%M").replace(tzinfo=RIGA) if m else None
    photo = re.search(r"https://i\.ss\.(?:com|lv)/gallery/[^\s\"'<>]+?\.(?:800|t)\.jpg", page)
    return dict(text=text[:4000] if body else "", listed=listed, photo=photo[0] if photo else None)


def read_vita_feed(text):
    """Every product in stock at Vita Lombards."""
    ads = []
    for item in re.findall(r"<item>(.*?)</item>", text, re.S):
        def tag(name):
            m = re.search(rf"<{name}>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</{name}>", item, re.S)
            return tidy(html.unescape(m[1])) if m else ""
        number = re.search(r"-(\d+)/?$", tag("link"))
        try:
            price = round(float(tag("price").replace(",", ".")))
        except ValueError:
            continue
        if not number or tag("in_stock") == "0" or price <= 0:
            continue
        ads.append(dict(
            id=f"vita-{number[1]}", url=tag("link"), title=re.sub(r"\s*\(P\d+\)$", "", tag("name")), region=VITA, price=price,
            cols=["lietota" if tag("used") == "1" else "jauna"], shop=VITA, photo=tag("image"), delivery=tag("delivery_latvija"),
        ))
    return ads


CONDITION = {"jauns": "new", "teicams": "excellent condition", "ļoti labs": "very good condition", "labs": "good condition",
             "vidējs": "average wear", "slikts": "heavy wear",
             "mazlietots": "lightly used", "lietots": "used", "ilgstoši lietots": "heavily used", "atjaunots": "refurbished"}


def page_lines(soup):
    for el in soup(["script", "style", "noscript"]):
        el.decompose()
    return [t for t in (tidy(x) for x in soup.get_text("\n").split("\n")) if t.strip(" :|")]


def label_value(lines, label):
    """The text after a label, on the same line or the next one."""
    for i, line in enumerate(lines):
        if line.lower().startswith(label.lower()):
            rest = line[len(label):].strip(" :|") or (lines[i + 1].strip(" :|") if i + 1 < len(lines) else "")
            return i, rest[:160]
    return None, ""


def read_banknote_item(p):
    """One product from Banknote's own product list."""
    prices = [float(p[k]) for k in ("price", "actual_price") if p.get(k) and float(p[k]) > 0]
    if not prices:
        return None
    category, state = p.get("category") or {}, (p.get("condition_t") or "").strip()
    term = re.fullmatch(r"(\d+)([md])", p.get("warranty_term") or "")
    return dict(
        id=f"bn-{p['id']}", number=int(p["id"]), url=p["url"], title=tidy(p["title"]), region=BANKNOTE, price=round(min(prices)), cols=[], shop=BANKNOTE,
        photo=BN_SITE + requests.utils.quote(p["img"]) if p.get("img") else None,
        category=((category.get("title") or {}).get("lv") or ""), cat=category.get("id"),
        info=dict(branch=(p.get("branche") or {}).get("final_title") or "", condition=CONDITION.get(state.lower(), state),
                  warranty=f"{term[1]}-{'month' if term[2] == 'm' else 'day'}" if term else None, pickup_only=bool(p.get("not_deliverable"))),
    )


def read_banknote_product(url):
    """What's in the box and any notes, from the product's own page."""
    soup = BeautifulSoup(get(url).text, "html.parser")
    big = soup.find("meta", property="og:image")
    lines = page_lines(soup)
    at, included = label_value(lines, "Komplektācija")
    found = [n for n in (at, label_value(lines, "Stāvoklis")[0]) if n is not None]
    near = lines[min(found):min(found) + 15] if found else []  # only the product's own lines, not menus or the footer
    note = next((x for x in near if 5 < len(x) < 200 and re.search(DAMAGE + r"|skrāpēj|skramb", x, re.I) and not re.search(r"\b(nav|bez)\b", x, re.I)), "")
    return dict(included=included, note=note, sold=any(x.startswith("Prece ir pārdota") for x in lines),
                photo=requests.compat.urljoin(BN_SITE, big["content"]) if big and big.get("content") else None)


def read_vita_product(url):
    """Branch, condition, warranty and defects from a Vita Lombards product page."""
    soup = BeautifulSoup(get(url).text, "html.parser")
    lines = page_lines(soup)

    def value(label):
        return label_value(lines, label)

    at, wear = value("Nolietojuma pakāpe")
    near = lines[max(0, at - 30):at + 30] if at is not None else []
    branch = next((x for x in near if re.fullmatch(r"[^€:]{3,45}\d[\w/ \-]*, ?[A-ZĀČĒĢĪĶĻŅŠŪŽ][^\d,€:]{2,25}", x)), "")
    warranty = next((m for m in (re.search(r"(\d{1,3}) ?d(?:ien\w*)?\.? garantija", x, re.I) for x in near) if m), None)
    return dict(
        text="", listed=None, photo=None, branch=branch, condition=CONDITION.get(wear.lower(), wear), defect=value("Prece ar defektu")[1],
        warranty=f"{warranty[1]}-day" if warranty else None, box=value("Ir oriģinālā kaste")[1].lower() == "jā",
        charger=value("Ir lādētājs")[1].lower(), free_delivery=any(x.lower().startswith("bezmaksas piegāde") for x in near),
    )


# ---------------------------------------------------------------- matching

# Banknote categories that are never the item itself: games, laptops, TVs, cases, accessories
BN_WRONG = r"spēles|portat|televizor|vāciņ|aksesuār|austiņ|pulksteņ"
BN_NOT_PARTS = r"portat|stacionār|telefon|viedtālr|konsol|televizor|spēles"


def has(pattern, text):
    return bool(pattern) and re.search(pattern, text, re.I) is not None


def gpu_model(brand, text):
    """The exact model, with the memory where it changes the price a lot. None if it's not in GPU_SOLD."""
    numbers = "30[89]0|40[789]0|50[6-9]0" if brand == "RTX" else "6800|69[05]0|7800|7900|90[67]0"
    m = re.search(rf"(?<!\d)({numbers})(?!\d)[\s\-]*(?:(ti[\s\-]*super|ti|super|xtx|xt|gre)(?![a-z]))?", text.lower())
    if not m:
        return None
    end = {"tisuper": " Ti Super", "ti": " Ti", "super": " Super", "xtx": " XTX", "xt": " XT", "gre": " GRE"}.get(re.sub(r"[\s\-]", "", m[2] or ""), "")
    model = f"{brand} {m[1]}{end}"
    if f"{model} 16GB" in cfg.GPU_SOLD:
        # Memory is written as "16GB", "16G", 16384 or 16000. If it's not given, count it as the cheaper 8 GB card.
        model += " 16GB" if re.search(r"(?<!\d)16 ?gb?\b|(?<!\d)16(384|000)(?!\d)", text, re.I) else " 8GB"
    return model if model in cfg.GPU_SOLD else None


def gpu_limit(model):
    return int(round(cfg.GPU_SOLD[model] * (100 - cfg.GPU_BELOW) / 100, -1))


def memory_size(ad):
    text = f"{ad['title']} {' '.join(ad['cols'])}"
    m = re.search(r"\b([248]) ?[x×*х] ?(\d{1,2}) ?gb", text, re.I)
    if m:
        return int(m[1]) * int(m[2])
    if ad["cols"] and re.fullmatch(r"\d{1,3}( ?gb)?", ad["cols"][0], re.I):
        return int(re.match(r"\d+", ad["cols"][0])[0])
    m = re.search(r"\b(\d{1,3}) ?gb", text, re.I)
    return int(m[1]) if m else None


def classify(ad, page, limits):
    """Which watched item an ad is, its exact variant and your price limit for it."""
    text = f"{ad['title']} {' '.join(ad['cols'])}"
    if has(cfg.SKIP, ad["title"]) or ad["price"] is None:
        return None
    for item in cfg.ITEMS:
        if page in SHOPS:  # a shop has everything in one list, so names are checked more strictly
            if not has(item.get("shop_match") or item["match"], text) or has(item.get("shop_skip"), text) or has(item.get("skip"), text):
                continue
            if has(BN_NOT_PARTS if item.get("gpu") or item.get("by_size") else BN_WRONG, ad.get("category", "")):
                continue
            if ("shop_only" in item and ad.get("category") != "Monitori" and not has(item["shop_only"], text)) or (ad["price"] < item.get("shop_min", 0) and not has(cfg.STORAGE, text)):
                continue
        elif page not in item["pages"] or (item["match"] and not has(item["match"], text)) or has(item.get("skip"), text):
            continue
        if "skip_cheap" in item and has(item["skip_cheap"][0], ad["title"]) and ad["price"] < item["skip_cheap"][1]:
            continue
        limit, variant = item["max"], item["name"]
        if item.get("gpu"):
            variant = gpu_model(item["gpu"], text)
            if not variant:
                continue
            limit = gpu_limit(variant)
        elif item.get("by_size"):
            size = memory_size(ad)
            if not size:
                continue
            variant = f"DDR5 {size}GB"
            limit = next((cap for gb, cap in sorted(item["by_size"].items()) if size <= gb), item["max"])
        elif item.get("variants"):
            hit = next((v for v in item["variants"] if not v[1] or has(v[1], text)), None)
            if not hit:
                continue
            variant = hit[0]
            limit = hit[2] if len(hit) > 2 else limit
        custom = limits.get(item["id"])
        if custom:
            limit = min(custom, limit) if item.get("by_size") or item["max"] is None else custom
        return dict(item=item, variant=variant, limit=limit, sold=cfg.GPU_SOLD.get(variant), custom=custom)
    return None


def distance(region):
    for places, near in ((cfg.NEAR, True), (cfg.FAR, False)):
        for name in sorted(places, key=len, reverse=True):
            if region.lower().startswith(name.lower()):
                return places[name], near
    return None, None


# ---------------------------------------------------------------- the extra details

def around(text, m, size=45):
    a, b = max(0, m.start() - size), min(len(text), m.end() + size)
    return ("…" if a else "") + text[a:b].strip() + ("…" if b < len(text) else "")


DAMAGE = r"nestrādā|bojāt|bojājum|saplīs|saplēst|ieplīs|plais[au]|defekt|rezerves daļ|ghost touch|не работает|слома[нл]|разбит|трещин|дефект|неисправ|на запчасти|broken|cracked"
PREPAY = r"priekšapmaks|avans[aāsu]|предоплат|аванс|prepay|advance pay"
MISSING = r"\b(?:bez|без)\s+(?:oriģināl\w+\s+)?(?:kast\w+|lādētāj\w*|pults|kontrolier\w+|kabeļ\w*|vad\w+|čeka|dokument\w+|коробк\w+|зарядк\w+|провод\w+|джойстик\w*|чека|документ\w+)"
WARRANTY = r"garantij\w*|гаранти\w*|warranty"


def notes(ad, details, info, usual):
    """Good signs and warnings found in the ad."""
    text = f"{ad['title']}. {details['text']}"
    good, bad = [], []

    m = re.search(r"(?:bater\w*|akumul\w*|батаре\w*|акб|аккум\w*|battery)\D{0,25}(\d{2,3}) ?%|(\d{2,3}) ?% ?(?:bater|akumul|батаре|акб|battery)", text, re.I)
    if m and 50 <= int(m[1] or m[2]) <= 100:
        good.append(f"battery {m[1] or m[2]}%")
    m = re.search(r"(\d[\d ]{0,5}) ?(?:h\b|stund\w*|час\w*|hours)", text, re.I) if info["item"]["id"] in ("bambu", "snapmaker") else None
    if m:
        good.append(f"{tidy(m[1])} print hours")
    m = re.search(WARRANTY, text, re.I)
    if m:
        no = re.search(r"\b(bez|nav|без|нет)\s*$", text[:m.start()], re.I) or re.match(r"\W{0,3}(vairs )?(nav|beigusies|нет|закончилась)\b", text[m.end():], re.I)
        (bad if no else good).append("no warranty" if no else f"warranty mentioned: “{around(text, m, 25)}”")
    if re.search(r"\bček[su]?\b|(?<!без )\bчек\b|receipt", text, re.I) and not re.search(r"\bbez čeka", text, re.I):
        good.append("receipt mentioned")

    for m in re.finditer(DAMAGE, text, re.I):
        if not re.search(r"\b(nav|bez|без|нет|no)\b[^.,;!]{0,25}$", text[:m.start()], re.I):
            bad.append(f"damage mentioned: “{around(text, m)}”")
            break
    m = re.search(PREPAY, text, re.I)
    if m and not re.search(r"\b(bez|без)\s*$", text[:m.start()], re.I):
        bad.append("asks for payment in advance. Don't pay before you see it")
    m = re.search(MISSING, text, re.I)
    if m:
        bad.append(f"something missing: “{tidy(m[0])}”")
    if ad.get("shop"):
        if details.get("warranty"):
            good.append(f"{details['warranty']} warranty")
        if details.get("box"):
            good.append("original box")
        if details.get("charger") == "jā":
            good.append("charger included")
        elif details.get("charger") == "nē":
            bad.append("no charger")
        if details.get("included"):
            good.append(f"included: “{details['included']}”")
        if details.get("note"):
            bad.append(f"note from the shop: “{details['note']}”")
        if details.get("sold"):
            bad.append("the shop's page says it's already sold")
        if details.get("pickup_only"):
            bad.append("no delivery, only pickup at the branch")
        else:
            good.append("free delivery to a parcel locker" if details.get("free_delivery") else f"delivery {ad['delivery']} €" if ad.get("delivery") else "can be delivered")
        if details.get("defect"):
            bad.append(f"damage noted by the shop: “{details['defect']}”")
        elif usual and ad["price"] < usual * TOO_CHEAP / 100:
            bad.append("price is far below normal, so read the shop's notes carefully")
    elif usual and ad["price"] < usual * TOO_CHEAP / 100:
        bad.append("price is far below normal. Broken, locked or a scam is likely, so only buy in person")
    elif not usual and info["limit"] and ad["price"] < info["limit"] * 0.3:
        bad.append("suspiciously cheap. Check it in person before paying")
    if details["listed"] is not None and not details["text"]:
        bad.append("the ad has almost no description")
    return good, bad


def is_great(price, info, usual):
    """A really good deal. For graphics cards the real selling price decides, for the rest your limit and the usual price."""
    if info.get("sold"):
        return price <= info["sold"] * (100 - GOOD_UNDER_USUAL) / 100
    return bool(info["limit"] and price <= info["limit"] * (100 - GOOD_UNDER_LIMIT) / 100) or bool(usual and price <= usual * (100 - GOOD_UNDER_USUAL) / 100)


def compare(ad, info, seen):
    """How the price sits among similar ads seen lately."""
    same = [s for i, s in seen.items() if i != ad["id"] and s.get("v") == info["variant"] and s.get("p") and not same_text(s, ad)]
    if len(same) >= 3:  # leave out scam prices, they would spoil the comparison
        middle = statistics.median(s["p"] for s in same)
        same = [s for s in same if s["p"] >= middle * TOO_CHEAP / 100]
    prices = sorted(s["p"] for s in same)
    usual = round(statistics.median(prices)) if len(prices) >= 3 else None
    here = [s for s in same if not s.get("gone")]  # still for sale
    cheaper = [s for s in here if s["p"] < ad["price"]]
    next_up = min((s for s in here if s["p"] >= ad["price"]), key=lambda s: s["p"], default=None)
    return dict(n=len(prices), usual=usual, cheaper=cheaper, next=next_up)


def title_key(ad):
    return re.sub(r"\W+", "", ad["title"].lower())[:60]


def same_text(old, ad):
    """The same ad posted again. Short titles like "Pārdodu PS5" don't count."""
    key = title_key(ad)
    return len(key) >= 25 and old.get("k") == key


def euro(n):
    return f"{n:,} €".replace(",", " ")


def when(dt):
    if dt is None:
        return ""
    day = "today" if dt.date() == NOW.date() else "yesterday" if dt.date() == (NOW - timedelta(days=1)).date() else dt.strftime("%d.%m.")
    return f"listed {day} {dt:%H:%M}"


def ago(iso):
    days = (NOW - datetime.fromisoformat(iso)).days
    return "seen today" if days < 1 else f"up for at least {days} day{'s' if days > 1 else ''}"


def build_alert(ad, info, details, cmp, old_price):
    e = html.escape
    price, limit, usual = ad["price"], info["limit"], cmp["usual"]
    under_limit = round((limit - price) / limit * 100) if limit else 0
    under_usual = round((usual - price) / usual * 100) if usual else None
    good, bad = notes(ad, details, info, info.get("sold") or usual)
    scam = any("far below" in b or "suspiciously" in b for b in bad)
    great = is_great(price, info, usual)
    broken = any(b.startswith(("damage", "note from")) for b in bad)
    head = "⚠️ Be careful" if scam else "🛠 Cheap, but damaged" if great and broken else "🔥 Really good deal" if great else "📉 Price drop" if old_price else "🔔 New"

    km, _ = distance(ad["region"])
    place = " · ".join(x for x in (ad["region"] or "place not given", details.get("branch")) if x) + (f" (~{km} km)" if km else "")
    state = next((s for c in ad["cols"] for k, s in (("jaun", "new"), ("lietot", "used")) if c.lower().startswith(k)), "")
    lines = [f"<b>{head}: {e(info['variant'])} · {euro(price)}</b>",
             e(" · ".join(x for x in (place, state, details.get("condition"), when(details["listed"])) if x)), ""]
    if old_price:
        lines.append(f"📉 Was {euro(old_price)}, now {euro(old_price - price)} less")
    if info.get("sold"):
        lines.append(f"💶 {round((info['sold'] - price) / info['sold'] * 100)}% below what it sells for used, about {euro(info['sold'])} (eBay, {cfg.GPU_DATE})")
    elif limit:
        lines.append(f"💶 {euro(limit - price)} ({under_limit}%) under your {euro(limit)} limit" if price < limit else f"💶 Exactly at your {euro(limit)} limit")
    if usual:
        gap = f"{under_usual}% below" if under_usual > 0 else "same as" if under_usual == 0 else f"{-under_usual}% above"
        lines.append(f"📊 {gap} the usual {euro(usual)} ({cmp['n']} similar ads)")
    elif cmp["n"]:
        lines.append(f"📊 Only {cmp['n']} similar ad{'s' if cmp['n'] > 1 else ''} seen so far, so the usual price isn't clear yet")
    else:
        lines.append("📊 No similar ads seen yet to compare with")
    if cmp["cheaper"]:
        c = min(cmp["cheaper"], key=lambda s: s["p"])
        lines.append(f"↳ {len(cmp['cheaper'])} cheaper, from <a href=\"{e(c['u'])}\">{euro(c['p'])}</a> ({e(c['r'])}, {ago(c['t'])})")
    elif cmp["next"]:
        n = cmp["next"]
        lines.append(f"↳ Cheapest one. Next is <a href=\"{e(n['u'])}\">{euro(n['p'])}</a> ({e(n['r'])}, {ago(n['t'])})")
    lines += [f"✅ {e(g[0].upper() + g[1:])}" for g in good]
    lines += [f"⚠️ {e(b[0].upper() + b[1:])}" for b in bad]
    lines += ["", f"🔍 <b>Check:</b> {e(info['item']['check'])}"]
    about = details["text"] or ad["title"]
    lines += ["", f"<i>{e(about[:260] + ('…' if len(about) > 260 else ''))}</i>"]
    return "\n".join(lines)


# ---------------------------------------------------------------- Telegram

def telegram(method, **data):
    try:
        answer = requests.post(f"{TELEGRAM}/bot{TOKEN}/{method}", json=data, timeout=25).json()
    except (requests.RequestException, ValueError) as err:
        answer = {"description": type(err).__name__}
    if not answer.get("ok"):
        # Never print the address: it holds the bot token.
        print(f"Telegram {method} failed: {answer.get('description')}")
    return answer


def is_quiet(hour):
    return any(a <= hour < b if a < b else hour >= a or hour < b for a, b in QUIET)


def quiet_text():
    return "Without sound: " + ", ".join(f"{a:02}:00-{b:02}:00" for a, b in QUIET) if QUIET else "Sound is always on"


def send(text, buttons=None, photo=None):
    data = dict(chat_id=CHAT, parse_mode="HTML", disable_notification=is_quiet(NOW.hour))
    if buttons:
        data["reply_markup"] = {"inline_keyboard": buttons}
    if photo and len(re.sub(r"<[^>]+>", "", text)) < 1000 and telegram("sendPhoto", photo=photo, caption=text, **data).get("ok"):
        return True
    data["link_preview_options"] = {"is_disabled": True}
    if telegram("sendMessage", text=text[:4000], **data).get("ok"):
        return True
    data.pop("reply_markup", None)  # in case a button was refused
    return bool(telegram("sendMessage", text=text[:4000], **data).get("ok"))


HELP = ("<b>Commands</b> (answered at the next check)\n"
        "/list – what I watch and your limits\n/max ps5 450 – change a limit\n/off oled, /on oled – pause or resume an item\n"
        "/skip word, /unskip word – hide ads with a word in the title\n/deals – cheapest ads right now\n/gpu – graphics card limits and prices\n/quiet 9-18 – hours without sound, /quiet off – always with sound")


def show_list(state):
    out = ["<b>Watching on ss.com, at Vita Lombards and at Banknote</b>"]
    for it in cfg.ITEMS:
        lim = state["limits"].get(it["id"], it["max"])
        rule = f"{cfg.GPU_BELOW}%+ below the real selling price, see /gpu" if it.get("gpu") else "limit per model" if lim is None else f"up to {euro(lim)}"
        out.append(f"{'⏸' if it['id'] in state['off'] else '•'} <code>{it['id']}</code> {html.escape(it['name'])}: {rule}")
    out.append(quiet_text())
    if state["skip"]:
        out.append("Also skipping: " + html.escape(", ".join(state["skip"])))
    return "\n".join(out)


def show_gpus(state, brand):
    """Limit, real selling price and cheapest current ad for every graphics card."""
    out = [f"<b>{brand} cards: your limit / sells for / cheapest now</b>"]
    for model, sold in cfg.GPU_SOLD.items():
        if not model.startswith(brand + " "):
            continue
        limit = gpu_limit(model)
        limit = min(limit, state["limits"].get(brand.lower(), limit))
        now = [s for s in state["ads"].values() if s.get("v") == model and s.get("p") and not s.get("gone") and datetime.fromisoformat(s["l"]) > NOW - timedelta(days=14)]
        line = f"• {model}: {euro(limit)} / {euro(sold)}"
        if now:
            s = min(now, key=lambda s: s["p"])
            line += f" / <a href=\"{html.escape(s['u'])}\">{euro(s['p'])}</a>{' 🔥' if s['p'] <= limit else ''}, {html.escape(s['r'])}"
        out.append(line)
    return "\n".join(out)


def show_deals(state):
    out = ["<b>Cheapest now, near Riga or with delivery</b>"]
    for it in cfg.ITEMS:
        if it["id"] in state["off"]:
            continue
        near = [s for s in state["ads"].values() if s.get("i") == it["id"] and not s.get("gone") and (s["r"] in SHOPS or distance(s["r"])[1]) and datetime.fromisoformat(s["l"]) > NOW - timedelta(days=14)]
        if near:
            s = min(near, key=lambda s: s["p"])
            out.append(f"• {html.escape(s['v'])}: <a href=\"{html.escape(s['u'])}\">{euro(s['p'])}</a>, {html.escape(s['r'])}")
    return "\n".join(out) if len(out) > 1 else "Nothing seen yet."


def handle_commands(state):
    answer = telegram("getUpdates", offset=state["offset"], timeout=0, allowed_updates=["message"])
    ids = {it["id"] for it in cfg.ITEMS}
    for up in answer.get("result", []):
        state["offset"] = up["update_id"] + 1
        msg = up.get("message") or {}
        if str((msg.get("chat") or {}).get("id")) != CHAT:
            continue  # only you can give commands
        words = (msg.get("text") or "").strip().split()
        if not words or not words[0].startswith("/"):
            continue
        cmd, args = words[0][1:].split("@")[0].lower(), [w.lower() for w in words[1:]]
        if cmd == "list":
            send(show_list(state))
        elif cmd == "deals":
            send(show_deals(state))
        elif cmd == "quiet" and args:
            hours = [[int(a), int(b)] for a, b in re.findall(r"\b(\d{1,2})(?::00)? ?[-–] ?(\d{1,2})(?::00)?\b", " ".join(args))]
            hours = [[a, b % 24] for a, b in hours if a < 24 and b <= 24 and a != b % 24]
            if hours or args[0] == "off":
                state["quiet"] = QUIET[:] = hours
                send(quiet_text() + ".")
            else:
                send("Write it like this: /quiet 9-18, or two times: /quiet 9-18 23-7")
        elif cmd == "gpu":
            send(show_gpus(state, "RTX"))
            send(show_gpus(state, "RX"))
        elif cmd == "max" and len(args) == 2 and args[0] in ids and args[1].isdigit() and int(args[1]) > 0:
            state["limits"][args[0]] = int(args[1])
            send(f"Limit for <b>{args[0]}</b> is now {euro(int(args[1]))}.")
        elif cmd in ("off", "on") and args and args[0] in ids:
            state["off"] = sorted((set(state["off"]) | {args[0]}) if cmd == "off" else (set(state["off"]) - {args[0]}))
            send(f"<b>{args[0]}</b> is {'paused' if cmd == 'off' else 'on again'}.")
        elif cmd in ("skip", "unskip") and args:
            word = " ".join(args)
            state["skip"] = sorted((set(state["skip"]) | {word}) if cmd == "skip" else (set(state["skip"]) - {word}))
            send(f"{'Skipping' if cmd == 'skip' else 'No longer skipping'} ads with “{html.escape(word)}”.")
        else:
            send(HELP)


# ---------------------------------------------------------------- one check

def load_state():
    base = dict(ads={}, offset=0, limits={}, off=[], skip=[], ready=[], empty={}, warned={}, vita=None, bn_new=None, bn_full=None, bn_last=0, gpu=None, quiet=None)
    try:
        base.update(json.loads(STATE_FILE.read_text("utf-8")))
    except FileNotFoundError:
        pass
    return base


def save_state(state):
    oldest = NOW - timedelta(days=KEEP_DAYS)
    state["ads"] = {i: s for i, s in state["ads"].items() if datetime.fromisoformat(s["l"]) > oldest}
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), "utf-8")
    tmp.replace(STATE_FILE)


def warn_once_a_day(state, kind, text):
    last = state["warned"].get(kind)
    if not last or datetime.fromisoformat(last) < NOW - timedelta(days=1):
        if send(text):
            state["warned"][kind] = NOW.isoformat()


def remember(ad, info, seen):
    """Stores an ad. Returns (is it new, the old price if it got cheaper)."""
    old, key = seen.get(ad["id"]), "" if ad.get("shop") else title_key(ad)
    twin = next((s for i, s in seen.items() if i != ad["id"] and same_text(s, ad) and s.get("v") == info["variant"]), None) if old is None and key else None
    before = (old or twin or {}).get("p")
    seen[ad["id"]] = dict(t=(old or {}).get("t", NOW.isoformat()), l=NOW.isoformat(), p=ad["price"], i=info["item"]["id"],
                          v=info["variant"], r=ad["region"], u=ad["url"], k=key, c=ad.get("cat"))
    return old is None and twin is None, before if before and ad["price"] <= before * 0.97 else None


def due(last, minutes):
    return not last or NOW - datetime.fromisoformat(last) >= timedelta(minutes=minutes)


def keep_matches(products, shop, state):
    fresh = []
    for ad in products:
        info = classify(ad, shop, state["limits"])
        if info:
            new, dropped = remember(ad, info, state["ads"])
            if new or dropped:
                fresh.append((ad, info, dropped))
    return fresh


def banknote_page(**query):
    answer = get(f"{BN_SITE}/lv/filter-products", params=query, headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"}).json()
    return [ad for ad in map(read_banknote_item, answer.get("data") or []) if ad], int(answer.get("last_page") or 1)


def check_banknote(state, report):
    if not due(state["bn_new"], BN_NEW_EVERY):
        return False, []
    state["bn_new"] = NOW.isoformat()
    first, products, seen = BANKNOTE not in state["ready"], {}, state["ads"]

    # The newest products of the whole shop, back to the last one already known.
    for n in range(1, 2 if first else 6):
        ads, _ = banknote_page(page=n, per_page=30)
        products.update((ad["id"], ad) for ad in ads if ad["number"] > state["bn_last"])
        if not ads or min(ad["number"] for ad in ads) <= state["bn_last"]:
            break
    report[BANKNOTE] = len(ads) if n == 1 else len(products)
    if not products and not ads:
        state["empty"][BANKNOTE] = state["empty"].get(BANKNOTE, 0) + 1
        return False, []
    newest = max([state["bn_last"]] + [ad["number"] for ad in products.values()])

    if first or due(state["bn_full"], BN_FULL_EVERY):
        for numbers, low, high in BN_FULL:
            here, n, last = {}, 1, 1
            while n <= min(last, 10):
                ads, last = banknote_page(page=n, per_page=30, categories_id=",".join(map(str, numbers)), min_price=low, max_price=high, sort=2)
                here.update((ad["id"], ad) for ad in ads)
                n += 1
            if last <= 10:
                for i, s in seen.items():
                    if s.get("r") == BANKNOTE and s.get("c") in numbers and low <= s["p"] <= high and i not in here:
                        s["gone"] = True
            products.update(here)
        state["bn_full"] = NOW.isoformat()
        report[BANKNOTE] = len(products)

    fresh = keep_matches(products.values(), BANKNOTE, state)
    state["bn_last"] = newest
    state["empty"].pop(BANKNOTE, None)
    if first:
        state["ready"].append(BANKNOTE)
    return first, fresh


def check_vita(state, report):
    if not due(state["vita"], VITA_EVERY):
        return False, []
    state["vita"] = NOW.isoformat()
    first, seen = VITA not in state["ready"], state["ads"]
    products = read_vita_feed(get(VITA_FEED).text)
    report[VITA] = len(products)
    if len(products) < 100:  # an empty or broken feed, not a sold-out shop
        state["empty"][VITA] = state["empty"].get(VITA, 0) + 1
        return False, []
    state["empty"].pop(VITA, None)
    here = {p["id"] for p in products}
    for i, s in seen.items():
        if s.get("r") == VITA and i not in here:
            s["gone"] = True
    fresh = keep_matches(products, VITA, state)
    if first:
        state["ready"].append(VITA)
    return first, fresh


def check_page(page, state, report):
    first = page not in state["ready"]
    seen, fresh, total = state["ads"], [], 0
    for n in range(1, (FIRST_RUN_PAGES if first else MAX_PAGES) + 1):
        r = get(f"{SITE}/lv/{page}/sell/" + (f"page{n}.html" if n > 1 else ""))
        if n > 1 and f"page{n}" not in r.url:
            break  # past the last page ss.com goes back to page 1
        ads = read_list(r.text)
        total += len(ads)
        new_here = 0
        for ad in ads:
            old = seen.get(ad["id"])
            if old is None:
                new_here += 1
            info = classify(ad, page, state["limits"])
            if not info:
                if old is None:
                    seen[ad["id"]] = dict(t=NOW.isoformat(), l=NOW.isoformat())
                else:
                    seen[ad["id"]] = dict(t=old["t"], l=NOW.isoformat())
                continue
            new, dropped = remember(ad, info, seen)
            if new or dropped:
                fresh.append((ad, info, dropped))
        if new_here <= len(ads) / 2:
            break  # newest ads come first, so the rest is already known
    if total:
        state["empty"].pop(page, None)
        if first:
            state["ready"].append(page)
    else:
        state["empty"][page] = state["empty"].get(page, 0) + 1
    report[page] = total
    return first, fresh


def wanted(ad, info, dropped, state):
    if info["item"]["id"] in state["off"] or any(w in ad["title"].lower() for w in state["skip"]):
        return False
    usual = compare(ad, info, state["ads"])["usual"]
    if info["limit"] and ad["price"] > info["limit"]:
        # A graphics card may also be clearly cheaper than the others here, if it's not above what it really sells for.
        cheap_here = info["sold"] and usual and ad["price"] <= min(info["sold"], info["custom"] or info["sold"], usual * (100 - cfg.GPU_BELOW) / 100)
        if not cheap_here:
            return False
    km, near = distance(ad["region"])
    if ad.get("shop"):
        near = True  # delivered all over Latvia
    elif km is None:
        if ad["region"]:
            return False  # too far away
        near = True  # no place given, better to show it
    return near or is_great(ad["price"], info, usual)


def main():
    if not TOKEN or not CHAT:
        sys.exit("Add the secrets TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to the repository first.")
    state = load_state()
    try:
        run(state)
    finally:
        save_state(state)  # also after an error, so nothing is sent twice


def short_line(ad, info):
    return f"• {html.escape(info['variant'])}: <a href=\"{html.escape(ad['url'])}\">{euro(ad['price'])}</a>, {html.escape(ad['region'])}"


def run(state):
    if state["quiet"] is not None:
        QUIET[:] = state["quiet"]
    handle_commands(state)
    pages = list(dict.fromkeys(p for it in cfg.ITEMS if it["id"] not in state["off"] for p in it["pages"]))
    report, alerts, baseline, was_new, blocked = {}, [], [], not state["ready"], None
    ready_before = list(state["ready"])
    for page in pages:
        try:
            first, fresh = check_page(page, state, report)
        except Blocked as err:
            blocked = err
            break  # what was found before this is still sent below
        except requests.RequestException as err:
            print(f"{page}: {type(err).__name__}")
            report[page] = None
            continue
        (baseline if first else alerts).extend(fresh)
    started = [p for p in report if p in state["ready"] and p not in ready_before]
    for shop, check in ((VITA, check_vita), (BANKNOTE, check_banknote)):
        try:
            first, fresh = check(state, report)
            (baseline if first else alerts).extend(fresh)
            started += [shop] if first else []
        except (Blocked, requests.RequestException) as err:
            print(f"{shop}: {err if isinstance(err, Blocked) else type(err).__name__}")
            state["empty"][shop] = state["empty"].get(shop, 0) + 1

    sent = 0
    good = sorted((a for a in alerts if wanted(*a, state)), key=lambda a: a[0]["price"])
    for ad, info, dropped in good[:MAX_ALERTS]:
        details = dict(text="", listed=None, photo=None)
        details.update(ad.get("info", {}))
        if ad.get("shop"):
            try:
                details.update((read_vita_product if ad["shop"] == VITA else read_banknote_product)(ad["url"]))
            except (Blocked, requests.RequestException) as err:
                print(f"{ad['id']}: {type(err).__name__}")
        elif not blocked:
            try:
                details = read_ad(ad["url"])
            except Blocked as err:
                blocked = err
            except requests.RequestException as err:
                print(f"{ad['id']}: {type(err).__name__}")
        if has(info["item"].get("skip"), details["text"]):
            continue
        text = build_alert(ad, info, details, compare(ad, info, state["ads"]), dropped)
        buttons = [[{"text": f"Open at {ad['shop']}" if ad.get("shop") else "Open ad", "url": ad["url"]}]]
        if not ad.get("shop"):
            buttons[0].append({"text": "Copy message to seller", "copy_text": {"text": info["item"]["ask"][:256]}})
        if send(text, buttons, details["photo"] or ad.get("photo")):
            sent += 1
        else:
            state["ads"].pop(ad["id"], None)  # try this one again next time
    if good[MAX_ALERTS:]:
        send("\n".join([f"<b>{len(good) - MAX_ALERTS} more within your limits:</b>"] + [short_line(a, i) for a, i, _ in good[MAX_ALERTS:MAX_ALERTS + 25]]))
    print(f"Read {report}, new or changed {len(alerts)}, alerts sent {sent}")
    if blocked:
        print(blocked)
        warn_once_a_day(state, "blocked", f"⚠️ {blocked}, so this check stopped early. I'll try again at the next one.")

    if started:
        now_good = sorted((b for b in baseline if wanted(b[0], b[1], None, state)), key=lambda b: (b[1]["item"]["id"], b[0]["price"]))
        names = ", ".join(p.split("/")[-1] for p in started)
        lines = ["<b>The watch is running</b>" if was_new else f"<b>Now also watching: {html.escape(names)}</b>",
                 f"Read {euro(sum(report.get(p) or 0 for p in started))[:-2]} ads. From now on you only get new ones and price drops."]
        if now_good:
            lines += ["", "<b>Already within your limits:</b>"]
            lines += [short_line(a, i) for a, i, _ in now_good[:25]]
        else:
            lines += ["", "Nothing there is within your limits right now."]
        send("\n".join(lines + (["", HELP] if was_new else [])))

    if state["gpu"] != cfg.GPU_DATE and cfg.GPUS in state["ready"] and not blocked:
        state["gpu"] = cfg.GPU_DATE  # new limits: show once what is within them already
        send(show_gpus(state, "RTX"))
        send(show_gpus(state, "RX"))

    broken = [p.split("/")[-1] for p, n in state["empty"].items() if n >= 3 and p in [*pages, *SHOPS]]
    if broken:
        warn_once_a_day(state, "layout", f"⚠️ I can't read these right now: {', '.join(broken)}. The page may have changed.")


if __name__ == "__main__":
    main()
