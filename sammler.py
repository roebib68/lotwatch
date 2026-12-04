"""Risiko-Radar Sammler (Alatik), Stand 04.12.2026.

Holt Lebensmittel-Rückrufe, Warnungen, Risikobewertungen und Ausbrüche aus frei lizenzierten
Originalquellen und hängt neue oder geänderte Meldungen an daten/meldungen.csv an (nie löschen).

Aufruf:  python sammler.py [--tage 56]
Quellen und Lizenzen: quellen.csv. Schema: README.md.
Nur Standardbibliothek, damit es ohne Installation in GitHub Actions läuft.
"""
import argparse, csv, datetime as dt, hashlib, json, pathlib, re, sys, time
import urllib.parse, urllib.request
import xml.etree.ElementTree as ET

BASIS = pathlib.Path(__file__).resolve().parent
DATEI = BASIS / "daten" / "meldungen.csv"
PROTOKOLL = BASIS / "daten" / "lauf-protokoll.csv"
UA = {"User-Agent": "Alatik-Risiko-Radar/0.1 (+https://alatik.de; Lebensmittelsicherheit)"}
FELDER = ["id", "version", "vorgang_id", "status", "erfasst_am", "veroeffentlicht_am", "quelle", "quelle_typ",
          "quelle_url", "original_id", "land", "art", "produkt", "produktgruppe", "hersteller", "los", "mhd", "grund",
          "erreger_stoff", "rohstoff_bezug", "betroffene_regionen", "sprache", "original_titel", "quellenvermerk",
          "hinweis_korrektur"]
INHALT = ["veroeffentlicht_am", "quelle_url", "art", "produkt", "hersteller", "los", "mhd", "grund", "erreger_stoff",
          "original_titel"]  # Änderung in diesen Feldern = neue Version
ERLAUBTE_DOMAINS = ("rappel.conso.gouv.fr", "data.economie.gouv.fr", "alerts.food.gov.uk", "food.gov.uk",
                    "api.fda.gov", "fda.gov", "accessdata.fda.gov", "recalls-rappels.canada.ca", "bfr.bund.de",
                    "ecdc.europa.eu")

# ---------- Einordnung (eigene Kategorien, Schlüsselwörter DE/EN/FR) ----------
GRUND = [
    ("krankheitserreger", r"listeri|salmonell|e\.? ?coli|stec|ehec|botul|clostrid|norovir|hepatit|bacillus cereus|campylob|cronobacter|vibrio|yersin|staphyloc|moisissure|mould|mold|schimmel"),
    ("allergen", r"allerg|undeclared|non d[ée]clar|nicht deklar|sesam|sesame|peanut|arachide|erdnuss|gluten|lactose|milk protein|lait non|soja|soy|mustard|moutarde|senf|celery|c[ée]leri|sellerie|sulphite|sulfite|lupin|mollus|crustac|egg allergen"),
    ("fremdkoerper", r"foreign|corps [ée]tranger|fremdk|glass|verre|glas|metal|m[ée]tal|plastic|plastique|kunststoff|stone|pierre"),
    ("kontaminant", r"ethylen|[ée]thyl[èe]ne|aflatox|ochratox|mycotox|patulin|alcalo|alkaloid|tropane|dioxin|pcb|lead|plomb|blei|cadmium|mercur|arsen|histamin|acrylamid|3-mcpd|glycidyl"),
    ("rueckstand", r"pesticid|residue|r[ée]sidu|r[üu]ckstand|chlorpyrif|veterinary|antibiot"),
    ("gesundheitsschaedlich", r"unsafe|toxic|toxique|gesundheitssch|unapproved|non autoris|nicht zugelassen|ashwagandha|cbd|novel food"),
    ("kennzeichnung", r"label|[ée]tiquet|kennzeich|dlc|best before|date limite|misbrand"),
]
ERREGER = [("Listeria monocytogenes", r"listeri"), ("Salmonella", r"salmonell"), ("E. coli/STEC", r"e\.? ?coli|stec|ehec"),
           ("Clostridium botulinum", r"botul"), ("Norovirus", r"norovir"), ("Hepatitis A", r"hepatit"),
           ("Bacillus cereus", r"bacillus cereus"), ("Schimmel/Mykotoxin", r"moisissure|mould|mold|schimmel|aflatox|ochratox|mycotox"),
           ("Ethylenoxid", r"ethylen|[ée]thyl[èe]ne"), ("Glas", r"glass|verre|\bglas\b"), ("Metall", r"metal|m[ée]tal"),
           ("Kunststoff", r"plastic|plastique|kunststoff"), ("Sesam (nicht deklariert)", r"sesam"),
           ("Erdnuss (nicht deklariert)", r"peanut|arachide|erdnuss"), ("Milch (nicht deklariert)", r"\bmilk\b|\blait\b"),
           ("Gluten/Weizen (nicht deklariert)", r"gluten")]
