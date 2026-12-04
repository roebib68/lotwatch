# LotWatch

**DE:** Lebensmittelrückrufe, Warnungen und Risikobewertungen aus frei lizenzierten Originalquellen, täglich gesammelt. Ein Projekt von [Alatik](https://alatik.de).
**EN:** Food recalls, alerts and risk assessments from openly licensed original sources, collected daily. A project by [Alatik](https://alatik.de).

## Daten / Data
- `daten/meldungen.csv` – alle Meldungen, UTF-8, Komma, alle Felder in Anführungszeichen. Es wird nur angehängt: Änderungen erscheinen als neue Zeile mit höherer `version`. / Append-only; changes appear as a new row with a higher `version`.
- `daten/lauf-protokoll.csv` – Ergebnis jedes Laufs je Quelle. / Result of every run per source.
- `quellen.csv` – Quellen, Lizenzen, Art der Anzeige. / Sources, licences, display rules.

Spalten / columns: `id, version, vorgang_id, status, erfasst_am, veroeffentlicht_am, quelle, quelle_typ, quelle_url, original_id, land, art, produkt, produktgruppe, hersteller, los, mhd, grund, erreger_stoff, rohstoff_bezug, betroffene_regionen, sprache, original_titel, quellenvermerk, hinweis_korrektur`

`grund`, `erreger_stoff` und `rohstoff_bezug` sind eine automatische Einordnung nach Stichwörtern und können falsch sein. Maßgeblich ist immer die verlinkte Originalmeldung. / `grund`, `erreger_stoff` and `rohstoff_bezug` are an automatic keyword classification and may be wrong. The linked original notice is always authoritative.

## Quellen und Lizenzen / Sources and licences
RappelConso (DGCCRF, FR) – Licence Ouverte 2.0 · Food Standards Agency (UK) – Open Government Licence v3.0 · U.S. FDA openFDA – CC0 · Government of Canada / CFIA – Open Government Licence – Canada · Bundesinstitut für Risikobewertung (BfR) – CC BY 4.0 · ECDC – CC BY 4.0. Daten geändert (gekürzt, eingeordnet). / Data modified (shortened, classified).

## Haftung / Liability
Keine Gewähr für Vollständigkeit und Richtigkeit. Diese Sammlung ersetzt keine amtliche Warnung. / No warranty of completeness or accuracy. This collection does not replace official warnings.

## Lauf / Run
`python sammler.py --tage 56` (nur Python-Standardbibliothek / standard library only). GitHub Actions: täglich, siehe `.github/workflows/sammeln.yml`.
