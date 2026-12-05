"""LotWatch Sammler (eine Marke von Alatik), Stand 05.12.2026.

Holt Lebensmittel-Rückrufe und Warnungen aus frei lizenzierten Originalquellen und hängt neue oder geänderte
Meldungen an daten/meldungen.csv an (nie löschen). Einordnung (Rohstoff / Frischware / Fertigprodukt, Grund, Stoff,
Rohstoff der Alatik-Datenbank) in einordnung.py; geprüfte Urteile in daten/pruefung.csv gehen vor.

Quellen: EU RASFF (CC BY 4.0), RappelConso FR (Licence Ouverte 2.0), UK FSA (OGL v3.0), U.S. FDA openFDA (CC0),
Kanada CFIA (OGL – Canada), dazu über quellen_eu.py NVWA NL (CC0), AESAN ES, FSAI IE (Weiterverwendung mit
Quellenangabe), GIS PL (CC BY-SA 4.0). Details: quellen.csv.
Aufruf:  python sammler.py [--tage 365]
Nur Standardbibliothek, damit es ohne Installation in GitHub Actions läuft.
"""
import argparse, csv, datetime as dt, hashlib, json, pathlib, re, sys, time
import urllib.parse, urllib.request

import einordnung
import quellen_eu

BASIS = pathlib.Path(__file__).resolve().parent
DATEI = BASIS / "daten" / "meldungen.csv"
PROTOKOLL = BASIS / "daten" / "lauf-protokoll.csv"
UA = {"User-Agent": "LotWatch/1.0 (+https://lotwatch.de; Lebensmittelsicherheit)"}
FELDER = ["id", "version", "vorgang_id", "status", "erfasst_am", "veroeffentlicht_am", "quelle", "quelle_typ", "quelle_url", "link",
          "original_id", "land", "meldeland", "ursprung", "art", "produkt", "produkt_de", "produktgruppe", "hersteller", "los", "mhd",
          "grund", "grund_text", "erreger_stoff", "typ", "rohstoff_id", "rohstoff_name", "ursache_rohstoff", "relevanz", "einordnung",
          "betroffene_regionen", "sprache", "original_titel", "quellenvermerk", "hinweis_korrektur"]
INHALT = ["veroeffentlicht_am", "link", "art", "produkt", "produkt_de", "hersteller", "los", "mhd", "grund_text", "grund",
          "erreger_stoff", "typ", "rohstoff_id", "ursache_rohstoff"]  # Änderung in diesen Feldern = neue Version
ERLAUBTE_DOMAINS = ("rappel.conso.gouv.fr", "data.economie.gouv.fr", "alerts.food.gov.uk", "food.gov.uk", "api.fda.gov",
                    "recalls-rappels.canada.ca", "api.datalake.sante.service.ec.europa.eu", "webgate.ec.europa.eu") + quellen_eu.ERLAUBTE_DOMAINS_EU


def holen(url, versuche=3):
    for i in range(versuche):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except Exception:
            if i == versuche - 1:
                raise
            time.sleep(5 * (i + 1))


def kurz(s, n=160):
    s = re.sub(r"\s+", " ", str(s or "").replace("¤", ", ")).strip(" ,;'-")
    s = re.sub(r"(, )+", ", ", s)
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def datum(s):
    s = (s or "").strip()
    for f in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return dt.datetime.strptime(s[:10] if "-" in f else s[:8], f).date().isoformat()
        except ValueError:
            pass
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    return m.group(1) if m else ""


def platzhalter(s):
    return not re.search(r"[A-Za-zÀ-ÿ0-9]{2,}", s or "")


def fr_identifikation(ids):
    """RappelConso identification_produits: GTIN$Charge(n)$Datumsart$von$bis → lesbare Zeilen, nichts weglassen."""
    zeilen = []
    for e in ids or []:
        t = (str(e).split("$") + ["", "", "", "", ""])[:5]
        teile = []
        if t[0].strip(): teile.append("GTIN/EAN " + t[0].strip())
        if t[1].strip(): teile.append("Charge: " + re.sub(r"\s{2,}", ", ", t[1].strip()))
        d = " – ".join(x for x in (t[3].strip(), t[4].strip()) if x)
        if t[2].strip() and t[2].strip() != "non concerné": teile.append(t[2].strip() + (": " + d if d else ""))
        elif d: teile.append("Datum: " + d)
        elif t[2].strip() == "non concerné": teile.append("Datum: nicht zutreffend (laut Quelle)")
        if teile: zeilen.append(" · ".join(teile))
    return " | ".join(zeilen)


