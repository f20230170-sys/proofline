"""Dock 60 source. Decisions here are test intentions, not application inputs."""

import csv
from decimal import ROUND_HALF_UP
from decimal import Decimal as D

from openpyxl import Workbook

from generate import header

# Supplier, name, order, SKU, description, ordered, price, opening quantity and opening spend.
BOOK = """
21|Kaveri Fibre|8101|C6|Cat6 cable drum|10|4600|4|18400
22|Oriel Safety|8201|G40|Nitrile gloves|50|320
22|Oriel Safety|8202|G41|Nitrile gloves|30|320
22|Oriel Safety|8203|VIS|Clear face shield|40|525
22|Oriel Safety|8204|EAR|Disposable ear plugs|40|550
22|Oriel Safety|8205|BOT|Rain boots|40|550
22|Oriel Safety|8206|MSK|Respirator mask|40|550
22|Oriel Safety|8207|HAT|Yellow hard hat|40|550
22|Oriel Safety|8208|KIT|Site safety kit|40|550
29|Frostline Labs|8901|D1|Portable SSD drive|60|5800
29|Frostline Labs|8902|D2|Optical scanner|12|5800
29|Frostline Labs|8903|D3|Desktop data hub|16|5800
29|Frostline Labs|8904|D4|Bluetooth speaker|12|5800
29|Frostline Labs|8905|D5|Pocket barcode scanner|18|5800
29|Frostline Labs|8906|D6|Display cable reel|16|5800
29|Frostline Labs|8907|D7|Acoustic foam panel|40|5800
29|Frostline Labs|8908|D8|Table microphone|22|5800
29|Frostline Labs|8909|D9|Wireless headset|25|5800
29|Frostline Labs|6101|ARR|Solar panel array|4|285000
29|Frostline Labs|7501|FAN|Ceiling fan|6|3700
29|Frostline Labs|9301|FRM|Aluminium frame|35|1460
29|Frostline Labs|9701|CAP|Capacitor|100|110
29|Frostline Labs|9801|LED|Track spotlight|8|2450
29|Frostline Labs|9901|SUB|Team licence|50|1000
29|Frostline Labs|6907|PSU|Power unit|9|500
30|Myna Services|9001|JB|Office cleaning service|20|2900
30|Myna Services|9002|GS|Office security patrol|20|2900
30|Myna Services|9003|AS|Electrical safety checks|20|2900
30|Myna Services|9004|GD|Garden maintenance|20|2900
30|Myna Services|9005|PC|Paper stationery delivery|20|2900
30|Myna Services|9006|VN|Vehicle rental|20|2900
30|Myna Services|9007|TR|Document shredding|20|2900
30|Myna Services|9008|CR|Meeting room rental|20|2900
23|Delta Studios|8301|ARM|Monitor arm|15|1900
23|Delta Studios|8301|MAT|Desk mat|15|1100
24|Kite Foundry|8401|BOLT|Steel anchor bolt|200|125
25|Harbour Press|8501|PAD|Grid notepad|80|65
26|Sora Ceramics|8601|MUG|Stoneware mug|45|360
27|Vela Textiles|8701|LIN|Cotton table linen|18|1200
28|Cedar Audio|8801|MIC|Studio microphone|4|2850
31|Coral Books|9101|MAP|Road atlas|27|230
31|Coral Books|9101|PEN|Graphite pencil|70|15
32|Mango Kiln|9201|POT|Garden planter|18|370
33|Silver Arc|9401|SLV|Insulated sleeve|90|440
34|Reef Imports|9501|WAX|Wax seal|38|250
35|Opal Glass|9601|JAR|Glass jar|10|110
40|Pine Paper|7101|RIM|A4 paper ream|45|280
41|River Stone|7201|TIL|Floor tile|51|350
42|Civic Signs|7301|SIG|Exit sign|15|425
43|Prism Works|7401|INK|UV pigment|40|500
45|Banyan Tools|7601|KIT2|Socket set|12|1600|5|10800
46|Saltbox Craft|7701|LID|Spare lid|60|80
46|Saltbox Craft|7701|TIN|Tea caddy|100|215
47|Wren Freight|7801|PAL|Wood pallet|30|1400
48|Clearwave IT|7901|RTR|Edge router|5|8200
48|Clearwave IT|7902|SWT|Network switch|8|4200
50|Willow Forms|6201|ENV|Window envelope|950|40
51|Flint Equip|6301|VAC|Industrial vacuum|8|19000
52|Summit Boot Co|6401|BOOT|Waterproof boots|52|1700
53|East Bay Labels|6501|TAG|Barcode roll|73|310
54|Amber Forge|6601|KEY|Brass key|100|75
55|Coda Telecom|6701|SIM|Data plan|40|615
56|Anchor Supply|6801|CUP|Steel cup|100|185
57|Dawn Light|6901|SUN|Solar lantern|45|1630
58|Azure Plumbing|5101|PIP|Drain pipe|120|220
59|Rail Yard|5201|TRK|Track pad|65|650
60|Ember Kitchens|5301|WOK|Iron wok|34|950
61|Wave Studio|5401|POD|Podcast editing|50|1300
62|Fern Garden|5501|SOIL|Potting mix|20|280
63|Mosaic Arts|5601|EAS|Wooden easel|9|1680
64|Rook Care|5701|GEL|Hand cleanser|30|310
65|Hearth Craft|5801|CLY|Pottery clay|48|150
66|Vale Transit|5901|BUS|Shuttle trip|100|2500
67|Terra Mills|6001|OAT|Oat flour|55|90
"""


