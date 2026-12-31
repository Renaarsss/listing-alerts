# What to watch on ss.com, at Vita Lombards and at Banknote. The number after max= is your price limit in euros.
# You can also change limits from Telegram: /max ps5 450, /off oled, /on oled

PC = "electronics/computers/"
CONSOLES = PC + "game-consoles"
TABLETS = PC + "tablets"
PRINTERS = PC + "printers-scanners-cartridges/printers"
MONITORS = PC + "monitors"
MEMORY = PC + "completing-pc/ram"
GPUS = PC + "completing-pc/video"
SPEAKERS = "electronics/audio-video-dvd-sat/audio/loudspeakers"
IPHONE = "electronics/phones/mobile-phones/apple/iphone-17-pro-max"

# Regions as ss.com writes them, with rough distance from Riga in km.
NEAR = {"Rīga": 0, "Rīgas rajons": 25, "Jūrmala": 20, "Ogre": 36, "Jelgava": 42}
# These only alert when the price is a really good deal.
FAR = {"Tukums": 68, "Bauska": 67, "Dobele": 72, "Aizkraukle": 85, "Limbaži": 90, "Cēsis": 90}

# Ads with these words in the title are always skipped (Latvian, Russian, English).
SKIP = (r"\bp[eē]rku|\bpērkam|куплю|покупаю|скупка|uzpirk"
        r"|\bportal\b|портал|\bvr ?2?\b|\bвр\b|\bstūre|\bруль|\bremont[sua]?\b|\bремонт"
        r"|\bīrē|\bnoma\b|аренда|прокат")

# Skipped only when cheap: a 40 € "pults" is a controller, a 450 € PS5 "ar 2 pultīm" is a console.
# Same for a separate disc drive, stand, charger or case, and for old iPads locked with iCloud.
CONTROLLER = r"disku? lasīt|diskdzin|disc drive|disk drive|дисковод|statīv|подставк|dzesēt|lādēt[āa]j|зарядн|\bpult|kontrol+ier|dualsense|gamepad|joy-?con|пульт|джойстик|геймпад|контроллер"

# Shops often name an iPad only by its model code. These are the 12.9" ones.
IPAD_CODES = r"\b(a1584|a1652|a1670|a1671|a1821|a1876|a1895|a1983|a2014|a2069|a2229|a2232|a2233|a2378|a2379|a2461|a2462|a2436|a2437|a2764|a2766)\b"
TABLET_JUNK = r"icloud|rezerves daļ|запчаст|vāciņ|maciņ|чехол|\bcase\b|klaviatūr|клавиатур|keyboard|pencil|s ?pen\b"

# Shops write games as "Bramble PS5" and consoles as "Sony Ps5 Cfi-1216A 825 gb", so a cheap item needs a storage size.
STORAGE = r"\b\d{2,4} ?gb\b|\b[12] ?tb\b|\bcfi-?\d|\bbee-?0"
LAPTOP = r"\b(240|256|480|500|512|1000|1024|2048) ?gb|\b[12] ?tb|laptop|notebook|portatīv|legion|thinkpad|macbook"

# Many ads give only the model code and never say "OLED".
OLED_CODES = (r"\b\d{2}g[rs]9[56]|\b\d{2}gx[79]\d{2}|\bg6[01]sd|\bg8[015]s[bdf]\b|\bg9[135]s[cdf]\b"
              r"|\b(pg27aqd|pg27ucd|pg32ucd|pg34wcd|pg39wcd|pg42uq|pg48uq|pg49wcd|xg27aqd|xg27ucd|xg27acd|xg34wcd)"
              r"|\baw(2725df|2725q|3225qf|3423dw|3425dw)|\b(27[12]q[rp]x|32[12]u[rp]x|34[12]cqpx|49[12]cqp)"
              r"|\b[fm]o(27|32|34)[a-z]|\bag\d{3}(qzd|qkd|ud|uzd)|\b(27m2n8[58]00|32m2[nc]8900|34m2c8600|42m2n8900|49m2c8900)|\bx27u\b")