def uk_chargen(prods):
    """FSA productDetails: Name, Packungsgröße und jede batchDescription mit allen Feldern."""
    zeilen = []
    for pr in prods or []:
        kopf = " · ".join(str(pr.get(k)) for k in ("productName", "packSize", "productCategory") if pr.get(k))
        for b in pr.get("batchDescription") or [{}]:
            if isinstance(b, dict):
                teile = [f"{k}: {v}" for k, v in b.items() if not k.startswith("@") and v]
                zeilen.append(" · ".join(x for x in (kopf, " · ".join(teile)) if x))
    return " | ".join(z for z in zeilen if z)


# ---------- Quellen ----------
def q_rasff(seit):
    """EU-Schnellwarnsystem RASFF über die amtliche iRASFF-API (CC BY 4.0). Doppelpunkte im Datum NICHT kodieren."""
    bis = dt.date.today().isoformat()
    url = ("https://api.datalake.sante.service.ec.europa.eu/rasff/irasff-general-info-view?format=json&api-version=v1.2"
           f"&NOTIF_DATE_FROM={seit}T00:00:00Z&NOTIF_DATE_TO={bis}T23:59:59Z")
    aus, seiten = [], 0
    while url and seiten < 300:
        d = json.loads(holen(url)); seiten += 1
        for r in d.get("value", []):
            if (r.get("NOTIFICATION_TYPE_DESC") or "").strip().lower() != "food":
                continue
            ref = r.get("NOTIFICATION_REFERENCE") or ""
            betreff = r.get("NOTIF_SUBJECT") or ""
            if "///" in betreff:
                betreff = betreff.split("///")[-1]
            befund = r.get("FINDING_NAME_CATEGORY") or ""
            klass = (r.get("NOTIFICATION_CLASSIFICAT_DESC") or "").lower()
            art = "grenzzurueckweisung" if "border" in klass else "warnung" if "alert" in klass else "information"
            produkt = kurz(r.get("PRODUCT_NAME"), 160)
            if "/" in produkt and len(produkt.split("/")[-1].strip()) > 3:
                produkt = kurz(produkt.split("/")[-1], 160)  # meist: Landessprache / Englisch
            aus.append(dict(quelle="eu_rasff", quelle_typ="behoerde", land="EU", meldeland=r.get("NOTIFYNG_COUNTRY_DESC") or "",
                            ursprung=kurz(r.get("ORIGIN_COUNTRY_DESC"), 120).replace(" *** ", "|"), art=art, original_id=ref,
                            veroeffentlicht_am=datum(r.get("NOTIF_DATE")),
                            quelle_url="https://api.datalake.sante.service.ec.europa.eu/rasff/irasff-general-info-view?format=json&api-version=v1.2&NOTIFICATION_REFERENCE=" + urllib.parse.quote(ref),
                            link=f"https://webgate.ec.europa.eu/rasff-window/screen/notification/{int(r.get('NOTIF_ID') or 0)}",
                            produkt=produkt, produktgruppe=r.get("PRODUCT_CATEGORY_DESC") or "", hersteller="", los="", mhd="",
                            grund_text=kurz(betreff + " – " + befund, 300), sprache="en",
                            betroffene_regionen=kurz(r.get("DISTRIBUTION_COUNTRY_DESC"), 300).replace(" *** ", "|"),
                            original_titel=kurz(betreff, 200), _kategorie=r.get("PRODUCT_CATEGORY_DESC") or "",
                            quellenvermerk="Europäische Kommission, RASFF (Schnellwarnsystem für Lebens- und Futtermittel), CC BY 4.0; gekürzt und eingeordnet von LotWatch"))
        url = d.get("nextLink") or ""
    return aus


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
            produkt = r.get("modeles_ou_references") or ""
            if platzhalter(produkt):
                produkt = r.get("libelle") or r.get("marque_produit") or ""
            gtext = " – ".join(x for x in (r.get("motif_rappel"), r.get("risques_encourus"), r.get("description_complementaire_risque")) if x)
            nr = r.get("numero_fiche") or ""
            aus.append(dict(quelle="fr_rappelconso", quelle_typ="behoerde", land="FR", meldeland="France", ursprung="", art="rueckruf",
                            original_id=f"{nr}-v{r.get('numero_version') or 1}", veroeffentlicht_am=datum(r.get("date_publication")),
                            quelle_url=r.get("lien_vers_la_fiche_rappel") or f"https://rappel.conso.gouv.fr/fiche-rappel/{urllib.parse.quote(nr)}",
                            link=r.get("lien_vers_la_fiche_rappel") or "", produkt=kurz(produkt, 160),
                            produktgruppe=r.get("sous_categorie_produit") or "", hersteller=kurz(r.get("marque_produit"), 80), los=los, mhd=mhd,
                            grund_text=kurz(gtext, 300), betroffene_regionen="FR", sprache="fr",
                            original_titel=kurz(f"{r.get('marque_produit') or ''}: {produkt} – {r.get('motif_rappel') or ''}", 200),
                            _kategorie=r.get("sous_categorie_produit") or "",
                            _details=dict(produkt_voll=" – ".join(dict.fromkeys(x.strip() for x in (r.get("marque_produit"), r.get("libelle"), produkt) if x and x.strip())),
                                          verpackung=r.get("conditionnements") or "", haendler=r.get("distributeurs") or "",
                                          regionen=r.get("zone_geographique_de_vente") or "", grund_voll=r.get("motif_rappel") or "",
                                          weitere=" ".join(x for x in (r.get("description_complementaire_risque"), r.get("informations_complementaires_publiques"), r.get("informations_complementaires")) if x),
                                          folgen=" ".join(x for x in (r.get("risques_encourus"), r.get("preconisations_sanitaires")) if x),
                                          empfehlung=" ".join(x for x in (r.get("conduites_a_tenir_par_le_consommateur"), r.get("modalites_de_compensation")) if x),
                                          charge_voll=fr_identifikation(r.get("identification_produits")),
                                          lagerung=r.get("temperature_conservation") or "", kennzeichen=r.get("marque_salubrite") or "",
                                          rueckrufart=r.get("nature_juridique_rappel") or "",
                                          dokumente=" ".join(x for x in (r.get("lien_vers_affichette_pdf"), r.get("lien_vers_la_liste_des_produits"), r.get("lien_vers_la_liste_des_distributeurs")) if x and x.startswith("https://rappel.conso.gouv.fr/")),
                                          kontakt=r.get("numero_contact") or "", zeitraum=" – ".join(x for x in (r.get("date_debut_commercialisation"), r.get("date_date_fin_commercialisation")) if x)),
                            quellenvermerk="RappelConso (DGCCRF, Frankreich), Licence Ouverte 2.0, data.economie.gouv.fr; gekürzt und eingeordnet von LotWatch"))
        offset += 100
        if offset >= d.get("total_count", 0) or offset >= 10000:
            return aus