ROHSTOFF = [("Mehl", r"flour|farine|\bmehl"), ("Getreide", r"\bwheat|\bbl[ée]\b|\bseigle|\brye\b|roggen|weizen|\boats?\b|\bavoine|\bhafer|\bcereal|\bc[ée]r[ée]ale"),
            ("Sesam", r"sesam"), ("Nüsse", r"\bnut|noix|noisette|hazelnut|almond|amande|mandel|pistach|cashew|peanut|arachide|erdnuss"),
            ("Mohn", r"poppy|pavot|\bmohn"), ("Gewürze", r"spice|[ée]pice|gew[üu]rz|pepper|poivre|paprika|curry|cumin|cinnamon|cannelle|zimt"),
            ("Saaten", r"\bseeds?\b|\bgraines?\b|\bchia\b|\bflax|\blin\b|sunflower|tournesol"), ("Ei", r"\begg|\b(o|œ)uf|\bei\b|eier"),
            ("Milch", r"\bmilk\b|\blait\b|\bmilch|cream|cr[èe]me|butter|beurre|cheese|fromage|k[äa]se"),
            ("Kakao/Schokolade", r"cocoa|cacao|chocolat|schokolad|kakao"), ("Zucker/Sirup", r"sugar|sucre|zucker|syrup|sirop|honey|miel|honig"),
            ("Backwaren", r"bread|\bpain\b|brot|bakery|boulanger|p[âa]tisserie|cake|g[âa]teau|biscuit|cookie|croissant|brioche")]
LEBENSMITTEL_ECDC = r"salmonell|listeri|e\.? ?coli|stec|botul|hepatitis a|norovir|food|foodborne|campylob|yersin|cronobacter"


def einordnen(text):
    t = text.lower()
    grund = next((g for g, rx in GRUND if re.search(rx, t)), "sonstiges")
    erreger = "|".join(n for n, rx in ERREGER if re.search(rx, t))
    roh = "|".join(n for n, rx in ROHSTOFF if re.search(rx, t))
    return grund, erreger, roh


def holen(url, versuche=3):
    for i in range(versuche):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except Exception as e:  # höflich: warten, dann erneut
            if i == versuche - 1:
                raise
            time.sleep(5 * (i + 1))


def kurz(s, n=120):
    s = re.sub(r"\s+", " ", (s or "")).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def datum(s):
    """ISO-Datum (JJJJ-MM-TT) aus verschiedenen Formaten."""
    s = (s or "").strip()
    for f in ("%Y-%m-%d", "%Y%m%d", "%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z"):
        try:
            return dt.datetime.strptime(s[:31] if "%a" in f else s[:10] if "-" in f else s[:8], f).date().isoformat()
        except ValueError:
            pass
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    return m.group(1) if m else ""


