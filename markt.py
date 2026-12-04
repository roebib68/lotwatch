"""LotWatch Marktlage (Stand 05.12.2026): Rohstoffpreise aus dem Agri-food Data Portal der Europäischen Kommission.

Schreibt daten/markt.csv (komplett neu bei jedem Lauf, die Quelle liefert die Historie selbst).
Quelle: https://agridata.ec.europa.eu – Wiederverwendung nach dem Rechtshinweis der Kommission (CC BY 4.0),
Quellenangabe und Hinweis auf Änderungen. Nur Standardbibliothek.
Aufruf:  python markt.py [--tage 400]
"""
import argparse, csv, datetime as dt, json, pathlib, re, statistics, sys, time, urllib.request

BASIS = pathlib.Path(__file__).resolve().parent
DATEI = BASIS / "daten" / "markt.csv"
API = "https://ec.europa.eu/agrifood/api/"
UA = {"User-Agent": "LotWatch/1.0 (+https://lotwatch.de; Marktlage)"}

# serie: (Endpunkt, Filter auf Produkt, deutscher Name, Gruppe, Faktor auf €/t, Land-Filter, Rohstoff-ID)
SERIEN = {
    "brotweizen": ("cereal/prices", {"productName": "Milling wheat"}, "Brotweizen (Deutschland, ab Silo)", "Getreide", 1, "DE", "MEHL-001"),
    "brotroggen": ("cereal/prices", {"productName": "Milling rye"}, "Brotroggen (Deutschland, ab Silo)", "Getreide", 1, "DE", "MEHL-004"),
    "futterweizen": ("cereal/prices", {"productName": "Feed wheat"}, "Futterweizen (Deutschland, ab Silo)", "Getreide", 1, "DE", ""),
    "weizenkleie": ("cereal/prices", {"productName": "Wheat bran"}, "Weizenkleie (Deutschland)", "Getreide", 1, "DE", "FASER-014"),
    "butter": ("dairy/prices", {"product": "BUTTER"}, "Butter (Deutschland)", "Milch", 10, "DE", "FETT-001"),
    "magermilchpulver": ("dairy/prices", {"product": "SMP"}, "Magermilchpulver (Deutschland)", "Milch", 10, "DE", "MILCH-004"),
    "vollmilchpulver": ("dairy/prices", {"product": "WMP"}, "Vollmilchpulver (Deutschland)", "Milch", 10, "DE", "MILCH-003"),
    "rohmilch": ("rawMilk/prices", {"product": "Raw milk"}, "Rohmilch (Deutschland, Erzeugerpreis)", "Milch", 10, "DE", "MILCH-001"),
    "raps": ("oilseeds/prices", {"product": "Rapeseed"}, "Raps (Deutschland)", "Öle und Saaten", 1, "DE", ""),
    "sonnenblumenkerne": ("oilseeds/prices", {"product": "Sunflower seed"}, "Sonnenblumensaat (Deutschland)", "Öle und Saaten", 1, "DE", "SAAT-001"),
    "sojaoel": ("oilseeds/prices", {"product": "Crude soya bean oil"}, "Sojaöl, roh (Deutschland)", "Öle und Saaten", 1, "DE", "FETT-007"),
    "zucker": ("sugar/prices", {"sugarRegion": "EU Average"}, "Weißzucker (EU-Durchschnitt)", "Zucker", 1, "", "ZUCK-001"),
}
FELDER = ["serie", "name", "gruppe", "rohstoff_id", "datum", "wert_eur_t", "anzahl_maerkte", "quelle_url", "abgerufen"]


def holen(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return json.loads(r.read())
        except Exception:
            if i == 2:
                raise
            time.sleep(5 * (i + 1))


def zahl(s):
    s = re.sub(r"[^\d,.\-]", "", str(s or ""))
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    return float(s) if s not in ("", "-", ".") else None


def datum(d):
    """Enddatum der Woche/des Monats; Zucker hat nur ym = JJJJ/MM."""
    if d.get("endDate"):
        return dt.datetime.strptime(d["endDate"], "%d/%m/%Y").date()
    if d.get("ym"):
        j, m = map(int, d["ym"].split("/"))
        return (dt.date(j, m, 28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tage", type=int, default=400); a = ap.parse_args()
    bis = dt.date.today(); von = bis - dt.timedelta(days=a.tage)
    f = lambda d: d.strftime("%d/%m/%Y")
    cache, zeilen, jetzt = {}, [], dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fehler = 0
    for serie, (end, filt, name, gruppe, faktor, land, rid) in SERIEN.items():
        url = f"{API}{end}?beginDate={f(von)}&endDate={f(bis)}" + (f"&memberStateCodes={land}" if land else "")
        try:
            if url not in cache:
                cache[url] = holen(url)
            daten = cache[url]
        except Exception as e:
            print(f"{serie:18} FEHLER {type(e).__name__}: {str(e)[:80]}"); fehler += 1; continue
        woche = {}
        for d in daten:
            if any(str(d.get(k, "")).strip() != v for k, v in filt.items()):
                continue
            if serie == "zucker" and d.get("contractType") != "Monthly data":
                continue
            w, t = zahl(d.get("price")), datum(d)
            if w is None or t is None or w <= 0 or t < von:  # Zucker-Endpunkt ignoriert beginDate
                continue
            woche.setdefault(t, []).append(w * faktor)
        for t in sorted(woche):
            werte = woche[t]  # mehrere Marktorte (Mannheim, Hamburg …) → Median
            zeilen.append(dict(serie=serie, name=name, gruppe=gruppe, rohstoff_id=rid, datum=t.isoformat(),
                               wert_eur_t=f"{statistics.median(werte):.2f}", anzahl_maerkte=len(werte), quelle_url=url, abgerufen=jetzt))
        print(f"{serie:18} {len(woche):4} Zeitpunkte, letzter {max(woche).isoformat() if woche else '–'}")
    if not zeilen:
        print("keine Daten – Datei bleibt unverändert"); return 1
    DATEI.parent.mkdir(exist_ok=True)
    with DATEI.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FELDER, quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writeheader(); w.writerows(zeilen)
    print(f"geschrieben: {len(zeilen)} Zeilen → {DATEI}")
    return 1 if fehler == len(SERIEN) else 0


if __name__ == "__main__":
    sys.exit(main())