def orders():
    for line in BOOK.strip().splitlines():
        n, name, k, sku, item, q, p, *prior = line.split("|")
        yield [
            f"V{int(n):03}",
            name,
            "Suspended" if n == "32" else "Approved",
            "PO-" + k,
            "Closed" if n == "33" else "Open",
            "INR",
            sku,
            item,
            q,
            p,
            *(prior or ["0", "0"]),
        ]


def cash(x):
    return D(x).quantize(D(".01"), rounding=ROUND_HALF_UP)


def documents():
    book = {r[6]: r for r in orders()}
    docs = []

    def bill(code, no, q, title, hint, decision="APPROVED", **kw):
        i = len(docs) + 1
        v, name, _, po, _, cur, sku, desc, _, price, *_ = book[code]
        d = dict(
            code=code,
            v=v,
            name=name,
            number=no,
            date=f"2026-{10 + (i - 1) // 25:02}-{(i - 1) % 25 + 1:02}",
            po=po,
            currency=cur,
            sku=sku,
            desc=desc,
            qty=q,
            price=int(price),
            rate=18,
            extra="",
            decision=decision,
            title=title,
            hint=hint,
            mode="text",
            target=po,
        )
        d.update(kw)
        d.setdefault(
            "items",
            [(d["sku"], d["desc"], q, d["price"], d.get("amount", q * d["price"]))],
        )
        d.setdefault("net", sum(row[-1] for row in d["items"]))
        d.setdefault("tax", cash(D(d["net"]) * d["rate"] / 100))
        d.setdefault("total", cash(d["net"] + d["tax"]))
        docs.append(d)

    def hold(*args, **kw):
        bill(*args, decision="REVIEW", **kw)

    def implied(*args, **kw):
        hold(*args, po="", sku="?", **kw)

    def copy(n, title):
        ref = docs[n - 1]
        bill(
            ref["code"],
            ref["number"],
            ref["qty"],
            title,
            f"Run {n:02} first. Same supplier and business key; compare layouts.",
            decision="REJECTED",
            sku=ref["sku"],
            **{
                k: v
                for k, v in ref.items()
                if k
                not in (
                    "code",
                    "sku",
                    "number",
                    "qty",
                    "title",
                    "hint",
                    "decision",
                    "mode",
                )
            },
        )

    bill(
        "C6",
        "KF-840",
        6,
        "Closing delivery",
        "Four drums already received. Only six remain.",
    )
    implied(
        "G40",
        "OS-114",
        7,
        "Ambiguous delivery",
        "Two open glove orders have identical descriptions and prices.",
        target="",
    )
    bill(
        "VIS",
        "OS-125",
        5,
        "Implied order",
        "Only one open order fits the face shield.",
        po="",
        sku="?",
    )
    bill(
        "ARM",
        "DS-044",
        2,
        "Component bundle",
        "Allocate two arms and two mats separately.",
        sku="ARM+MAT",
        desc="Display mounting kit",
        price=3000,
        inc=True,
    )
    hold(
        "MAT",
        "DS-050",
        1,
        "Opaque kit",
        "Require component detail and a verified revision.",
        sku="?",
        desc="Office starter set",
        price=3000,
        extra="Replaces: DS-017",
    )
    copy(1, "Reissued bill")
    hold(
        "BOLT",
        "KT-709",
        20,
        "Price variance",
        "Quoted price exceeds the contract by 4.8 percent.",
        price=131,
    )
    bill(
        "BOLT",
        "KT-713",
        20,
        "Separate receipt",
        "New shipment billed at the contracted rate.",
    )
    bill(
        "PAD",
        "HP-193",
        12,
        "Flatbed scan",
        "Verify the original image and OCR evidence.",
        mode="scan",
    )
    hold(
        "MUG",
        "",
        4,
        "Incomplete header",
        "Check for the missing date, number and total.",
        date="",
        total="",
        omit=True,
        layout=True,
    )
    hold(
        "C6",
        "KF-854",
        1,
        "Exhausted balance",
        "01 uses the last six drums. Do not allocate again.",
    )
    for k, q in enumerate([6, 8, 4]):
        bill(
            "LIN",
            f"VT-{431 + k}",
            q,
            ["First delivery", "Second delivery", "Final delivery"][k],
            "Reconcile 12 to 14 against the 18 ordered units.",
            rate=5,
        )
    for k, q in enumerate([3, 1]):
        bill(
            "MIC",
            f"CA-90{k + 1}",
            q,
            "Staged delivery " + str(k + 1),
            "Two claims use all four units. Inspect the posting receipts.",
        )
    implied(
        "D1",
        "FL-084",
        2,
        "Transposed letters",
        "Compare RapidFuzz suggestions for the misspelling.",
        desc="Portabel SSD drive",
    )
    bill(
        "D9",
        "FL-163",
        1,
        "Headset dispatch",
        "An implied match among competing orders.",
        po="",
        sku="?",
    )
    implied(
        "JB",
        "MY-551",
        4,
        "Service paraphrase",
        "Locate the office cleaning service without a printed PO.",
        desc="Janitorial work for the workplace",
    )
    implied(
        "D1",
        "FL-288",
        3,
        "Portable storage",
        "Find a travel SSD by description.",
        desc="Pocket solid state data storage",
    )
    implied(
        "TR",
        "MY-563",
        2,
        "Records destruction",
        "Find the service for destroying confidential paper.",
        desc="Confidential paper destruction",
    )
    implied(
        "HAT",
        "OS-152",
        6,
        "Head protection",
        "Compare safety helmets with the other open orders.",
        desc="Construction site safety helmet",
    )
    bill(
        "CR",
        "MY-588",
        1,
        "Meeting facilities",
        "Several services have equal rates.",
        po="",
    )
    implied(
        "D2",
        "FL-325",
        1,
        "No related order",
        "A closest result is not proof of a sale.",
        desc="Acoustic grand piano",
        target="",
    )
    bill(
        "MAP",
        "CB-601",
        1,
        "Two lines",
        "Check both the stationery and reference book.",
        items=[
            ("MAP", "Road atlas", 1, 230, 230),
            ("PEN", "Graphite pencil", 5, 15, 75),
        ],
    )
    bill(
        "GD",
        "MY-612",
        2,
        "Recurring service",
        "Look for a unique service without a PO.",
        po="",
        sku="?",
    )
    hold(
        "POT",
        "MK-053",
        2,
        "Suspended vendor",
        "An open order cannot override supplier suspension.",
    )
    hold("SLV", "SA-413", 3, "Closed order", "Vendor is approved but order is closed.")
    bill(
        "WAX",
        "RI-621",
        6,
        "Inclusive tax",
        "Reconstruct the net from the tax-inclusive amount.",
        inc=True,
    )
    hold(
        "JAR",
        "OG-832",
        4,
        "Currency mismatch",
        "Confirm invoice currency and page labels.",
        currency="USD",
        layout=True,
    )
    bill(
        "CAP",
        "FL-651",
        9,
        "Component supply",
        "Check the item against the correct contract.",
    )
    bill(
        "LED",
        "FL-671",
        2,
        "Fixture installation",
        "Verify price, net and invoice tax.",
        rate=12,
    )
    bill("FRM", "FL-730", 3, "Metal goods", "Check the matching order and units.")
    bill(
        "SUB",
        "FL-653",
        5,
        "Software seats",
        "This is the fifth bill from the same supplier.",
    )
    hold(
        "RIM",
        "PP-081",
        7,
        "Wrong extension",
        "Recalculate quantity times price.",
        amount=1980,
    )
    bill(
        "TIL",
        "RS-462",
        9,
        "At tolerance",
        "Exactly two percent above the agreed rate.",
        price=357,
    )
    bill(
        "SIG",
        "CS-949",
        3,
        "Zero tax",
        "Compare gross and net on a zero-rated supply.",
        rate=0,
    )
    hold(
        "INK",
        "PW-543",
        2,
        "Tax discrepancy",
        "Tax and total do not agree with the rate.",
        tax=310,
        layout=True,
    )
    bill("FAN", "FL-698", 1, "Fit-out", "Check cumulative spend separately from tax.")
    bill("TIN", "SC-770", 30, "Packaging", "Check the quantity and discount deadline.")
    bill("PAL", "WF-433", 11, "Freight", "Check the agreed net for eleven pallets.")
    bill(
        "RTR",
        "CW-709",
        1,
        "Split allocation",
        "Reconcile each line to a different order.",
        po="PO-7901, PO-7902",
        target="PO-7901 PO-7902",
        items=[
            ("PO-7901", "RTR", "Edge router", 1, 8200, 8200),
            ("PO-7902", "SWT", "Network switch", 2, 4200, 8400),
        ],
    )
    hold(
        "ENV",
        "WF-376",
        25,
        "Defocus",
        "Compare the blurred reference and original page.",
        mode="blur",
        layout=True,
    )
    bill(
        "VAC",
        "FE-110",
        1,
        "Sideways scan",
        "Check detected orientation and order.",
        mode="tilt",
    )
    bill(
        "BOOT",
        "SB-415",
        3,
        "Faded carbon",
        "Compare the recovered line with the source.",
        mode="fade",
    )
    bill(
        "TAG",
        "EB-173",
        8,
        "Fax copy",
        "Look for compression around the invoice number.",
        mode="fax",
    )
    implied(
        "EAR",
        "OS-193",
        4,
        "Soft implied PO",
        "No order printed. Verify the uncertain source before matching.",
        mode="soft",
        layout=True,
        desc="Acoustic ear protection",
    )
    hold(
        "ARR",
        "FL-777",
        3,
        "High-value outlier",
        "Review the unusually large exposure against prior invoices.",
    )
    bill(
        "KIT2",
        "BT-409",
        4,
        "Prior usage",
        "Check the remaining quantity and net independently.",
    )
    hold(
        "C6",
        "KF-84O",
        1,
        "Lookalike number",
        "Compare the final letter with the earlier digit.",
    )
    for n in (3, 12, 25, 34):
        copy(n, "Reprint of " + str(n))
    for code, n, q, label in [
        ("PIP", "AP-53", 8, "Plumbing"),
        ("TRK", "RY-378", 13, "Rail spares"),
        ("PSU", "FL-332", 9, "Implied power supply"),
        ("POD", "WS-716", 3, "Studio services"),
        ("SOIL", "FG-369", 7, "Growing media"),
        ("OAT", "TM-451", 25, "Food supplies"),
    ]:
        bill(
            code,
            n,
            q,
            label,
            "Inspect the quantities and remaining open value.",
            po="" if code == "PSU" else book[code][3],
        )
    return docs


