# LotWatch

**Welche Zutat fällt gerade auf?** LotWatch sammelt täglich Rückrufe und Warnungen zu Lebensmitteln aus amtlichen Originalquellen und ordnet sie dem Rohstoff zu. Für alle, die Zutaten einkaufen oder Produkte entwickeln.

➡️ **Ansehen: [lotwatch.de](https://lotwatch.de)**

## 🌍 Neu: die Rückruf-Weltkarte

[![Weltkarte mit den Herkunftsländern gemeldeter Lebensmittel](docs/weltkarte.png)](https://lotwatch.de/weltkarte.html)

**[Karte öffnen](https://lotwatch.de/weltkarte.html):** 9.941 amtliche Meldungen (04.12.2025 bis 29.12.2026) im Zeitraffer. Woher stammt die Ware, wer hat gemeldet, was war der Grund? Jedes Land lässt sich antippen, jede Meldung führt zum Original. Viele Meldungen heißen nicht schlechte Ware, und ein leeres Land ist kein sicheres Land.

*English: a world map of food recalls and alerts by country of origin and reporting country, with a time lapse. The map is in German.*

![Startseite von LotWatch mit Filtern und Liste der Meldungen](docs/lotwatch.png)

| | |
|---|---|
| Meldungen | 10.023 (Veröffentlichung 04.12.2025 bis 31.12.2026, gezählt am 01.01.2027) |
| Quellen | 9 amtliche Stellen: EU (RASFF), Frankreich, USA, Kanada, Großbritannien, Irland, Niederlande, Spanien, Polen |
| Aktualität | jeden Tag automatisch über GitHub Actions |
| Technik | Python, nur Standardbibliothek, Daten als CSV |

**Was Sie davon haben:** Rohstoff statt Markenname. Eine Meldung zu Sesam aus einem Land steht neben den anderen Meldungen zu Sesam, mit Grund und Link zum Original.

Ein Projekt von Robert Rößler, Lebensmitteltechnologe, [Alatik](https://alatik.de). Mehr davon: [GitHub-Profil](https://github.com/roebib68).

**Auch von mir: [QUINTO](https://zackto.de/de/)** findet Fehler in Spezifikationen, Lieferanten-Datenblättern und Etiketten, bevor gedruckt wird. Geprüft werden Zutaten, alle 14 Allergengruppen, Nährwerte, Vitamine, Pflichtangaben und Werbeaussagen, dazu Berichte, KI-Texte und Lebensläufe. Bis zu drei Etiketten sind kostenlos. Zum Selbstprüfen: [Typische Fehler auf Etiketten](https://github.com/roebib68/etikettenfehler).

**In English:** LotWatch collects food recalls and alerts from nine official sources every day and links them to the ingredient concerned. See [lotwatch.de](https://lotwatch.de). Details below in German and English.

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
`python sammler.py --tage 365` (nur Python-Standardbibliothek / standard library only). GitHub Actions: täglich die letzten 14 Tage, siehe `.github/workflows/sammeln.yml`. Nach einer Regeländerung in `einordnung.py`: `python test_einordnung.py`, dann `python neu_einordnen.py --schreiben` (hängt korrigierte Zeilen mit höherer `version` an). Bestand bis 04.12.2026 im alten Schema: `daten/meldungen-bis-26-12-04-altes-schema.csv`.

## Nutzung des Quelltexts / Use of the code
Der Quelltext ist zum Ansehen veröffentlicht, eine freie Lizenz ist damit nicht verbunden. Anfragen gern über [alatik.de](https://alatik.de). Für die Daten gelten die oben genannten Lizenzen der Quellen. / The code is published for viewing, no open source licence is granted. The data remain under the source licences listed above.

[Impressum](https://alatik.de/impressum.html)