# ---------- Quellen ----------
def q_fr(seit):
    basis = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces/records"
    aus, offset = [], 0
    while True:
        q = {"where": f"date_publication >= '{seit}' and categorie_produit like 'alimentation'",
             "order_by": "date_publication", "limit": 100, "offset": offset}
        d = json.loads(holen(basis + "?" + urllib.parse.urlencode(q)))
        for r in d["results"]:
            ids = r.get("identification_produits") or []
            los = "|".join(sorted({p.split("$")[1] for p in ids if len(p.split("$")) > 1 and p.split("$")[1]}))
            mhd = "|".join(sorted({p.split("$")[3] for p in ids if len(p.split("$")) > 3 and p.split("$")[3]}))
            txt = " ".join(str(r.get(k) or "") for k in ("motif_rappel", "risques_encourus", "modeles_ou_references", "sous_categorie_produit"))
            g, e, roh = einordnen(txt)
            nr = r.get("numero_fiche") or ""
            aus.append(dict(quelle="fr_rappelconso", quelle_typ="behoerde", land="FR", art="rueckruf",
                            original_id=f"{nr}-v{r.get('numero_version') or 1}",
                            veroeffentlicht_am=datum(r.get("date_publication")),
                            quelle_url=r.get("lien_vers_la_fiche_rappel") or f"https://rappel.conso.gouv.fr/fiche-rappel/{urllib.parse.quote(nr)}",
                            produkt=kurz(r.get("modeles_ou_references"), 160), produktgruppe=r.get("sous_categorie_produit") or "",
                            hersteller=kurz(r.get("marque_produit"), 80), los=los, mhd=mhd, grund=g, erreger_stoff=e,
                            rohstoff_bezug=roh, betroffene_regionen="FR", sprache="fr",
                            original_titel=kurz(f"{r.get('marque_produit') or ''}: {r.get('modeles_ou_references') or ''} – {r.get('motif_rappel') or ''}"),
                            quellenvermerk="RappelConso (DGCCRF, Frankreich), Licence Ouverte 2.0, data.economie.gouv.fr, Daten geändert"))
        offset += 100
        if offset >= d.get("total_count", 0):
            return aus


def q_uk(seit):
    d = json.loads(holen(f"https://data.food.gov.uk/food-alerts/id?since={seit}&_limit=500"))
    aus = []
    for it in d.get("items", []):
        prob = " ".join(p.get("riskStatement", "") for p in it.get("problem", []) or [])
        titel = it.get("title", "")
        g, e, roh = einordnen(titel + " " + prob)
        typ = " ".join(it.get("type", []))
        art = "rueckruf" if "PRIN" in typ or "recall" in titel.lower() else ("warnung" if "AA" in typ or "FAFA" in typ else "warnung")
        prods = it.get("productDetails") or []
        produkt = "|".join(kurz(p.get("productName", ""), 80) for p in prods if p.get("productName")) or kurz(titel, 160)
        los = "|".join(sorted({b.get("batchCode", "") for p in prods for b in (p.get("batchDescription") or []) if isinstance(b, dict) and b.get("batchCode")}))
        aus.append(dict(quelle="uk_fsa", quelle_typ="behoerde", land="GB", art=art, original_id=it.get("notation", ""),
                        veroeffentlicht_am=datum(it.get("created")), quelle_url=it.get("alertURL", ""), produkt=produkt,
                        hersteller="", los=los, mhd="", grund=g, erreger_stoff=e, rohstoff_bezug=roh,
                        betroffene_regionen="GB", sprache="en", original_titel=kurz(titel),
                        quellenvermerk="Food Standards Agency, Open Government Licence v3.0, data.food.gov.uk, Daten geändert"))
    return aus