HELLO = "Sveiki! Vai {} vēl ir pieejams? "

# What each card really sells for used, in euros: middle price of finished eBay sales in Europe and the US,
# 30 days up to 30.12.2026 (pcprice.watch). Lines with "guess" had no sales data of their own.
GPU_DATE = "Dec 2026"
GPU_SOLD = {
    "RTX 5090": 6376, "RTX 5080": 1917, "RTX 5070 Ti": 1387, "RTX 5070": 866, "RTX 5060 Ti 16GB": 764, "RTX 5060 Ti 8GB": 512,
    "RTX 4090": 3086, "RTX 4080": 1189, "RTX 4070 Ti Super": 1007, "RTX 4070 Ti": 775, "RTX 4070 Super": 721, "RTX 4070": 654,
    "RTX 3090": 1540, "RTX 3080 Ti": 620, "RTX 3080": 486,
    "RTX 4080 Super": 1295,   # guess: 9% above the 4080, as in US sales
    "RTX 3090 Ti": 1715,      # guess: 11% above the 3090, as in US sales
    "RX 9070 XT": 951, "RX 9070": 815, "RX 9060 XT 16GB": 637, "RX 7900 XTX": 1204, "RX 7900 XT": 828, "RX 7800 XT": 642,
    "RX 6900 XT": 582, "RX 6800 XT": 508,
    "RX 9070 GRE": 690, "RX 9060 XT 8GB": 530,  # guess: 11% below the price of a new one
    "RX 6950 XT": 638,        # guess: 10% above the 6900 XT, as in US sales
    "RX 9060 GRE": 470, "RX 9060": 450,         # guess: a bit below the 9060 XT 8GB
}
GPU_BELOW = 15  # alert when a card is at least this many % below what it sells for

