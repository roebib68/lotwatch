# LotWatch

[![On GitHub's Eye View](https://img.shields.io/badge/on-GitHub's_Eye_View-39d0ff)](https://johnnythetank.github.io/githubs-eye-view/#layers=food-recalls)

**DE:** Lebensmittelrückrufe, Warnungen und Risikobewertungen aus frei lizenzierten Originalquellen, täglich gesammelt. Ein Projekt von [Alatik](https://alatik.de).
**EN:** Food recalls, alerts and risk assessments from openly licensed original sources, collected daily. A project by [Alatik](https://alatik.de).

## Daten / Data
- `daten/meldungen.csv` – alle Meldungen, UTF-8, Komma, alle Felder in Anführungszeichen. Es wird nur angehängt: Änderungen erscheinen als neue Zeile mit höherer `version`. / Append-only; changes appear as a new row with a higher `version`.
- `daten/lauf-protokoll.csv` – Ergebnis jedes Laufs je Quelle. / Result of every run per source.
- `quellen.csv` – Quellen, Lizenzen, Art der Anzeige. / Sources, licences, display rules.

Spalten / columns: `id, version, vorgang_id, status, erfasst_am, veroeffentlicht_am, quelle, quelle_typ, quelle_url, link, original_id, land, meldeland, ursprung, art, produkt, produkt_de, produktgruppe, hersteller, los, mhd, grund, grund_text, erreger_stoff, typ, rohstoff_id, rohstoff_name, ursache_rohstoff, relevanz, einordnung, betroffene_regionen, sprache, original_titel, quellenvermerk, hinweis_korrektur`

`typ` trennt Rohstoffe (Zutaten, wie Bäckereien und Hersteller sie einkaufen), Frischware (Fleisch, Fisch, Obst, Gemüse) und Fertigprodukte. `grund` und `erreger_stoff` stammen nur aus dem Rückrufgrund (`grund_text`), nie aus dem Produktnamen. `rohstoff_id` verweist auf die Alatik-Rohstoffdatenbank (https://alatik.de/rohstoff-datenbank/). `einordnung` = `geprueft` (einzeln gegen das Original geprüft, Urteile in `daten/pruefung.csv`) oder `automatisch` (Regeln in `einordnung.py`, kann falsch sein). Maßgeblich ist immer die Originalmeldung. / `typ` separates ingredients, fresh produce and finished products; classification is partly automatic and may be wrong.

## Quellen und Lizenzen / Sources and licences
Europäische Kommission, RASFF – CC BY 4.0 · RappelConso (DGCCRF, FR) – Licence Ouverte 2.0 · Food Standards Agency (UK) – Open Government Licence v3.0 · U.S. FDA openFDA – CC0 · Government of Canada / CFIA – Open Government Licence – Canada · NVWA (NL) – CC0 · AESAN (ES) – Weiterverwendung mit Quellenangabe · Food Safety Authority of Ireland – Re-use mit Quellenangabe · Główny Inspektorat Sanitarny (PL) – Texte CC BY-SA 4.0 (abgeleitete Texte dieser Quelle ebenfalls CC BY-SA 4.0). Daten geändert (gekürzt, übersetzt, eingeordnet). / Data modified (shortened, translated, classified).

## Haftung / Liability
Keine Gewähr für Vollständigkeit und Richtigkeit. Diese Sammlung ersetzt keine amtliche Warnung. / No warranty of completeness or accuracy. This collection does not replace official warnings.

## Lauf / Run
`python sammler.py --tage 365` (nur Python-Standardbibliothek / standard library only). GitHub Actions: täglich die letzten 14 Tage, siehe `.github/workflows/sammeln.yml`. Bestand bis 04.12.2026 im alten Schema: `daten/meldungen-bis-26-12-04-altes-schema.csv`.