def q_uk(seit):
    d = json.loads(holen(f"https://data.food.gov.uk/food-alerts/id?since={seit}&_limit=1000"))
    aus = []
    for it in d.get("items", []):
        prob = " ".join(p.get("riskStatement", "") for p in it.get("problem", []) or [])
        titel = it.get("title", "")
        typ = " ".join(it.get("type", []))
        art = "rueckruf" if "PRIN" in typ or "recall" in titel.lower() else "warnung"
        prods = it.get("productDetails") or []
        produkt = ", ".join(kurz(p.get("productName", ""), 80) for p in prods if p.get("productName")) or titel
        los = "|".join(sorted({b.get("batchCode", "") for p in prods for b in (p.get("batchDescription") or []) if isinstance(b, dict) and b.get("batchCode")}))
        aus.append(dict(quelle="uk_fsa", quelle_typ="behoerde", land="GB", meldeland="United Kingdom", ursprung="", art=art,
                        original_id=it.get("notation", ""), veroeffentlicht_am=datum(it.get("created")),
                        quelle_url=it.get("alertURL", ""), link=it.get("alertURL", ""), produkt=kurz(produkt, 160), produktgruppe="",
                        hersteller="", los=los, mhd="", grund_text=kurz(titel + " – " + prob, 300), betroffene_regionen="GB", sprache="en",
                        original_titel=kurz(titel, 200), _kategorie="",
                        _details=dict(produkt_voll=", ".join(p.get("productName", "") for p in prods if p.get("productName")),
                                      verpackung=", ".join(str(p.get("packSize", "")) for p in prods if p.get("packSize")),
                                      charge_voll=uk_chargen(prods), grund_voll=titel, folgen=prob, hersteller_voll=(it.get("reportingBusiness") or {}).get("commonName", "")),
                        quellenvermerk="Food Standards Agency, Open Government Licence v3.0, data.food.gov.uk; gekürzt und eingeordnet von LotWatch"))
    return aus