ITEMS = [
    dict(
        id="ps5", name="PlayStation 5", max=500, pages=[CONSOLES],
        match=r"\bps ?5\b|play ?station ?5|\bcfi-?\d", skip_cheap=(CONTROLLER, 150), shop_min=150,
        variants=[("PS5 Pro", r"\bpro\b|cfi-?7\d"), ("PS5 Digital", r"digit[aā]l|cfi-?\d{4}b|bez disk|без дисковод"), ("PS5", "")],
        check="controller stick drift, fan noise, account signed out, box or receipt",
        ask=HELLO.format("PS5") + "Vai ir čeks vai garantija, un vai pults darbojas bez stick drift? Vai uz vietas varēšu pārbaudīt? Paldies!",
    ),
    dict(
        id="xsx", name="Xbox Series X", max=500, pages=[CONSOLES],
        match=r"series ?x\b", skip_cheap=(CONTROLLER, 150), shop_min=150,
        check="disc drive reads a game, fan noise, account signed out",
        ask=HELLO.format("Xbox Series X") + "Vai ir čeks vai garantija, un vai diskdzinis darbojas? Vai uz vietas varēšu pārbaudīt? Paldies!",
    ),
    dict(
        id="switch2", name="Nintendo Switch 2", max=350, pages=[CONSOLES],
        match=r"switch ?2\b|\bbee-?001", skip_cheap=(CONTROLLER, 120), shop_min=120,
        check="dock, charger and cables included, both Joy-Con, screen scratches",
        ask=HELLO.format("Switch 2") + "Vai komplektā ir doks, lādētājs un abi Joy-Con? Vai ir čeks vai garantija? Paldies!",
    ),
    dict(
        id="ddr5", name="DDR5 memory", max=400, pages=[MEMORY],
        match=r"ddr ?-?5\b|ddr ?v\b", skip=r"so-?dimm|laptop|portatīv|klēpjdator|piezīmjdator|ноутбук", shop_skip=LAPTOP,
        by_size={8: 100, 16: 200, 32: 400},  # total GB: limit
        check="desktop DIMM and not SODIMM, both sticks the same, exact model on the label",
        ask=HELLO.format("DDR5 atmiņa").replace("pieejams", "pieejama") + "Vai tā ir stacionārajam datoram (DIMM)? Kāds ir precīzs modelis, un vai ir garantija? Paldies!",
    ),
    dict(
        id="bambu", name="Bambu Lab", max=500, pages=[PRINTERS],
        match=r"bambu", skip=r"filament|plastmas|филамент",
        variants=[("Bambu H2", r"\bh2[a-z]?\b"), ("Bambu X1", r"\bx1"), ("Bambu P2S Combo", r"p2s.*(combo|ams)"), ("Bambu P2S", r"p2s"),
                  ("Bambu P1S Combo", r"p1s.*(combo|ams)"), ("Bambu P1S", r"p1s"), ("Bambu P1P", r"p1p"),
                  ("Bambu A1 mini", r"a1 ?mini"), ("Bambu A1 Combo", r"\ba1\b.*(combo|ams)"), ("Bambu A1", r"\ba1\b"), ("Bambu Lab", "")],
        check="print hours, a test print, AMS feeding every slot, nozzle and bed wear",
        ask=HELLO.format("printeris") + "Cik drukas stundu tam ir, un vai AMS ir komplektā? Vai varēšu redzēt testa druku? Paldies!",
    ),
    dict(
        id="snapmaker", name="Snapmaker", max=500, pages=[PRINTERS],
        match=r"snapmaker",
        check="exact model, all modules included, a test print",
        ask=HELLO.format("Snapmaker") + "Kurš tieši modelis, un kas ir komplektā? Vai varēšu redzēt testa druku? Paldies!",
    ),
    dict(
        id="iphone", name="iPhone 17 Pro Max", max=800, pages=[IPHONE],
        match="",  # this page only holds this model
        shop_match=r"iphone ?17 ?pro ?max",
        variants=[("iPhone 17 Pro Max 2TB", r"\b2 ?tb|\b2048"), ("iPhone 17 Pro Max 1TB", r"\b1 ?tb|\b1024"),
                  ("iPhone 17 Pro Max 512GB", r"\b512"), ("iPhone 17 Pro Max 256GB", "")],
        check="iCloud signed out in front of you, IMEI matches, battery health, Face ID, cameras",
        ask=HELLO.format("iPhone 17 Pro Max") + "Cik % ir baterija, un vai ekrāns vai korpuss nav remontēts? Vai uz vietas izrakstīsieties no iCloud? Paldies!",
    ),
    dict(
        id="tabultra", name="Galaxy Tab Ultra", max=500, pages=[TABLETS],
        match=r"tab ?-?s? ?\d{1,2} ?-?ultra|ultra.{0,15}\btab\b|\bsm-?x9[0-3]\d", skip_cheap=(TABLET_JUNK, 150),
        variants=[(f"Tab S{n} Ultra", rf"(s|tab) ?{n} ?-?ultra|\bsm-?{code}") for n, code in ((12, "x94"), (11, "x93"), (10, "x92"), (9, "x91"), (8, "x90"))] + [("Tab Ultra", "")],
        check="screen for burn-in and cracks, S Pen included, Samsung account removed",
        ask=HELLO.format("Galaxy Tab Ultra") + "Cik GB ir atmiņa, un vai S Pen ir komplektā? Vai ekrānam nav plaisu vai izdegumu? Paldies!",
    ),
    dict(
        id="ipad", name='iPad 12.9"/13"', max=500, pages=[TABLETS],
        match=r"ipad.*(12[.,]9|(pro|air)\W{0,3}13\b|\b13 ?(\"|”|''|-?inch|coll))|12[.,]9.*ipad|" + IPAD_CODES, skip_cheap=(TABLET_JUNK, 120),
        variants=[("iPad 13\" M5", r"\bm5\b"), ("iPad 13\" M4", r"\bm4\b"), ("iPad 13\" M3", r"\bm3\b"), ("iPad 12.9\" M2", r"a2436|a2437|a2764|a2766|\bm2\b|\b6(\.|th)? ?(gen|paaud)"), ("iPad 12.9\" M1", r"a2378|a2379|a2461|a2462|\bm1\b|2021|\b5(\.|th)? ?(gen|paaud)"),
                  ("iPad 12.9\" 2020", r"a2069|a2229|a2232|a2233|2020|\b4(\.|th)? ?(gen|paaud)"), ("iPad 12.9\" 2018", r"a1876|a1895|a1983|a2014|2018|\b3(\.|rd)? ?(gen|paaud)"),
                  ("iPad 12.9\" 2017", r"a1670|a1671|a1821|2017|\b2(\.|nd)? ?(gen|paaud)"), ("iPad 12.9\" 2015", r"a1584|a1652|2015|\b1(\.|st)? ?(gen|paaud)"), ("iPad 12.9\"/13\"", "")],
        check="exact generation, storage size, touch in all four corners, iCloud signed out",
        ask=HELLO.format("iPad") + "Kura paaudze, cik GB, un kā tur baterija? Vai ekrānam nav plaisu vai ghost touch? Paldies!",
    ),
    dict(
        id="partybox", name="JBL PartyBox", max=None, pages=[SPEAKERS],
        match=r"party ?-?box",
        variants=[("PartyBox Club 120", r"club ?120", 200), ("PartyBox Stage 320", r"stage ?320|\b320\b", 320), ("PartyBox Ultimate", r"ultimate", 400),
                  ("PartyBox 720", r"\b720\b", 400), ("PartyBox 710", r"\b710\b", 400), ("PartyBox 520", r"\b520\b", 400), ("PartyBox 310", r"\b310\b", 300),
                  ("PartyBox 130", r"\b130\b", 220), ("PartyBox 120", r"\b120\b", 200), ("PartyBox 110", r"\b110\b", 200), ("PartyBox 100", r"\b100\b", 200)],
        check="plays loud on battery, Bluetooth, both woofers, charging port",
        ask=HELLO.format("PartyBox") + "Cik ilgi tur baterija, un vai abi skaļruņi strādā bez trokšņiem? Vai uz vietas varēšu pārbaudīt? Paldies!",
    ),
    dict(
        id="oled", name="OLED monitor", max=500, pages=[MONITORS],
        match=r"oled|" + OLED_CODES, skip=r"portatīv|portable|портативн",
        shop_only=OLED_CODES + r"|monit|\bhz\b|ultragear|odyssey|\bag\d{3}|\baw\d{4}|\bpg\d{2}|\bxg\d|\b[fgm]o\d{2}|\b\d{2}g[psx]\d",
        check="burn-in on a grey picture, dead pixels, warranty papers",
        ask=HELLO.format("monitors") + "Vai ir izdegumi vai beigti pikseļi, un cik ilgi vēl ir garantija? Kāds ir precīzs modelis? Paldies!",
    ),
    # Graphics cards take their limits from GPU_SOLD above.
    dict(
        id="rtx", name="RTX graphics card", max=None, pages=[GPUS], gpu="RTX", shop_skip=LAPTOP,
        shop_match=r"(rtx|geforce)\D{0,15}(30[89]0|40[789]0|50[6-9]0)(?!\d)",
        match=r"(?<!\d)(30[89]0|40[789]0|50[6-9]0)(?!\d)",
        check="run a game or FurMark for 10 minutes, temperatures, no coil whine or artefacts",
        ask=HELLO.format("videokarte").replace("pieejams", "pieejama") + "Vai tā ir remontēta vai izmantota rakšanai? Vai varēšu redzēt to darbībā? Vai ir garantija? Paldies!",
    ),
    dict(
        id="rx", name="Radeon graphics card", max=None, pages=[GPUS], gpu="RX", shop_skip=LAPTOP,
        shop_match=r"(\brx|radeon)\D{0,15}(6800|69[05]0|7800|7900|90[67]0)(?!\d)",
        match=r"(?<!\d)(6800|69[05]0|7800|7900|90[67]0)(?!\d)",
        check="run a game or FurMark for 10 minutes, temperatures, no artefacts",
        ask=HELLO.format("videokarte").replace("pieejams", "pieejama") + "Vai tā ir remontēta vai izmantota rakšanai? Vai varēšu redzēt to darbībā? Vai ir garantija? Paldies!",
    ),
]
