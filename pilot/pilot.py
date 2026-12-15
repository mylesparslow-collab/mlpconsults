#!/usr/bin/env python3
"""MLP postcard pilot: state license list -> 200 prospects -> preview sites -> postcards.

  python3 pilot/pilot.py select  <cslb file .xls/.xlsx/.csv>   # writes pilot/data/prospects.csv
  python3 pilot/pilot.py build   [--limit N] [--zone]            # writes pilot/out/
  python3 pilot/pilot.py sample                                  # select + build from the fictional sample

Outputs (pilot/out, never committed):
  site/<token>/index.html   one preview per prospect (deploy site/ as its own Cloudflare Pages project)
  cards/<token>.pdf         2-page postcard, front + back, 6.25x4.25in with bleed
  all_cards.pdf             every card in one file, for a mail house that takes a single PDF
  mailing.csv               name, address, token, preview URL, cell: the upload for the mail service
  tracking.csv              one row per prospect to fill in: scanned / replied / paid
"""
import csv, hashlib, json, random, re, sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text())
DATA, OUT = ROOT / "data", ROOT / "out"

PALETTES = [  # chosen per business so the 200 previews don't all look alike
    dict(bg="#f4efe6", ink="#1c1a17", acc="#d4471f", cool="#2f6b6f", soft="#e9e1d3"),
    dict(bg="#eef2f0", ink="#12201f", acc="#0d6b66", cool="#e08a2c", soft="#dde6e2"),
    dict(bg="#f5f0ea", ink="#231b15", acc="#a8432a", cool="#3b4f73", soft="#ebe2d7"),
    dict(bg="#f1f1ec", ink="#191b1f", acc="#2554c7", cool="#c9562e", soft="#e3e4dc"),
]

# CSLB exports have used slightly different headers over the years; match loosely.
COLS = {
    "license": ["licenseno", "licensenumber", "license"],
    "name": ["businessname", "fullbusinessname", "name"],
    "addr": ["mailingaddress", "address", "streetaddress"],
    "city": ["city"], "state": ["state"], "zip": ["zipcode", "zip"],
    "county": ["county"], "phone": ["businessphone", "phone", "telephone"],
    "issue": ["issuedate", "originalissuedate"],
    "status": ["primarystatus", "licensestatus", "status"],
    "classes": ["classifications", "classification"],
    "wc": ["workerscompcoveragetype", "workerscompensation", "wccoveragetype"],
}

SMALL = {"and", "of", "the", "for", "a"}
KEEP_UPPER = {"HVAC", "AC", "A/C", "LLC", "USA", "OC", "II", "III", "LP"}


def norm(h):
    return re.sub(r"[^a-z]", "", str(h).lower())


def read_rows(path):
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    import pandas as pd  # .xls needs xlrd, .xlsx needs openpyxl
    return pd.read_excel(path, dtype=str).fillna("").to_dict("records")


def pick(row, key):
    keys = {norm(k): k for k in row}
    for cand in COLS[key]:
        for nk, k in keys.items():
            if nk.startswith(cand):
                return str(row[k] or "").strip()
    return ""


def title(s):
    words = re.split(r"(\s+)", s.strip())
    out = []
    for i, w in enumerate(words):
        if w.isspace() or not w:
            out.append(w); continue
        u = w.upper().strip(".,")
        if u in KEEP_UPPER: out.append(w.upper())
        elif u == "INC": out.append("Inc" + ("." if w.endswith(".") else ""))
        elif i and w.lower() in SMALL: out.append(w.lower())
        elif w.lower() == "&": out.append("&")
        else: out.append(w[:1].upper() + w[1:].lower())
    return "".join(out)


def fmt_phone(raw):
    d = re.sub(r"\D", "", raw)[-10:]
    if len(d) != 10: return "", ""
    return f"({d[:3]}) {d[3:6]}-{d[6:]}", "+1" + d


def token_for(lic):
    # stable, unguessable enough for a private preview link; same license -> same token
    return hashlib.sha256(f"mlp-pilot:{lic}".encode()).hexdigest()[:7]


def select(src):
    rows, seen, kept, why = read_rows(src), set(), [], {}
    want_class = CFG["license_class"].replace("-", "").upper()
    excl_names = [n.lower() for n in CFG["exclude_name_contains"]]
    for r in rows:
        lic, name = pick(r, "license"), pick(r, "name")
        def drop(reason):
            why[reason] = why.get(reason, 0) + 1
        if not lic or not name: drop("missing license or name"); continue
        if lic in seen or lic in CFG["exclude_license_numbers"]: drop("duplicate or excluded"); continue
        status = pick(r, "status").upper()
        if status and status not in ("CLEAR", "ACTIVE"): drop("license not active"); continue
        if want_class not in pick(r, "classes").replace("-", "").upper(): drop("not C-20"); continue
        county = pick(r, "county").upper()
        if county and CFG["county"] and county != CFG["county"]: drop("other county"); continue
        if any(n in name.lower() for n in excl_names): drop("on exclude list"); continue
        if not (pick(r, "addr") and pick(r, "zip")): drop("no mailing address"); continue
        seen.add(lic)
        wc = pick(r, "wc").lower()
        cell = "A" if "exempt" in wc else "B"
        kept.append(dict(cell=cell, license=lic, raw_name=name, addr=pick(r, "addr"), city=pick(r, "city"),
                         state=pick(r, "state") or "CA", zip=pick(r, "zip"), phone_raw=pick(r, "phone"),
                         issue=pick(r, "issue")))
    rnd = random.Random(CFG["seed"])
    chosen = []
    for cell, spec in CFG["cells"].items():
        pool = [k for k in kept if k["cell"] == cell]
        rnd.shuffle(pool)
        chosen += pool[: spec["count"]]
        print(f"cell {cell} ({spec['label']}): {len(pool)} eligible, {min(len(pool), spec['count'])} chosen")
    DATA.mkdir(exist_ok=True)
    out = DATA / "prospects.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(chosen[0].keys()) if chosen else ["cell"])
        w.writeheader(); w.writerows(chosen)
    print(f"read {len(rows)} rows; dropped: {why or 'none'}")
    print(f"wrote {len(chosen)} prospects to {out.relative_to(ROOT.parent)}")
    return out