def q_us(seit):
    von = seit.replace("-", ""); bis = dt.date.today().strftime("%Y%m%d")
    aus, skip = [], 0
    while True:
        d = json.loads(holen(f"https://api.fda.gov/food/enforcement.json?search=report_date:[{von}+TO+{bis}]&limit=1000&skip={skip}"))
        for r in d["results"]:
            rn = r.get("recall_number", "")
            aus.append(dict(quelle="us_openfda", quelle_typ="behoerde", land="US", meldeland="USA", ursprung="", art="rueckruf",
                            original_id=rn, veroeffentlicht_am=datum(r.get("report_date")),
                            quelle_url="https://api.fda.gov/food/enforcement.json?search=recall_number:%22" + urllib.parse.quote(rn) + "%22",
                            link="",  # die FDA hat keine lesbare Einzelseite je Rückruf; Grund steht auf der Karte
                            produkt=kurz(r.get("product_description"), 160), produktgruppe="", hersteller=kurz(r.get("recalling_firm"), 80),
                            los=kurz(r.get("code_info"), 120), mhd="", grund_text=kurz(r.get("reason_for_recall"), 300),
                            betroffene_regionen="US", sprache="en",
                            original_titel=kurz(f"{r.get('recalling_firm', '')}: {r.get('reason_for_recall', '')}", 200), _kategorie="",
                            _details=dict(produkt_voll=r.get("product_description") or "", verpackung=r.get("product_quantity") or "",
                                          grund_voll=r.get("reason_for_recall") or "", regionen=r.get("distribution_pattern") or "",
                                          charge_voll=" ".join(x for x in (r.get("code_info"), r.get("more_code_info")) if x),
                                          kontakt=", ".join(x for x in (r.get("recalling_firm"), r.get("address_1"), r.get("city"), r.get("state"), r.get("country")) if x),
                                          weitere=f"Klasse {r.get('classification', '')}, {r.get('voluntary_mandated', '')}".strip(", ")),
                            quellenvermerk="U.S. FDA openFDA Food Enforcement Reports, CC0 1.0; gekürzt und eingeordnet von LotWatch"))
        skip += 1000
        if skip >= d["meta"]["results"]["total"] or skip >= 25000:
            return aus


def q_ca(seit):
    d = json.loads(holen("https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json"))
    aus = []
    for r in d:
        if (r.get("Organization") or "").strip().upper() != "CFIA":
            continue
        tag = datum(r.get("Last updated"))
        if not tag or tag < seit:
            continue
        aus.append(dict(quelle="ca_recalls", quelle_typ="behoerde", land="CA", meldeland="Canada", ursprung="", art="rueckruf",
                        original_id=r.get("NID", ""), veroeffentlicht_am=tag, quelle_url=r.get("URL", ""), link=r.get("URL", ""),
                        produkt=kurz(r.get("Product") or r.get("Title"), 160), produktgruppe="", hersteller="", los="", mhd="",
                        grund_text=kurz(f"{r.get('Issue', '')} – {r.get('Title', '')}", 300), betroffene_regionen="CA", sprache="en",
                        original_titel=kurz(r.get("Title"), 200), _kategorie="",
                        quellenvermerk="Government of Canada, Recalls and Safety Alerts, Open Government Licence – Canada; Datum = zuletzt aktualisiert"))
    return aus


QUELLEN = {"eu_rasff": q_rasff, "fr_rappelconso": q_fr, "uk_fsa": q_uk, "us_openfda": q_us, "ca_recalls": q_ca, **quellen_eu.QUELLEN_EU}


# ---------- Speichern (nur anhängen) ----------
def sicher_url(u):
    if not u:
        return True
    p = urllib.parse.urlparse(u)
    return p.scheme == "https" and any(p.hostname == d or (p.hostname or "").endswith("." + d) for d in ERLAUBTE_DOMAINS)


