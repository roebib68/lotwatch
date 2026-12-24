"""LotWatch – Bestand nach einer Regeländerung in einordnung.py neu einordnen (Stand 24.12.2026).

Nimmt je Meldung die neueste Version aus daten/meldungen.csv und ordnet sie mit den aktuellen Regeln ein. Ändert sich
etwas, wird eine neue Zeile mit höherer version angehängt; bestehende Zeilen bleiben unverändert. Geprüfte Urteile
(daten/pruefung.csv) gehen vor. Ein zweiter Lauf direkt danach hängt nichts mehr an.
Aufruf:  python neu_einordnen.py            nur anzeigen
         python neu_einordnen.py --schreiben
"""
import collections, csv, datetime as dt, sys

import einordnung
from sammler import DATEI, FELDER, INHALT, formel_schutz

EINGEORDNET = ["typ", "grund", "erreger_stoff", "rohstoff_id", "rohstoff_name", "ursache_rohstoff", "relevanz"]


def aenderungen(bestand, jetzt):
    """[(alte Zeile, neue Zeile)] für alle Meldungen, deren Einordnung sich ändert. Die Produktkategorie steht in produktgruppe."""
    aus = []
    for alt in bestand.values():
        m = einordnung.einordnen(dict(alt), alt["produktgruppe"], alt["grund_text"], alt["id"])
        neu = {**alt, **{k: formel_schutz(m[k]) for k in EINGEORDNET}}
        if any(neu[k] != alt[k] for k in EINGEORDNET):
            neu.update(version=str(int(alt["version"]) + 1), status="aktualisiert", erfasst_am=jetzt)
            aus.append((alt, neu))
    return aus


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    bestand = {}
    with DATEI.open(encoding="utf-8", newline="") as f:
        for z in csv.DictReader(f):
            if z["id"] not in bestand or int(z["version"]) > int(bestand[z["id"]]["version"]):
                bestand[z["id"]] = z
    paare = aenderungen(bestand, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    paare.sort(key=lambda p: (p[1]["veroeffentlicht_am"], p[1]["quelle"], p[1]["id"]))
    arten = collections.Counter("; ".join(f"{k}: {a[k] or '-'} → {n[k] or '-'}" for k in EINGEORDNET if a[k] != n[k]) for a, n in paare)
    print(f"{len(bestand)} Meldungen, {len(paare)} ändern sich")
    for art, n in arten.most_common():
        print(f"{n:5}  {art}")
    for a, n in paare:
        print(f"\n{n['id']} v{n['version']} {n['quelle']} ({a['einordnung']})\n   Produkt: {n['produkt']}\n   Grund:   {n['grund_text']}\n   "
              + "; ".join(f"{k}: {a[k] or '-'} → {n[k] or '-'}" for k in EINGEORDNET if a[k] != n[k]))
    if "--schreiben" in sys.argv and paare:
        with DATEI.open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, fieldnames=FELDER, quoting=csv.QUOTE_ALL, lineterminator="\n").writerows(n for _, n in paare)
        print(f"\nangehängt: {len(paare)} Zeilen → {DATEI}")


if __name__ == "__main__":
    main()