def q_us(seit):
    von = seit.replace("-", ""); bis = dt.date.today().strftime("%Y%m%d")
    aus, skip = [], 0
    while True:
        u = f"https://api.fda.gov/food/enforcement.json?search=report_date:[{von}+TO+{bis}]&limit=100&skip={skip}"
        d = json.loads(holen(u))
        for r in d["results"]:
            txt = (r.get("reason_for_recall", "") + " " + r.get("product_description", ""))
            g, e, roh = einordnen(txt)
            rn = r.get("recall_number", "")
            aus.append(dict(quelle="us_openfda", quelle_typ="behoerde", land="US", art="rueckruf", original_id=rn,
                            veroeffentlicht_am=datum(r.get("report_date")),
                            quelle_url="https://api.fda.gov/food/enforcement.json?search=recall_number:%22" + urllib.parse.quote(rn) + "%22",
                            produkt=kurz(r.get("product_description"), 160), hersteller=kurz(r.get("recalling_firm"), 80),
                            los=kurz(r.get("code_info"), 120), mhd="", grund=g, erreger_stoff=e, rohstoff_bezug=roh,
                            betroffene_regionen="US", sprache="en",
                            original_titel=kurz(f"{r.get('recalling_firm','')}: {r.get('reason_for_recall','')}"),
                            quellenvermerk="U.S. FDA openFDA Food Enforcement, CC0 1.0 (gemeinfrei)"))
        skip += 100
        if skip >= d["meta"]["results"]["total"]:
            return aus


def q_ca(seit):
    d = json.loads(holen("https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json"))
    aus = []
    for r in d:
        if (r.get("Organization") or "").strip().upper() != "CFIA":  # Lebensmittel = Canadian Food Inspection Agency
            continue
        tag = datum(r.get("Last updated"))
        if not tag or tag < seit:
            continue
        txt = f"{r.get('Title','')} {r.get('Issue','')} {r.get('Product','')}"
        g, e, roh = einordnen(txt)
        aus.append(dict(quelle="ca_recalls", quelle_typ="behoerde", land="CA", art="rueckruf", original_id=r.get("NID", ""),
                        veroeffentlicht_am=tag, quelle_url=r.get("URL", ""), produkt=kurz(r.get("Product") or r.get("Title"), 160),
                        hersteller="", los="", mhd="", grund=g, erreger_stoff=e, rohstoff_bezug=roh,
                        betroffene_regionen="CA", sprache="en", original_titel=kurz(r.get("Title")),
                        quellenvermerk="Government of Canada, Recalls and Safety Alerts, Open Government Licence – Canada; Datum = zuletzt aktualisiert"))
    return aus


def q_feed(url, quelle, land, art, vermerk, filter_rx=None, seit=""):
    root = ET.fromstring(holen(url))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    eintraege = []
    for e in root.findall(".//a:entry", ns):
        link = e.find("a:link", ns)
        eintraege.append(((e.findtext("a:title", "", ns)), link.get("href") if link is not None else "",
                          e.findtext("a:published", "", ns) or e.findtext("a:updated", "", ns), e.findtext("a:id", "", ns)))
    for i in root.findall(".//item"):
        eintraege.append((i.findtext("title", ""), i.findtext("link", ""), i.findtext("pubDate", ""), i.findtext("guid", "") or i.findtext("link", "")))
    aus = []
    for titel, link, tag, oid in eintraege:
        tag = datum(tag)
        if not tag or tag < seit:
            continue
        if filter_rx and not re.search(filter_rx, titel.lower()):
            continue
        g, e, roh = einordnen(titel)
        aus.append(dict(quelle=quelle, quelle_typ="behoerde", land=land, art=art, original_id=oid or link,
                        veroeffentlicht_am=tag, quelle_url=link, produkt=kurz(titel, 160), hersteller="", los="", mhd="",
                        grund=g, erreger_stoff=e, rohstoff_bezug=roh, betroffene_regionen=land,
                        sprache="de" if land == "DE" else "en", original_titel=kurz(titel), quellenvermerk=vermerk))
    return aus