DETAILS = BASIS / "daten" / "details.csv"
DETAIL_FELDER = ["id", "produkt_voll", "verpackung", "haendler", "regionen", "zeitraum", "charge_voll", "hersteller_voll",
                 "grund_voll", "weitere", "folgen", "empfehlung", "kontakt",
                 "lagerung", "kennzeichen", "rueckrufart", "dokumente", "anfrage",
                 "produkt_de", "grund_de", "weitere_de", "folgen_de", "empfehlung_de", "verpackung_de", "lagerung_de"]  # *_de füllt uebersetzen.py


def details_lesen():
    if not DETAILS.exists():
        return {}
    with DETAILS.open(encoding="utf-8", newline="") as f:
        return {z["id"]: {k: v for k, v in z.items() if k != "id" and v} for z in csv.DictReader(f)}


def details_schreiben(details):
    """Ganze Datei neu schreiben (Details sind Zusatztext, keine Meldungshistorie); sortiert für kleine Git-Diffs."""
    tmp = DETAILS.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=DETAIL_FELDER, quoting=csv.QUOTE_ALL, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for i in sorted(details):
            w.writerow({"id": i, **details[i]})
    tmp.replace(DETAILS)


def formel_schutz(v):
    v = str(v or "").replace("\r", " ").replace("\n", " ")
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tage", type=int, default=365); ap.add_argument("--nur", default="")
    a = ap.parse_args()
    seit = (dt.date.today() - dt.timedelta(days=a.tage)).isoformat()
    jetzt = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    DATEI.parent.mkdir(exist_ok=True)
    bestand = {}
    if DATEI.exists():
        with DATEI.open(encoding="utf-8", newline="") as f:
            for z in csv.DictReader(f):
                bestand[z["id"]] = z
    # Länderquellen: schon gespeicherte Detailseiten nicht erneut abrufen (kurze tägliche Läufe, Nachholen in Schritten)
    quellen_eu.UEBERSPRINGEN.update(z["original_id"] for z in bestand.values() if z.get("quelle") in quellen_eu.QUELLEN_EU)
    neu, protokoll = [], []
    details = details_lesen()
    for name, fn in QUELLEN.items():
        if a.nur and name not in a.nur.split(","):
            continue
        try:
            treffer = fn(seit); status = "ok"
        except Exception as e:
            treffer, status = [], f"fehler: {type(e).__name__}: {str(e)[:120]}"
        n_neu = n_akt = n_verworfen = 0
        seen = set()
        for m in treffer:
            if not (sicher_url(m["quelle_url"]) and sicher_url(m["link"])):
                n_verworfen += 1; continue
            mid = hashlib.sha256((m["quelle"] + "\n" + m["original_id"]).encode()).hexdigest()[:16]
            if mid in seen:
                continue
            seen.add(mid)
            kat = m.pop("_kategorie", "")
            det = {k: formel_schutz(v.strip()[:4000] if k == "charge_voll" else kurz(v, 3000)) for k, v in (m.pop("_details", None) or {}).items() if v}
            det.setdefault("grund_voll", formel_schutz(m.get("grund_text", "")))
            details[mid] = {**{k: v for k, v in details.get(mid, {}).items() if k.endswith("_de") or k == "anfrage"}, **det}  # Übersetzung und Anfragevermerk behalten
            einordnung.einordnen(m, kat, m.get("grund_text", ""), mid)  # nie die Produktkategorie als Grund lesen
            m.setdefault("produkt_de", "")
            alt = bestand.get(mid)
            if alt and all(str(alt.get(k, "")) == formel_schutz(m.get(k, "")) for k in INHALT):
                continue
            z = {k: "" for k in FELDER}
            z.update({k: formel_schutz(v) for k, v in m.items() if k in FELDER})
            z.update(id=mid, erfasst_am=jetzt, version=str(int(alt["version"]) + 1) if alt else "1",
                     vorgang_id=alt["vorgang_id"] if alt else mid, status="aktualisiert" if alt else "neu")
            neu.append(z); bestand[mid] = z
            n_akt += bool(alt); n_neu += not alt
        protokoll.append([jetzt, name, status, len(treffer), n_neu, n_akt, n_verworfen])
        print(f"{name:15} {status:6} gefunden {len(treffer):5}  neu {n_neu:5}  aktualisiert {n_akt:4}  verworfen {n_verworfen}")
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
    details_schreiben(details)
    print(f"geschrieben: {len(neu)} Zeilen → {DATEI}; Details: {len(details)}")
    return 1 if protokoll and all(p[2] != "ok" for p in protokoll) else 0


if __name__ == "__main__":
    sys.exit(main())