def enrich(r):
    p = dict(r)
    p["name"] = title(r["raw_name"])
    p["city"] = title(r["city"])
    p["phone"], p["phone_e164"] = fmt_phone(r["phone_raw"])
    p["token"] = token_for(r["license"])
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", r.get("issue", ""))
    p["since"] = m.group(3) if m else ""
    p["issue_date"] = date(int(m.group(3)), int(m.group(1)), int(m.group(2))).strftime("%B %-d, %Y") if m else ""
    base = CFG["preview_base_url"].rstrip("/")
    p["preview_url"] = f"{base}/{p['token']}/?c={r['cell']}"
    p["short_url"] = f"{base.split('//')[-1]}/{p['token']}"
    link = CFG["stripe_payment_link"]
    p["claim_url"] = f"{link}?client_reference_id={p['token']}" if link.startswith("http") else "#offer"
    p["pal"] = PALETTES[int(p["token"], 16) % len(PALETTES)]
    return p


def build(limit=None, zone=False):
    import qrcode
    from jinja2 import Environment, FileSystemLoader
    from playwright.sync_api import sync_playwright

    src = DATA / "prospects.csv"
    rows = list(csv.DictReader(open(src)))[: limit or None]
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    env.filters["urlencode"] = lambda s: quote(str(s))
    site, cards, shots, qrs = OUT / "site", OUT / "cards", OUT / "shots", OUT / "qr"
    for d in (site, cards, shots, qrs): d.mkdir(parents=True, exist_ok=True)

    # site-level files for the preview project
    fonts = site / "assets" / "fonts"; fonts.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "assets" / "fonts").glob("*.woff2"): (fonts / f.name).write_bytes(f.read_bytes())
    (site / "_headers").write_text("/*\n  X-Robots-Tag: noindex, nofollow, noarchive\n  Referrer-Policy: no-referrer\n")
    (site / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (site / "index.html").write_text('<!doctype html><meta name="robots" content="noindex"><meta http-equiv="refresh" content="0;url=https://mlpconsults.com/">')

    people = [enrich(r) for r in rows]
    tpl, card_tpl = env.get_template("preview.html.j2"), env.get_template("postcard.html.j2")
    for p in people:
        d = site / p["token"]; d.mkdir(exist_ok=True)
        (d / "index.html").write_text(tpl.render(p=p, pal=p["pal"], cfg=CFG))
        img = qrcode.make(p["preview_url"], box_size=12, border=1, error_correction=qrcode.constants.ERROR_CORRECT_M)
        img.save(qrs / f"{p['token']}.png")

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        phone = b.new_page(viewport={"width": 390, "height": 735}, device_scale_factor=2)
        for p in people:  # phone screenshot of each preview for the card front
            phone.goto((site / p["token"] / "index.html").as_uri())
            phone.add_style_tag(content=".prop{display:none}")  # the card shows the site itself
            phone.evaluate("document.fonts.ready")
            phone.screenshot(path=str(shots / f"{p['token']}.png"))
        pdf = b.new_page()
        merged = []
        for p in people:
            html = card_tpl.render(p=p, pal=p["pal"], cfg=CFG, show_zone=zone,
                                   shot=(shots / f"{p['token']}.png").as_uri(), qr=(qrs / f"{p['token']}.png").as_uri(),
                                   font_dir=(ROOT / "assets" / "fonts").as_uri())
            tmp = OUT / "_card.html"; tmp.write_text(html)
            pdf.goto(tmp.as_uri()); pdf.evaluate("document.fonts.ready")
            out = cards / f"{p['token']}.pdf"
            pdf.pdf(path=str(out), width="6.25in", height="4.25in", print_background=True)
            merged.append(out)
        b.close()
    (OUT / "_card.html").unlink(missing_ok=True)

    try:
        from pypdf import PdfWriter
        w = PdfWriter()
        for f in merged: w.append(str(f))
        w.write(str(OUT / "all_cards.pdf"))
    except ImportError:
        print("(pypdf not installed: skipped all_cards.pdf; per-card PDFs are in cards/)")

    with open(OUT / "mailing.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["token", "cell", "business", "address", "city", "state", "zip", "preview_url", "card_pdf"])
        for p in people:
            w.writerow([p["token"], p["cell"], p["name"], p["addr"], p["city"], p["state"], p["zip"], p["preview_url"], f"cards/{p['token']}.pdf"])
    with open(OUT / "tracking.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["token", "cell", "business", "license", "phone", "mailed_on", "scanned", "replied", "paid", "removed", "notes"])
        for p in people:
            w.writerow([p["token"], p["cell"], p["name"], p["license"], p["phone"], "", "", "", "", "", ""])
    print(f"built {len(people)} previews and postcards in {OUT.relative_to(ROOT.parent)}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "select" and len(sys.argv) > 2: select(sys.argv[2])
    elif cmd == "build":
        lim = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
        build(lim, zone="--zone" in sys.argv)
    elif cmd == "sample":
        select(ROOT / "sample" / "cslb_sample.csv"); build(zone="--zone" in sys.argv)
    else: print(__doc__)