QUELLEN = {
    "fr_rappelconso": q_fr, "uk_fsa": q_uk, "us_openfda": q_us, "ca_recalls": q_ca,
    "de_bfr": lambda s: q_feed("https://www.bfr.bund.de/feed.xml", "de_bfr", "DE", "risikobewertung",
                               "Bundesinstitut für Risikobewertung (BfR), CC BY 4.0, bfr.bund.de", seit=s),
    "eu_ecdc": lambda s: (q_feed("https://www.ecdc.europa.eu/en/taxonomy/term/1295/feed", "eu_ecdc", "EU", "ausbruch",
                                 "European Centre for Disease Prevention and Control (ECDC), CC BY 4.0", LEBENSMITTEL_ECDC, s)
                          + q_feed("https://www.ecdc.europa.eu/en/taxonomy/term/1307/feed", "eu_ecdc", "EU", "ausbruch",
                                   "European Centre for Disease Prevention and Control (ECDC), CC BY 4.0", LEBENSMITTEL_ECDC, s)),
}


# ---------- Speichern (nur anhängen) ----------
def sicher_url(u):
    p = urllib.parse.urlparse(u or "")
    return p.scheme == "https" and any(p.hostname == d or (p.hostname or "").endswith("." + d) for d in ERLAUBTE_DOMAINS)


def formel_schutz(v):
    v = str(v or "").replace("\r", " ").replace("\n", " ")
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tage", type=int, default=56); a = ap.parse_args()
    seit = (dt.date.today() - dt.timedelta(days=a.tage)).isoformat()
    jetzt = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    DATEI.parent.mkdir(exist_ok=True)
    bestand = {}
    if DATEI.exists():
        with DATEI.open(encoding="utf-8", newline="") as f:
            for z in csv.DictReader(f):
                bestand[z["id"]] = z  # letzte Version gewinnt
    neu, protokoll = [], []
    for name, fn in QUELLEN.items():
        try:
            treffer = fn(seit)
            status = "ok"
        except Exception as e:
            treffer, status = [], f"fehler: {type(e).__name__}: {str(e)[:120]}"
        n_neu = n_akt = n_verworfen = 0
        seen = set()
        for m in treffer:
            if not sicher_url(m["quelle_url"]):
                n_verworfen += 1; continue
            mid = hashlib.sha256((m["quelle"] + "\n" + m["original_id"]).encode()).hexdigest()[:16]
            if mid in seen:
                continue
            seen.add(mid)
            alt = bestand.get(mid)
            if alt and all(str(alt.get(k, "")) == formel_schutz(m.get(k, "")) for k in INHALT):
                continue
            z = {k: "" for k in FELDER}
            z.update({k: formel_schutz(v) for k, v in m.items()})
            z.update(id=mid, erfasst_am=jetzt, version=str(int(alt["version"]) + 1) if alt else "1",
                     vorgang_id=alt["vorgang_id"] if alt else mid, status="aktualisiert" if alt else "neu")
            neu.append(z); bestand[mid] = z
            n_akt += bool(alt); n_neu += not alt
        protokoll.append([jetzt, name, status, len(treffer), n_neu, n_akt, n_verworfen])
        print(f"{name:15} {status:6} gefunden {len(treffer):4}  neu {n_neu:4}  aktualisiert {n_akt:3}  verworfen {n_verworfen}")
    neu.sort(key=lambda z: (z["veroeffentlicht_am"], z["quelle"], z["id"]))
    kopf = not DATEI.exists()
    with DATEI.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FELDER, quoting=csv.QUOTE_ALL, lineterminator="\n")
        if kopf:
            w.writeheader()
        w.writerows(neu)
    pk = not PROTOKOLL.exists()
    with PROTOKOLL.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        if pk:
            w.writerow(["lauf_utc", "quelle", "status", "gefunden", "neu", "aktualisiert", "verworfen"])
        w.writerows(protokoll)
    print(f"geschrieben: {len(neu)} Zeilen → {DATEI}")
    return 1 if all(p[2] != "ok" for p in protokoll) else 0


if __name__ == "__main__":
    sys.exit(main())
