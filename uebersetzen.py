"""LotWatch – maschinelle Übersetzung ins Deutsche (Stand 05.12.2026).

Übersetzt Produktname, Grund, weitere Informationen, mögliche Folgen und Empfehlung jeder Meldung mit Argos Translate
(Open Source, MIT, läuft lokal im GitHub-Lauf, keine Daten an Dritte). Sprachen fr, nl, es, pl, en; Wege über Englisch.
Ergebnis: Spalten *_de in daten/details.csv. Bereits übersetzte Texte stehen im Speicher daten/uebersetzung-cache.csv
(Schlüssel = SHA-1 aus Sprache und Text), damit jeder Text nur einmal übersetzt wird.
Neueste Meldungen zuerst; Zeitbudget je Lauf (--minuten), der Rest folgt im nächsten Lauf.
Fachbegriffe (Erreger, Allergene) werden nach der Übersetzung über eine feste Liste vereinheitlicht.
Aufruf: python uebersetzen.py [--minuten 40]
"""
import argparse, csv, hashlib, pathlib, re, sys, time

BASIS = pathlib.Path(__file__).resolve().parent
MELD = BASIS / "daten" / "meldungen.csv"
DET = BASIS / "daten" / "details.csv"
CACHE = BASIS / "daten" / "uebersetzung-cache.csv"
SPRACHEN = ("fr", "nl", "es", "pl", "en")
FELDER = [("produkt", "produkt_de"), ("grund_voll", "grund_de"), ("weitere", "weitere_de"), ("folgen", "folgen_de"), ("empfehlung", "empfehlung_de"), ("verpackung", "verpackung_de"), ("lagerung", "lagerung_de")]
FEST = [(r"\bListerien?\b", "Listerien"), (r"\bSalmonellen?\b", "Salmonellen"), (r"\bnicht deklarierte?[nmrs]?\b", "nicht deklariert"),
        (r"\bErdnuss(e|en)?\b", "Erdnüsse"), (r"\bSchalentiere\b", "Krebstiere"),
        (r"\bÜberholprozess(es)?\b", "Sterilisationsverfahren"), (r"\bAppertisierung\b", "Sterilisation (Konservierung)")]


def fest(de):
    """Fachbegriffe vereinheitlichen; gilt auch für Texte aus dem Speicher (Liste kann wachsen)."""
    for rx, ers in FEST:
        de = re.sub(rx, ers, de)
    return de


def schluessel(sp, text):
    return hashlib.sha1((sp + "\n" + text).encode("utf-8")).hexdigest()


def cache_lesen():
    if not CACHE.exists():
        return {}
    with CACHE.open(encoding="utf-8", newline="") as f:
        return {z["k"]: z["de"] for z in csv.DictReader(f)}


def cache_schreiben(c):
    tmp = CACHE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writerow(["k", "de"])
        for k in sorted(c):
            w.writerow([k, c[k]])
    tmp.replace(CACHE)


def uebersetzer():
    import argostranslate.package, argostranslate.translate
    argostranslate.package.update_package_index()
    verf = argostranslate.package.get_available_packages()
    noetig = {(s, "en") for s in SPRACHEN if s != "en"} | {("en", "de")}
    da = {(p.from_code, p.to_code) for p in argostranslate.package.get_installed_packages()}
    for p in verf:
        if (p.from_code, p.to_code) in noetig - da:
            argostranslate.package.install_from_path(p.download())
    def tr(text, sp):
        t = text if sp == "en" else argostranslate.translate.translate(text, sp, "en")
        de = argostranslate.translate.translate(t, "en", "de")
        for rx, ers in FEST:
            de = re.sub(rx, ers, de)
        return de
    return tr


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--minuten", type=float, default=40); a = ap.parse_args()
    ende = time.time() + a.minuten * 60
    meld = {}
    with MELD.open(encoding="utf-8", newline="") as f:
        for z in csv.DictReader(f):
            if z["id"] not in meld or int(z["version"]) > int(meld[z["id"]]["version"]):
                meld[z["id"]] = z
    with DET.open(encoding="utf-8", newline="") as f:
        r = csv.DictReader(f); kopf = list(r.fieldnames); det = {z["id"]: z for z in r}
    for _, ziel in FELDER:
        if ziel not in kopf:
            kopf.append(ziel)
    cache = cache_lesen(); tr = None; neu = fertig = offen = 0
    reihenfolge = sorted(meld.values(), key=lambda m: m["veroeffentlicht_am"], reverse=True)
    for m in reihenfolge:
        sp = m.get("sprache", "")
        if sp not in SPRACHEN or m["id"] not in det:
            continue
        d = det[m["id"]]
        for quelle, ziel in FELDER:
            text = (m["produkt"] if quelle == "produkt" else d.get(quelle, "")).lstrip("'").strip()
            if not text:
                continue
            k = schluessel(sp, text)
            if k not in cache:
                if time.time() > ende:
                    offen += 1; continue
                if tr is None:
                    tr = uebersetzer()
                try:
                    cache[k] = tr(text, sp).replace("\n", " "); neu += 1
                except Exception as e:  # einzelner Text scheitert: überspringen, nächster Lauf versucht es erneut
                    print("Fehler:", type(e).__name__, str(e)[:120], file=sys.stderr); continue
                if neu % 200 == 0:
                    cache_schreiben(cache)
            de = fest(cache[k])
            d[ziel] = ("'" + de) if de[:1] in ("=", "+", "-", "@") else de
            fertig += 1
    cache_schreiben(cache)
    tmp = DET.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=kopf, quoting=csv.QUOTE_ALL, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for i in sorted(det):
            w.writerow(det[i])
    tmp.replace(DET)
    print(f"übersetzt neu: {neu}, Felder mit Übersetzung: {fertig}, offen (Zeitbudget): {offen}")


if __name__ == "__main__":
    main()
