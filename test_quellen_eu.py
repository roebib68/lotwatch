"""Test für quellen_eu.py (LotWatch).

Ruft jede Abholfunktion mit seit = heute − 365 Tage auf und gibt je Quelle aus: Anzahl, ältestes und neuestes
Datum, Füllgrad der Felder, 5 Beispiele (Datum | Produkt | Grund gekürzt | Link) und die Laufzeit.
Danach Stichprobe: 3 Einträge je Quelle werden gegen den Text der Detailseite geprüft (Datum, Produkt, Los).

Aufruf:
  python test_quellen_eu.py                    alle vier Quellen (dauert rund 10 Minuten, 1 Abruf pro Sekunde)
  python test_quellen_eu.py pl_gis es_aesan    nur einzelne Quellen
  python test_quellen_eu.py --tage 30 nl_nvwa  kürzerer Zeitraum
  python test_quellen_eu.py --json PFAD ...    Ergebnis zusätzlich als JSON speichern (z. B. zum Auszählen der Grund-Wörter)
"""
import argparse, datetime as dt, json, random, re, sys, time

import quellen_eu

PFLICHT = ["quelle", "quelle_typ", "land", "meldeland", "ursprung", "art", "original_id", "veroeffentlicht_am", "quelle_url", "link",
           "produkt", "produktgruppe", "hersteller", "los", "mhd", "grund_text", "betroffene_regionen", "sprache", "original_titel",
           "_kategorie", "quellenvermerk"]
LAENGEN = {"produkt": 160, "grund_text": 300, "original_titel": 200}


def flach(s):
    return re.sub(r"[^0-9a-zà-ÿąćęłńóśźż]+", "", str(s).lower())


def format_pruefen(name, liste):
    """Formfehler zählen: fehlende Schlüssel, falsches Datum, zu lange Felder, kein https, doppelte original_id."""
    fehler, ids = [], set()
    for e in liste:
        fehlt = [k for k in PFLICHT if k not in e]
        if fehlt:
            fehler.append(f"Schlüssel fehlen {fehlt}: {e.get('original_id')}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", e.get("veroeffentlicht_am", "")):
            fehler.append(f"Datum ungültig: {e.get('original_id')}")
        for k, n in LAENGEN.items():
            if len(e.get(k, "")) > n:
                fehler.append(f"{k} länger als {n}: {e.get('original_id')}")
        if not e.get("link", "").startswith("https://") or e.get("link") != e.get("quelle_url"):
            fehler.append(f"Link nicht https oder ungleich quelle_url: {e.get('original_id')}")
        if e.get("quelle") != name or e.get("art") not in ("rueckruf", "warnung") or not e.get("original_id"):
            fehler.append(f"quelle/art/original_id falsch: {e.get('original_id')}")
        if e.get("original_id") in ids:
            fehler.append(f"original_id doppelt: {e.get('original_id')}")
        ids.add(e.get("original_id"))
    return fehler


def stichprobe(liste, n=3):
    """n zufällige Einträge erneut von der Detailseite holen und prüfen, ob Datum, Produkt und Los dort wirklich stehen."""
    random.seed(20261204)
    for e in random.sample(liste, min(n, len(liste))):
        seite = quellen_eu._text(quellen_eu._holen(e["link"]))
        j, m, t = e["veroeffentlicht_am"].split("-")
        monat_en = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"][int(m) - 1]
        datum_ok = any(x in seite.lower() for x in (f"{t}/{m}/{j}", f"{t}.{m}.{j}", f"{t}-{m}-{j}", f"{int(t)} {monat_en} {j}", f"{t} {monat_en} {j}"))
        if e["quelle"] == "nl_nvwa":  # NVWA: Datum steht zusätzlich im Pfad
            datum_ok = datum_ok and f"/{j}/{m}/{t}/" in e["link"]
        seite_flach = flach(seite)
        produkt_stueck = flach(e["produkt"].rstrip("…").split(",")[0].split(": ")[-1])[:25]
        los_stueck = flach(e["los"].rstrip("…").split("|")[0].split(",")[0].split(";")[0])[:12]
        grund_stueck = flach(e["grund_text"].rstrip("…")[-60:])[-30:]
        print(f"  Stichprobe {e['veroeffentlicht_am']} {e['link']}")
        print(f"     Datum auf Seite: {'ja' if datum_ok else 'NEIN'} | Produkt auf Seite: {'ja' if produkt_stueck and produkt_stueck in seite_flach else 'NEIN'}"
              f" | Los auf Seite: {'ja' if los_stueck and los_stueck in seite_flach else ('kein Los erfasst' if not los_stueck else 'NEIN')}"
              f" | Grund-Ende auf Seite: {'ja' if grund_stueck in seite_flach else 'NEIN'}")
        print(f"     produkt={e['produkt']!r}\n     hersteller={e['hersteller']!r} los={e['los']!r} mhd={e['mhd']!r} art={e['art']} ursprung={e['ursprung']!r}\n     grund_text={e['grund_text']!r}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("quellen", nargs="*", help="nl_nvwa es_aesan ie_fsai pl_gis (leer = alle)")
    ap.add_argument("--tage", type=int, default=365)
    ap.add_argument("--json", default="", help="Ergebnis zusätzlich in diese Datei schreiben")
    ap.add_argument("--ohne-stichprobe", action="store_true")
    a = ap.parse_args()
    seit = (dt.date.today() - dt.timedelta(days=a.tage)).isoformat()
    alles, schlecht = {}, 0
    for name, fn in quellen_eu.QUELLEN_EU.items():
        if a.quellen and name not in a.quellen:
            continue
        print(f"\n===== {name}  (seit {seit}) =====", flush=True)
        start = time.time()
        liste = fn(seit)
        dauer = time.time() - start
        alles[name] = liste
        if not liste:
            print(f"  KEINE EINTRÄGE. Hinweis der Quelle: {quellen_eu.STATUS.get(name, '')}  (Laufzeit {dauer:.0f} s)")
            schlecht += 1
            continue
        tage = sorted(e["veroeffentlicht_am"] for e in liste)
        print(f"  Anzahl {len(liste)} | ältestes {tage[0]} | neuestes {tage[-1]} | Laufzeit {dauer:.0f} s")
        print("  gefüllt: " + ", ".join(f"{k} {sum(1 for e in liste if e.get(k))}/{len(liste)}" for k in ("produkt", "grund_text", "hersteller", "los", "mhd", "ursprung"))
              + " | art: " + ", ".join(f"{k} {sum(1 for e in liste if e['art'] == k)}" for k in ("rueckruf", "warnung")))
        vor_seit = [e for e in liste if e["veroeffentlicht_am"] < seit]
        fehler = format_pruefen(name, liste) + [f"älter als seit: {e['original_id']}" for e in vor_seit]
        print(f"  Formatprüfung: {'ohne Fehler' if not fehler else str(len(fehler)) + ' FEHLER'}")
        for f in fehler[:10]:
            print("     ", f)
        schlecht += bool(fehler)
        schritt = max(1, len(liste) // 5)
        for e in sorted(liste, key=lambda x: x["veroeffentlicht_am"], reverse=True)[::schritt][:5]:
            print(f"  {e['veroeffentlicht_am']} | {e['produkt'][:70]} | {e['grund_text'][:110]} | {e['link']}")
        if not a.ohne_stichprobe:
            stichprobe(liste)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(alles, f, ensure_ascii=False, indent=1)
        print(f"\nJSON geschrieben: {a.json}")
    return 1 if schlecht else 0


if __name__ == "__main__":
    sys.exit(main())
