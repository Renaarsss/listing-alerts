# What to watch on ss.com. The number after max= is your price limit in euros.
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

TABLET_JUNK = r"icloud|rezerves daļ|запчаст|vāciņ|maciņ|чехол|\bcase\b|klaviatūr|клавиатур|keyboard|pencil|s ?pen\b"

HELLO = "Sveiki! Vai {} vēl ir pieejams? "

ITEMS = [
    dict(
        id="ps5", name="PlayStation 5", max=500, pages=[CONSOLES],
        match=r"\bps ?5\b|play ?station ?5", skip_cheap=(CONTROLLER, 150),
        variants=[("PS5 Pro", r"\bpro\b"), ("PS5 Digital", r"digit[aā]l|bez disk|без дисковод"), ("PS5", "")],
        check="controller stick drift, fan noise, account signed out, box or receipt",
        ask=HELLO.format("PS5") + "Vai ir čeks vai garantija, un vai pults darbojas bez stick drift? Vai uz vietas varēšu pārbaudīt? Paldies!",
    ),
    dict(
        id="xsx", name="Xbox Series X", max=500, pages=[CONSOLES],
        match=r"series ?x\b", skip_cheap=(CONTROLLER, 150),
        check="disc drive reads a game, fan noise, account signed out",
        ask=HELLO.format("Xbox Series X") + "Vai ir čeks vai garantija, un vai diskdzinis darbojas? Vai uz vietas varēšu pārbaudīt? Paldies!",
    ),
    dict(
        id="switch2", name="Nintendo Switch 2", max=350, pages=[CONSOLES],
        match=r"switch ?2\b", skip_cheap=(CONTROLLER, 120),
        check="dock, charger and cables included, both Joy-Con, screen scratches",
        ask=HELLO.format("Switch 2") + "Vai komplektā ir doks, lādētājs un abi Joy-Con? Vai ir čeks vai garantija? Paldies!",
    ),
    dict(
        id="ddr5", name="DDR5 memory", max=400, pages=[MEMORY],
        match=r"ddr ?-?5\b|ddr ?v\b", skip=r"so-?dimm|laptop|portatīv|klēpjdator|piezīmjdator|ноутбук",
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
        variants=[("iPhone 17 Pro Max 2TB", r"\b2 ?tb|\b2048"), ("iPhone 17 Pro Max 1TB", r"\b1 ?tb|\b1024"),
                  ("iPhone 17 Pro Max 512GB", r"\b512"), ("iPhone 17 Pro Max 256GB", "")],
        check="iCloud signed out in front of you, IMEI matches, battery health, Face ID, cameras",
        ask=HELLO.format("iPhone 17 Pro Max") + "Cik % ir baterija, un vai ekrāns vai korpuss nav remontēts? Vai uz vietas izrakstīsieties no iCloud? Paldies!",
    ),
    dict(
        id="tabultra", name="Galaxy Tab Ultra", max=500, pages=[TABLETS],
        match=r"tab ?-?s? ?\d{1,2} ?-?ultra|ultra.{0,15}\btab\b", skip_cheap=(TABLET_JUNK, 150),
        variants=[(f"Tab S{n} Ultra", rf"s ?{n} ?-?ultra") for n in (12, 11, 10, 9, 8)] + [("Tab Ultra", "")],
        check="screen for burn-in and cracks, S Pen included, Samsung account removed",
        ask=HELLO.format("Galaxy Tab Ultra") + "Cik GB ir atmiņa, un vai S Pen ir komplektā? Vai ekrānam nav plaisu vai izdegumu? Paldies!",
    ),
    dict(
        id="ipad", name='iPad 12.9"/13"', max=500, pages=[TABLETS],
        match=r"ipad.*(12[.,]9|(pro|air)\W{0,3}13\b|\b13 ?(\"|”|''|-?inch|coll))|12[.,]9.*ipad", skip_cheap=(TABLET_JUNK, 120),
        variants=[("iPad 13\" M5", r"\bm5\b"), ("iPad 13\" M4", r"\bm4\b"), ("iPad 13\" M3", r"\bm3\b"), ("iPad 12.9\" M2", r"\bm2\b|\b6(\.|th)? ?(gen|paaud)"), ("iPad 12.9\" M1", r"\bm1\b|2021|\b5(\.|th)? ?(gen|paaud)"),
                  ("iPad 12.9\" 2020", r"2020|\b4(\.|th)? ?(gen|paaud)"), ("iPad 12.9\" 2018", r"2018|\b3(\.|rd)? ?(gen|paaud)"),
                  ("iPad 12.9\" 2017", r"2017|\b2(\.|nd)? ?(gen|paaud)"), ("iPad 12.9\" 2015", r"2015|\b1(\.|st)? ?(gen|paaud)"), ("iPad 12.9\"/13\"", "")],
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
        match=r"oled", skip=r"portatīv|portable|портативн",
        check="burn-in on a grey picture, dead pixels, warranty papers",
        ask=HELLO.format("monitors") + "Vai ir izdegumi vai beigti pikseļi, un cik ilgi vēl ir garantija? Kāds ir precīzs modelis? Paldies!",
    ),
    # Graphics cards have no fixed limits here. They only alert when clearly cheaper than the same model usually is.
    dict(
        id="rtx", name="RTX graphics card", max=1500, pages=[GPUS], only_if_below_usual=15,
        match=r"\b(rtx ?-?|geforce ?)?(30[89]0|40[6-9]0|50[6-9]0)\b|rtx ?-?(30[89]0|40[6-9]0|50[6-9]0)", gpu="RTX",
        check="run a game or FurMark for 10 minutes, temperatures, no coil whine or artefacts",
        ask=HELLO.format("videokarte").replace("pieejams", "pieejama") + "Vai tā ir remontēta vai izmantota rakšanai? Vai varēšu redzēt to darbībā? Vai ir garantija? Paldies!",
    ),
    dict(
        id="rx", name="Radeon graphics card", max=800, pages=[GPUS], only_if_below_usual=15,
        match=r"\brx ?-?(68|69|77|78|79|90)\d0|radeon.*\b(68|69|77|78|79|90)[5-9]0\b", gpu="RX",
        check="run a game or FurMark for 10 minutes, temperatures, no artefacts",
        ask=HELLO.format("videokarte").replace("pieejams", "pieejama") + "Vai tā ir remontēta vai izmantota rakšanai? Vai varēšu redzēt to darbībā? Vai ir garantija? Paldies!",
    ),
]