def fonts(path):
    """Freeze a neutral face for each OCR layout and vary the remaining typography."""
    pool = [
        p
        for style in ("400Regular", "700Bold", "400Regular_Italic")
        for p in sorted(path.glob("*/*_" + style + ".ttf"))
        if "Caveat" not in p.name and "Bebas" not in p.name
    ]
    for pos, name in [
        (0, "DMSans"),
        (2, "Lato"),
        (8, "Roboto"),
        (24, "Manrope"),
        (41, "Inter"),
        (43, "IBMPlexSans"),
        (44, "WorkSans"),
        (45, "Nunito"),
    ]:
        j = next(j for j, p in enumerate(pool) if p.stem == name + "_400Regular")
        pool[pos], pool[j] = pool[j], pool[pos]
    return pool[:60]


def render(i, d, font):
    from io import BytesIO

    import pymupdf
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    body = BytesIO()
    c = Canvas(body, pagesize=(595, 842), invariant=True, pageCompression=1)
    face = "Display" + str(i)
    pdfmetrics.registerFont(TTFont(face, str(font)))
    b = (i - 1) % 12
    style = (i - 1) // 12
    accent = (
        "#155653",
        "#883747",
        "#303963",
        "#385369",
        "#76532b",
        "#214e79",
        "#325840",
        "#502757",
        "#17324f",
        "#2a4454",
        "#56332d",
        "#235161",
    )[b]
    ink = "#182632"
    white = "#ffffff"
    pale = "#eaf0f3"
    left = 32 + (i % 4) * 3
    right = 595 - left
    width = right - left

    def rect(x, y, w, h, color):
        c.setFillColor(color)
        c.rect(x, 842 - y - h, w, h, fill=1, stroke=0)

    def t(x, y, value, sz=12, f=None, tone=ink, room=500, align="left"):
        val = str(value)
        fontname = f or "Helvetica"
        size = min(sz, sz * room / max(1, pdfmetrics.stringWidth(val, fontname, sz)))
        c.setFillColor(tone)
        c.setFont(fontname, size)
        {
            "left": c.drawString,
            "right": c.drawRightString,
            "center": c.drawCentredString,
        }[align](x, 842 - y, val)

    def mast():
        rect(0, 0, 595, 5, accent)
        t(
            left,
            810,
            "SYNTHETIC BILL     -     PROOFLINE     -     NOT PAYABLE",
            9,
            "Helvetica-Bold",
            accent,
        )
        t(right, 810, f"Sheet {c.getPageNumber()}", 9, "Helvetica", accent, 85, "right")

    mast()
    # Distinct stationeries: negative space, letterhead, marginal rail, stamp, centre and reverse.
    if b in (0, 6, 9):
        rect(0, 0, 595, 125, accent)
        t(left, 39, "SUPPLIER ACCOUNTS", 11, "Helvetica-Bold", white)
        t(left, 92, d["name"], 29, face, white, 327)
        t(right, 92, "INVOICE", 22, "Helvetica-Bold", white, 136, "right")
    elif b in (1, 8):
        t(297, 47, "INVOICE", 15, "Helvetica-Bold", accent, 280, "center")
        t(297, 93, d["name"], 32, face, ink, 427, "center")
        rect(195, 113, 205, 3, accent)
    elif b in (2, 7):
        rect(0, 0, 18, 842, accent)
        t(left, 51, "INVOICE", 29, face, accent)
        t(left, 97, d["name"], 20, "Helvetica-Bold")
        rect(right - 74, 42, 72, 6, accent)
        rect(right - 49, 55, 47, 4, accent)
    elif b in (3, 9):
        rect(0, 0, 595, 116, pale)
        rect(right - 131, 0, 131, 116, accent)
        t(left, 72, d["name"], 32, face, accent, 340)
        t(right - 65, 67, "INVOICE", 17, "Helvetica-Bold", white, 109, "center")
    elif b in (4, 11):
        rect(0, 0, 172, 125, accent)
        t(86, 75, "INVOICE", 24, face, white, 126, "center")
        t(right, 69, d["name"], 25, face, ink, width - 150, "right")
        t(right, 94, "Supply and distribution", 11, None, accent, 310, "right")
    else:
        rect(left - 10, 30, width + 20, 77, accent)
        t(left + 9, 80, d["name"], 25, face, white, 329)
        t(right - 4, 78, "INVOICE", 17, "Helvetica-Bold", white, 115, "right")
    if b not in (0, 6, 9):
        t(left, 146, "SUPPLIER", 10, "Helvetica-Bold", accent)
    if d.get("layout"):
        t(right, 146, "Remittance advice enclosed", 10, face, accent, 202, "right")
    metadata = [
        ("Vendor ID", d["v"]),
        ("Vendor", d["name"]),
        ("Invoice No", d["number"]),
        ("Invoice Date", d["date"]),
        ("PO", d["po"]),
        ("Currency", d["currency"]),
    ]
    # Vary the placement and grouping independently of the paper style.
    arrangement = [
        (0, 1, 2, 3, 4, 5),
        (2, 3, 4, 5, 0, 1),
        (4, 5, 0, 1, 2, 3),
        (1, 0, 2, 4, 3, 5),
        (3, 2, 1, 0, 5, 4),
    ][style]
    if style == 3 and i != 43 or i in (9, 46):
        arrangement = range(6)
    for j, k in enumerate(arrangement):
        key, val = metadata[k]
        if (d.get("omit") and not val) or (not val and key == "PO" and i % 2):
            continue
        x = left
        y = 179 + j * 21
        if style in (1, 2, 4) and d["mode"] == "text":
            x += (j // 3) * 260
            y = 194 + (j % 3) * 30
        t(
            x,
            y,
            f"{key}: {val}",
            12 if d["mode"] == "text" else 14,
            "Helvetica",
            ink,
            249 if x > left else 455,
        )
    if i == 10:
        c.showPage()
        mast()
        t(left, 78, "DELIVERY DETAILS", 23, face, accent)
    y = 320 + (i % 4) * 4 if i != 10 else 149
    cols = [
        "SKU",
        "Description",
        "Quantity",
        "Unit   price" if i == 46 else "Unit price",
        "Net",
    ]
    if len(d["items"][0]) == 6:
        cols.insert(0, "PO")
    if d.get("layout"):
        cols = [cols[j] for j in [1, 0, 3, 2, 4]]
    if b % 3 == 0 and i != 46:
        rect(left - 8, y - 21, width + 16, 32, accent)
    elif b % 3 == 1:
        rect(left, y - 20, width, 1, accent)
        rect(left, y + 10, width, 1, accent)
    else:
        rect(left - 5, y - 20, width + 10, 30, pale)
    t(
        left,
        y,
        "   /   ".join(cols),
        11,
        "Helvetica-Bold",
        white if b % 3 == 0 and i != 46 else accent,
        width,
    )
    for n, row in enumerate(d["items"]):
        if d.get("layout"):
            row = [row[j] for j in [1, 0, 3, 2, 4]]
        t(
            left,
            y + 42 + 29 * n,
            "Item: " + " | ".join(map(str, row)),
            13 if d["mode"] != "text" else 12,
            "Helvetica",
            ink,
            width,
        )
    rect(left, y + 112, width, 1, accent)
    if d["extra"]:
        t(left, y + 150, d["extra"], 11)
    if i not in (9, 43, 44, 45, 46, 47):
        t(left, 675, d["name"], 17, face, accent, 200)
        t(left, 704, "Order fulfilment  /  Receiving desk", 10)
        t(left, 725, "Estuary Operations, Bengaluru", 11)
    vals = (
        [f"Tax inclusive: {d['rate']}%"]
        if d.get("inc")
        else [
            f"Subtotal: {cash(d['net'])}",
            f"Tax rate: {d['rate']}%",
            f"Tax: {cash(d['tax'])}",
        ]
    )
    if d["total"] != "":
        vals.append("Total: " + str(d["total"]))
    anchor = left + width - 223
    if i % 2:
        rect(anchor - 10, 497, 238, len(vals) * 31 + 10, pale)
    else:
        rect(anchor, 494, 223, 2, accent)
    for j, v in enumerate(vals):
        t(anchor, 524 + j * 31, v, 15, "Helvetica-Bold", accent, 219)
    t(left, 762, "Terms: " + ("2/10 Net 30" if i % 3 else "Net 30"), 12)
    c.showPage()
    c.save()
    data = body.getvalue()
    if d["mode"] == "text":
        return data
    from PIL import Image, ImageFilter

    with pymupdf.open(stream=data, filetype="pdf") as source, pymupdf.open() as target:
        pix = source[0].get_pixmap(dpi=216, colorspace=pymupdf.csGRAY)
        im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        if i == 44:
            im = im.transpose(Image.Transpose.ROTATE_90).rotate(
                -1.2, resample=Image.Resampling.BICUBIC, fillcolor=255
            )
        if i == 45:
            im = im.point(lambda x: 70 + 0.72 * x)
        if i in (43, 47):
            im = im.filter(ImageFilter.GaussianBlur(3.8 if i == 43 else 1.8))
        bio = BytesIO()
        im.save(bio, "JPEG", quality=77 if i == 46 else 89)
        page = target.new_page(width=im.width / 3, height=im.height / 3)
        page.insert_image(page.rect, stream=bio.getvalue())
        return target.tobytes(no_new_id=True, deflate=True)


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)


def build(root):
    import os
    import re
    from hashlib import sha256
    from pathlib import Path

    from reportlab.pdfbase.ttfonts import TTFont

    ledger = [header, *orders()]
    write(root / "procurement.csv", ledger)
    w = Workbook()
    for row in ledger:
        w.active.append(row)
    w.save(root / "procurement.xlsx")
    lab = root / "lab"
    lab.mkdir(exist_ok=True)
    docs = documents()
    guide = [["file", "group", "title", "hint"]]
    manifest = [["file", "mode", "layout", "face", "sha256"]]
    truth = [
        "case decision orders vendor number date currency total items basis".split()
    ]
    faces = fonts(Path(os.environ["DOCK_FONTS"]))
    licenses = []
    assert len(faces) == len(docs) == 60
    for i, (d, font) in enumerate(zip(docs, faces, strict=True), 1):
        license = (font.parent / "OFL.txt").read_text()
        if license not in licenses:
            licenses.append(license)
        slug = re.sub("[^a-z0-9]+", "-", d["title"].lower())
        file = f"{i:02}-{slug}.pdf"
        if i > 16:
            group = next(
                label
                for stop, label in [
                    (26, "Order search"),
                    (33, "Supplier checks"),
                    (42, "Amounts and terms"),
                    (47, "Scans"),
                    (54, "Risk and revisions"),
                    (60, "Purchases"),
                ]
                if i <= stop
            )
            guide.append([file, group, d["title"], d["hint"]])
        raw = render(i, d, font)
        ((lab if i > 16 else root) / file).write_bytes(raw)
        manifest.append(
            [
                file,
                d["mode"],
                f"{(i - 1) % 12 + 1:02}-{(i - 1) // 12 + 1}",
                TTFont("dock", str(font)).face.name.decode(),
                sha256(raw).hexdigest(),
            ]
        )
        truth.append(gold_row(i, d))
    write(root / "guide.csv", guide)
    write(root / "faces.csv", manifest)
    write(root.parent / "comparison" / "dock" / "gold.csv", truth)
    (root / "FONTS.txt").write_text("\n\n".join(licenses))


def gold_row(i, d):
    items = " ".join(
        ":".join(
            map(
                str,
                (
                    [line[1], *line[3:], line[0]]
                    if len(line) == 6
                    else [line[0], *line[2:]]
                ),
            )
        )
        for line in d["items"]
    )
    return [
        f"D{i}",
        d["decision"],
        d["target"],
        d["v"],
        d["number"],
        d["date"],
        d["currency"],
        d["total"],
        items,
        d["hint"],
    ]
