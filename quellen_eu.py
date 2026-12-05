"""LotWatch – nationale Rückruflisten aus vier EU-Ländern (Stand 04.12.2026).

Vier Abholfunktionen, jede gibt eine Liste von dicts im selben Format wie q_uk() in sammler.py zurück:

  q_nl(seit)  Niederlande, NVWA   – CC0 (nvwa.nl/service/copyright), ohne Fotos
  q_es(seit)  Spanien, AESAN      – Weiterverwendung auch gewerblich, mit Quellenangabe (aesan.gob.es/aviso-legal)
  q_ie(seit)  Irland, FSAI        – „may re-use … free of charge“, Quelle nennen, nicht hauptsächlich zur Werbung
  q_pl(seit)  Polen, GIS          – Texte CC BY-SA 4.0 (gov.pl), ohne Bilder

Technik je Quelle (am 04.12.2026 live geprüft):
  NL  Die Übersichtsseite lädt ihre Liste per JavaScript, das RSS (/api/rss) liefert nur 20 Suchtreffer ohne
      Datumssortierung. Sauber lesbar ist die Sitemap (sitemap.xml → sitemap/1..N.xml): jede Warnung hat eine feste
      Adresse mit Datum im Pfad. Lebensmittel oder Non-Food steht erst auf der Detailseite (Newsletter-Hinweis).
  ES  Suchseite /alertas/buscador-alertas[/N] (20 je Seite, neueste zuerst, Datum auf der Karte), Detail /alertas/JJJJ_NN.
  IE  Listen /news-and-alerts/food-alerts?page=N und /news-and-alerts/allergen-alerts?page=N (ohne Datum,
      sortiert nach „Updated“), Datum und Inhalt erst auf der Detailseite.
  PL  Liste /web/gis/ostrzezenia?page=N&size=10 (Datum + Titel), Detailseite mit Produkt, Partie, Hersteller.

Höflichkeit: höchstens 1 Abruf pro Sekunde (alle Abrufe, auch Listen und Sitemaps), höchstens MAX_DETAIL
Detailseiten je Quelle und Lauf. Bei einem Fehler oder geändertem Seitenaufbau gibt die Funktion eine leere Liste
zurück und schreibt den Grund auf die Konsole und nach STATUS[quelle] – lieber nichts als Unsinn.

Wichtig für den Betrieb: NL und IE brauchen für 12 Monate mehr als MAX_DETAIL Detailseiten (NL rund 200 Kandidaten,
IE rund 150 bis 170). Ein Lauf liefert deshalb nur die neuesten; siehe UEBERSPRINGEN für das Nachholen.

Nur Standardbibliothek. Kein Import aus sammler.py (sammler.py importiert dieses Modul).
Hinweis für sammler.py: ERLAUBTE_DOMAINS dort um ERLAUBTE_DOMAINS_EU ergänzen, sonst verwirft sicher_url() alles.
"""
import datetime as dt, html, re, time
import urllib.error, urllib.parse, urllib.request

UA = {"User-Agent": "LotWatch/1.0 (+https://lotwatch.de; Lebensmittelsicherheit)", "Accept-Language": "*"}
MAX_DETAIL = 150          # höchstens so viele Detailseiten je Quelle und Lauf
PAUSE = 1.0               # Sekunden zwischen zwei Abrufen (alle Hosts zusammen)
ERLAUBTE_DOMAINS_EU = ("nvwa.nl", "aesan.gob.es", "fsai.ie", "gov.pl")
STATUS = {}               # quelle → letzter Hinweis/Fehler, z. B. für das Lauf-Protokoll
UEBERSPRINGEN = set()     # optional: original_id (Pfad) schon gespeicherter Meldungen. Für sie wird keine Detailseite
                          # mehr geholt und kein Eintrag geliefert. Leer = alles liefern (Standard). Nutzen: tägliche
                          # Läufe brauchen nur wenige Abrufe, und die Grenze MAX_DETAIL holt beim Erstbefüllen in
                          # mehreren Läufen nach und nach auch die älteren Meldungen. Preis: spätere Änderungen an
                          # einer schon gespeicherten Seite werden nicht mehr bemerkt.

VERMERK_NL = "NVWA (Niederlande), CC0; gekürzt und eingeordnet von LotWatch"
VERMERK_ES = "AESAN (Spanien), Weiterverwendung mit Quellenangabe, aesan.gob.es; gekürzt und eingeordnet von LotWatch"
VERMERK_IE = "Food Safety Authority of Ireland, Weiterverwendung mit Quellenangabe, fsai.ie; gekürzt und eingeordnet von LotWatch"
VERMERK_PL = "Główny Inspektorat Sanitarny (Polen), Texte CC BY-SA 4.0, gov.pl; gekürzt und eingeordnet von LotWatch"

_letzter_abruf = [0.0]


# ---------- kleine Hilfsfunktionen (bewusst eigene Kopien, kein Import aus sammler.py) ----------
def _holen(url, versuche=3):
    """Seite als Text holen. Wartet so, dass zwischen zwei Abrufen mindestens PAUSE Sekunden liegen."""
    for i in range(versuche):
        warten = PAUSE - (time.monotonic() - _letzter_abruf[0])
        if warten > 0:
            time.sleep(warten)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                roh = r.read()
                zeichensatz = r.headers.get_content_charset() or "utf-8"
            _letzter_abruf[0] = time.monotonic()
            return roh.decode(zeichensatz, errors="replace")
        except urllib.error.HTTPError as e:
            _letzter_abruf[0] = time.monotonic()
            if e.code in (403, 404, 410) or i == versuche - 1:
                raise
            time.sleep(5 * (i + 1))
        except Exception:
            _letzter_abruf[0] = time.monotonic()
            if i == versuche - 1:
                raise
            time.sleep(5 * (i + 1))


def _kurz(s, n=160):
    s = re.sub(r"\s+", " ", str(s or "")).strip(" ,;'-–")
    s = re.sub(r"(, )+", ", ", s)
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _text(h):
    """HTML → Text, Block-Elemente werden zu Zeilenumbrüchen."""
    h = re.sub(r"(?is)<(script|style|svg|noscript|picture)\b.*?</\1>", " ", h or "")
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|tr|dd|dt|ul|ol|table|figure)>|<(li|p|h\d|tr)\b[^>]*>", "\n", h)
    h = html.unescape(re.sub(r"<[^>]+>", " ", h))
    h = re.sub(r"[ \t\r\xa0​]+", " ", h)
    return "\n".join(z.strip() for z in h.split("\n") if z.strip())


def _eins(muster, text, flags=re.I | re.S):
    m = re.search(muster, text or "", flags)
    return html.unescape(m.group(1)).strip() if m else ""


def _felder(zeilen, muster, n=6):
    """Werte hinter einem Etikett einsammeln ('Etikett: Wert'). Steht der Wert nicht in derselben Zeile
    (verschachtelte Liste), werden die folgenden Zeilen ohne Doppelpunkt genommen. Doppelte fallen weg."""
    aus = []
    for i, z in enumerate(zeilen):
        m = re.match(muster, z, re.I)
        if not m:
            continue
        wert = m.group(1).strip(" .;:")
        if not wert:
            folge = []
            for f in zeilen[i + 1: i + 9]:
                if ":" in f or len(f) > 80:
                    break
                folge.append(f.strip(" .;"))
            wert = ", ".join(folge)
        if wert and wert not in aus:
            aus.append(wert)
        if len(aus) >= n:
            break
    return aus


def _datum_wort(s, monate):
    """'25 Noviembre 2026' / 'Friday, 23 October 2026' → '2026-11-25' ('' wenn nicht lesbar)."""
    m = re.search(r"(\d{1,2})\.?\s+(?:de\s+)?([A-Za-zÀ-ÿ]+)\s+(?:de\s+)?(\d{4})", s or "")
    if not m or m.group(2).lower()[:3] not in monate:
        return ""
    try:
        return dt.date(int(m.group(3)), monate[m.group(2).lower()[:3]], int(m.group(1))).isoformat()
    except ValueError:
        return ""


def _datum_ziffern(s):
    """'25/11/2026', '18.11.2026', '02-12-2026' → '2026-11-25' ('' wenn nicht lesbar)."""
    m = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", s or "")
    if not m:
        return ""
    try:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        return ""


MONATE_ES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12}
MONATE_EN = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def _eintrag(quelle, land, meldeland, sprache, vermerk, pfad_id, tag, url, titel, produkt, grund, art,
             hersteller="", los="", mhd="", ursprung=""):
    return dict(quelle=quelle, quelle_typ="behoerde", land=land, meldeland=meldeland, ursprung=ursprung, art=art,
                original_id=pfad_id, veroeffentlicht_am=tag, quelle_url=url, link=url,
                produkt=_kurz(produkt or titel, 160), produktgruppe="", hersteller=_kurz(hersteller, 80),
                los=_kurz(los, 120), mhd=_kurz(mhd, 80), grund_text=_kurz(grund or titel, 300),
                betroffene_regionen=land, sprache=sprache, original_titel=_kurz(titel, 200), _kategorie="",
                quellenvermerk=vermerk)


def _melden(quelle, text):
    STATUS[quelle] = (STATUS.get(quelle, "") + " | " + text).strip(" |")
    print(f"[{quelle}] {text}", flush=True)


def _abgesichert(quelle):
    """Fehler beim Abholen führen zu einer leeren Liste mit ausgegebenem Grund, nie zu halben oder falschen Daten."""
    def huelle(fn):
        def innen(seit):
            STATUS[quelle] = ""
            try:
                return fn(str(seit)[:10])
            except Exception as e:  # Netzfehler, geänderter Seitenaufbau usw.
                _melden(quelle, f"NICHT LESBAR, leere Liste zurückgegeben. Grund: {type(e).__name__}: {str(e)[:200]}")
                return []
        innen.__name__, innen.__doc__ = fn.__name__, fn.__doc__
        return innen
    return huelle


# ---------- Niederlande: NVWA ----------
NL_BASIS = "https://www.nvwa.nl"
NL_PFAD = re.compile(r"<loc>\s*https://www\.nvwa\.nl(/(?:actueel/nieuws|documenten)/(\d{4})/(\d{2})/(\d{2})/"
                     r"(?:update-|aanvulling-|belangrijke-|aangepaste-|uitbreiding-)*(?:veiligheids|gezondheids)?waarschuwing-[^<\s]+)\s*</loc>")
NL_LOS = r"(?:Lot|Batch|Partij|Charge|Productie ?code|Productcode|Traceercode)[^:]{0,30}:\s*(.*)"
NL_MHD = r"(?:Ten minste houdbaar tot|Te gebruiken tot|Houdbaarheidsdat(?:um|a)|Vervaldat(?:um|a)|THT|TGT)[^:]{0,30}:\s*(.*)"


def _nl_detail(pfad, tag):
    """Eine Warnungsseite lesen. Rückgabe: (Eintrag oder None, 'food' | 'nonfood' | 'unklar')."""
    url = NL_BASIS + pfad
    h = _holen(url)
    # Lebensmittel oder nicht: Newsletter-Hinweis am Seitenende (neue Seiten: „levensmiddelen en diervoeders“,
    # alte Seiten: „voeding“; Non-Food: „consumentenartikelen“). Fehlt der Hinweis, wird die Seite NICHT gewertet.
    hinweis = _eins(r"Wilt u op de hoogte blijven van veiligheidswaarschuwingen over ([^?<]{3,80})\?", h).lower()
    if "consumentenartikel" in hinweis or "non-food" in hinweis:
        return None, "nonfood"
    titel = _eins(r"<h1[^>]*>(.*?)</h1>", h)
    titel = _kurz(re.sub(r"<[^>]+>", " ", titel), 300)
    haupt = h[h.find("<h1"):] if "<h1" in h else h
    enden = [i for i in (haupt.find("Blijf op de hoogte van veiligheidswaarschuwingen"), haupt.find("Hoort bij</h2>")) if i > 0]
    haupt_text = _text(haupt[: min(enden) if enden else len(haupt)])
    zeilen = haupt_text.split("\n")[1:]
    sorte = "food"
    if not re.search(r"levensmiddel|voeding|voedsel|diervoeder", hinweis):
        # Einzelne Seiten haben keinen Newsletter-Hinweis. Dann zählen nur eindeutige Lebensmittel-Merkmale im Text
        # (Mindesthaltbarkeit/Verbrauchsdatum, „Eet/Drink … niet“); sonst wird die Seite nicht gewertet.
        if hinweis or not enden or not re.search(r"Ten minste houdbaar|Te gebruiken tot|\bTHT\b|\bTGT\b|\b(?:Eet|Drink|Consumeer)\b[^.]{0,80}\bniet\b", haupt_text):
            return None, "unklar"
        sorte = "food_text"
    # Einleitung: alles zwischen Datumzeile und „Om welk product gaat het?“, ohne die Verweise auf Firmenseiten
    einl = []
    for z in zeilen:
        if re.match(r"(Om welk|Om welke|Welk product|Welke producten)", z, re.I):
            break
        if re.match(r"(Nieuwsbericht|Waarschuwing|Publicatie)?\s*\|?\s*\d{2}-\d{2}-\d{4}", z) or re.match(r"(Bekijk|Zie|Lees|Vergroot|Beeld:)", z):
            continue
        einl.append(z)
    einleitung = " ".join(einl)
    if not titel or len(einleitung) < 20:
        raise ValueError(f"NVWA-Seitenaufbau unerwartet (Titel/Einleitung fehlt): {pfad}")
    grund = einleitung
    if len(grund) > 300:  # ersten Satz („X waarschuwt voor …“) weglassen, damit der Grund in 300 Zeichen passt
        grund = re.sub(r"^.{0,220}?waarschu(?:wt|wen) voor.*?\.\s+(?=[A-Z])", "", grund, count=1)
    hersteller = _eins(r"(?:^|[.:] )([A-ZÀ-Ý0-9](?:(?!\. [A-Z])[^:]){1,70}?) (?:waarschuwt|waarschuwen|roept|haalt)\b", einleitung, re.S)
    produkt = ", ".join(_felder(zeilen, r"(?:Product(?:en|naam)?|Artikel(?:naam)?|Naam)\s*:\s*(.*)", 4))
    if not produkt:
        produkt = re.sub(r"^(?:Update|Aanvulling|Belangrijke)?\s*(?:veiligheids|gezondheids)?waarschuwing\s*", "", titel, flags=re.I)
    art = "rueckruf" if re.search(r"terug\s?(?:ge)?(?:roep|haal|haald|breng|bracht|sturen)|retour|aankoopbedrag|geld terug|recall", haupt_text, re.I) else "warnung"
    return _eintrag("nl_nvwa", "NL", "Netherlands", "nl", VERMERK_NL, pfad, tag, url, titel, produkt, grund, art,
                    hersteller=hersteller, los=" | ".join(_felder(zeilen, NL_LOS, 3)), mhd=" | ".join(_felder(zeilen, NL_MHD, 3))), sorte


@_abgesichert("nl_nvwa")
def q_nl(seit):
    """Niederlande, NVWA-Veiligheidswaarschuwingen (CC0), nur Lebensmittel/Futtermittel, über die Sitemap."""
    index = _holen(NL_BASIS + "/sitemap.xml")
    karten = [u for u in re.findall(r"<loc>\s*(https://www\.nvwa\.nl/sitemap/\d+\.xml)\s*</loc>", index)]
    if not karten:
        raise ValueError("NVWA-Sitemap-Index enthält keine Teil-Sitemaps (Aufbau geändert?)")
    kandidaten = {}
    for u in karten[:150]:
        for m in NL_PFAD.finditer(_holen(u)):
            tag = f"{m.group(2)}-{m.group(3)}-{m.group(4)}"
            if tag >= seit:
                kandidaten[m.group(1)] = tag
    if not kandidaten and seit <= (dt.date.today() - dt.timedelta(days=30)).isoformat():
        raise ValueError("keine NVWA-Warnungsadressen in der Sitemap gefunden (Aufbau geändert?)")
    bekannt = sum(1 for p in kandidaten if p in UEBERSPRINGEN)
    reihenfolge = sorted(((p, t) for p, t in kandidaten.items() if p not in UEBERSPRINGEN), key=lambda x: (x[1], x[0]), reverse=True)  # neueste zuerst
    if len(reihenfolge) > MAX_DETAIL:
        _melden("nl_nvwa", f"{len(reihenfolge)} Warnungen seit {seit} (Lebensmittel und Non-Food gemischt), wegen der Grenze von "
                           f"{MAX_DETAIL} Detailseiten nur die neuesten gelesen; ältester gelesener Tag: {reihenfolge[MAX_DETAIL - 1][1]}")
    aus, zaehler = [], {"food": 0, "food_text": 0, "nonfood": 0, "unklar": 0, "fehler": 0}
    for pfad, tag in reihenfolge[:MAX_DETAIL]:
        try:
            e, sorte = _nl_detail(pfad, tag)
        except Exception as f:
            zaehler["fehler"] += 1
            print(f"[nl_nvwa] Detailseite übersprungen ({type(f).__name__}: {str(f)[:100]})", flush=True)
            continue
        zaehler[sorte] += 1
        if sorte == "unklar":
            print(f"[nl_nvwa] ohne Kennzeichen Lebensmittel/Non-Food, nicht gewertet: {pfad}", flush=True)
        if e:
            aus.append(e)
    _melden("nl_nvwa", f"Sitemaps {len(karten)}, Kandidaten {len(reihenfolge)}, schon bekannt übersprungen {bekannt}, Lebensmittel {zaehler['food'] + zaehler['food_text']} (davon {zaehler['food_text']} nur über Textmerkmale erkannt), Non-Food aussortiert "
                       f"{zaehler['nonfood']}, ohne Kennzeichen übersprungen {zaehler['unklar']}, Lesefehler {zaehler['fehler']}")
    if zaehler["fehler"] > max(3, len(reihenfolge[:MAX_DETAIL]) // 4):
        raise ValueError("zu viele NVWA-Detailseiten nicht lesbar")
    return aus


# ---------- Spanien: AESAN ----------
ES_BASIS = "https://www.aesan.gob.es"
ES_KARTE = re.compile(r'<a class="seeMoreCard[^"]*" href="(/alertas/[^"#?]+)"[^>]*>(.*?)</a>', re.S)
ES_ARTEN = {"cookie": "Allergene/Unverträglichkeiten", "pill": "Nahrungsergänzungsmittel", "error_outline": "Allgemeinbevölkerung"}


def _es_detail(pfad):
    h = _holen(ES_BASIS + pfad)
    haupt = h[h.find("<h1"):] if "<h1" in h else ""
    haupt = haupt[: haupt.find("<footer")] if "<footer" in haupt else haupt
    if not haupt:
        raise ValueError(f"AESAN-Detailseite ohne Überschrift: {pfad}")
    text = _text(haupt)
    zeilen = text.split("\n")
    d = {"datum": _datum_ziffern(_eins(r'pageInfo__date">(.*?)</div>', haupt))}
    d["produkt"] = ", ".join(_felder(zeilen, r"(?:Nombres? (?:del |de los )?productos?|Denominaci[oó]n(?: (?:del|de) (?:producto|venta))?|Productos?)(?: \([^)]*\))?\s*:\s*(.*)", 4))
    marken = _felder(zeilen, r"(?:Nombres? de (?:la )?marcas?(?: comercial(?:es)?)?|Marcas?(?: comercial(?:es)?)?)\s*:\s*(.*)", 4)
    marken += [m for m in _felder(zeilen, r"MARCA ([A-ZÁÉÍÓÚÑ0-9 .&'-]{2,40})$", 4) if m not in marken]
    d["hersteller"] = ", ".join(dict.fromkeys(m.strip().title() if m.isupper() else m for m in marken))
    d["los"] = " | ".join(_felder(zeilen, r"N[úu]meros? de lotes?[^:]{0,60}:\s*(.*)", 4) or _felder(zeilen, r"Lotes?[^:]{0,40}:\s*(.*)", 4))
    d["mhd"] = " | ".join(_felder(zeilen, r"Fechas? de (?:consumo preferente|caducidad)[^:]{0,40}:\s*(.*)", 4))
    # Grund aus dem Fließtext: der Teil nach „relativa a …“ (davor steht nur die Behördenformel)
    # Nur der erste Treffer direkt hinter „notificación …“ zählt; spätere „relativa a“ betreffen allgemeine Ratschläge.
    d["grund"] = _eins(r"\bnotificaci[oó]n[^.]{0,220}?\brelativ[ao]s? a (?:la |el |los |las )?(.{15,400}?)\.(?:\s|$)", text.replace("\n", " ")[:3000])
    d["rueckruf"] = bool(re.search(r"retirad[ao]|retirar|retiro\b|recuperaci[oó]n", text, re.I))
    return d


@_abgesichert("es_aesan")
def q_es(seit):
    """Spanien, AESAN-Lebensmittelwarnungen (Weiterverwendung mit Quellenangabe), über die Suchseite."""
    funde, seite = {}, 1
    while seite <= 40:
        h = _holen(ES_BASIS + "/alertas/buscador-alertas" + (f"/{seite}" if seite > 1 else ""))
        karten = ES_KARTE.findall(h)
        if not karten:
            if seite == 1:
                raise ValueError("AESAN-Suchseite enthält keine Karten (Aufbau geändert?)")
            break
        tage = []
        for pfad, innen in karten:
            tag = _datum_wort(_text(_eins(r'seeMoreCard-heading__value">(.*?)</span>', innen)), MONATE_ES)
            titel = _kurz(_text(_eins(r'seeMoreCard__text">(.*?)</p>', innen)), 400)
            symbol = _eins(r'seeMoreCard-heading__icon[^>]*>\s*([a-z_]+)\s*<', innen)
            if not tag or not titel:
                raise ValueError(f"AESAN-Karte ohne Datum oder Titel: {pfad}")
            tage.append(tag)
            if tag >= seit and pfad not in UEBERSPRINGEN:
                funde.setdefault(pfad, (tag, titel, symbol))
        if max(tage) < seit:  # erst aufhören, wenn eine ganze Seite älter ist
            break
        seite += 1
    aus, fehler = [], 0
    reihenfolge = sorted(funde.items(), key=lambda x: (x[1][0], x[0]), reverse=True)
    if len(reihenfolge) > MAX_DETAIL:
        _melden("es_aesan", f"{len(reihenfolge)} Meldungen seit {seit}; Detailseiten nur für die neuesten {MAX_DETAIL}, der Rest nur mit Titel")
    for nr, (pfad, (tag, titel, symbol)) in enumerate(reihenfolge):
        d = {}
        if nr < MAX_DETAIL:
            try:
                d = _es_detail(pfad)
            except Exception as f:
                fehler += 1
                print(f"[es_aesan] Detailseite nicht lesbar, Eintrag nur mit Titel ({type(f).__name__}: {str(f)[:100]})", flush=True)
        if d.get("datum") and d["datum"] != tag:
            print(f"[es_aesan] Datum weicht ab (Liste {tag}, Detail {d['datum']}): {pfad} – Listen-Datum bleibt", flush=True)
        kern = re.sub(r"\s*\(?\s*Ref\.?[^)]*\)?\s*$", "", titel).strip(" .")
        # Produkt: Namen von der Detailseite, sonst die Warengruppe aus dem Titel („… en X procedentes de Y“)
        gruppe = _eins(r"\b(?:en|de) ((?:(?! en ).){3,90}?) procedentes? de\b", kern, re.I)
        produkt = d.get("produkt") or gruppe or kern
        if d.get("produkt") and gruppe and gruppe.lower() not in produkt.lower():
            produkt = f"{gruppe}: {produkt}"
        grund = kern + (" – " + d["grund"] if d.get("grund") and d["grund"].lower()[:40] not in kern.lower() else "")
        aus.append(_eintrag("es_aesan", "ES", "Spain", "es", VERMERK_ES, pfad, tag, ES_BASIS + pfad, titel, produkt, grund,
                            "rueckruf" if d.get("rueckruf") else "warnung",
                            hersteller=d.get("hersteller", ""), los=d.get("los", ""), mhd=d.get("mhd", "")))
    _melden("es_aesan", f"Listenseiten {seite}, Meldungen {len(aus)}, Detailseiten nicht lesbar {fehler}")
    return aus


# ---------- Irland: FSAI ----------
IE_BASIS = "https://www.fsai.ie"
IE_URSPRUNG = False       # True: „Country Of Origin“ der FSAI nach ursprung übernehmen (Auftrag: ursprung bleibt leer)
IE_LISTEN = ("/news-and-alerts/food-alerts", "/news-and-alerts/allergen-alerts")
IE_KARTE = re.compile(r'<a class="feature-card[^"]*" href="(/news-and-alerts/(?:food|allergen)-alerts/[^"#?]+)"')


def _ie_detail(pfad):
    h = _holen(IE_BASIS + urllib.parse.quote(pfad, safe="/"))
    art_html = _eins(r'<article class="wysiwyg">(.*?)</article>', h)
    titel = _kurz(_text(_eins(r"<h2[^>]*>(.*?)</h2>", art_html)), 300)
    tag = _datum_wort(_eins(r'<p class="date">(.*?)</p>', art_html), MONATE_EN)
    if not titel or not tag:
        raise ValueError(f"FSAI-Detailseite ohne Titel oder Datum: {pfad}")
    tab = {}
    for k, v in re.findall(r"<tr>\s*<td>\s*<strong>(.*?)</strong>\s*</td>\s*<td>(.*?)</td>", art_html, re.S):
        tab[_text(k).strip(" :").lower()] = _text(v).replace("\n", "; ")
    rest = art_html.split("</table>", 1)[-1]
    # Bei mehreren Produkten steht in der Kopftabelle nur „Please see table below“; die Angaben stehen dann in einer zweiten Tabelle.
    namen, lose = [], []
    zweite = _eins(r"(<table\b.*?</table>)", rest)
    if zweite:
        reihen = [[_text(c).replace("\n", " ") for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", r, re.S)] for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", zweite, re.S)]
        reihen = [r for r in reihen if r]
        if len(reihen) > 1:
            kopf = [c.lower() for c in reihen[0]]
            sp_name = next((i for i, c in enumerate(kopf) if "product" in c or "name" in c or "description" in c), 0)
            sp_los = next((i for i, c in enumerate(kopf) if "batch" in c or "lot" in c), -1)
            for r in reihen[1:]:
                if len(r) != len(kopf):
                    continue
                if sp_name < len(r) and r[sp_name] and r[sp_name] not in namen:
                    namen.append(r[sp_name])
                if 0 <= sp_los < len(r) and r[sp_los] and r[sp_los] not in lose:
                    lose.append(r[sp_los])
        rest = rest.replace(zweite, " ")
    abschnitt = {}
    for k, v in re.findall(r"<strong>([^<]{3,90}?):?\s*</strong>\s*<br\s*/?>(.*?)(?=<p>\s*<strong>|<img|$)", rest, re.S):
        abschnitt[k.strip(" :").lower()] = _text(v).replace("\n", " ")
    los = tab.get("batch code", "")
    produkt = tab.get("product identification", "")
    if re.match(r"\s*(please )?see ", los, re.I):
        los = " | ".join(lose[:6])
    if not produkt or re.match(r"\s*(please )?see ", produkt, re.I):
        produkt = ", ".join(namen[:5]) or re.sub(r"\s+(?:due to|because of)\b.*$", "", titel, flags=re.I)
    mhd = "; ".join(dict.fromkeys(m.group(0) for m in re.finditer(r"(?:best[- ]before|use[- ]by|expiry)[^;|]{0,60}?\d{1,2}[./]\d{1,2}[./]\d{2,4}", los, re.I)))
    allergen = tab.get("allergen(s)", "") or tab.get("allergens", "") or tab.get("allergen", "")
    gefahr = abschnitt.get("nature of danger", "") or abschnitt.get("message", "")
    grund = titel + (f" – Allergen(s): {allergen}" if allergen else "") + (" – " + gefahr if gefahr else "")
    alles = (titel + " " + abschnitt.get("message", "") + " " + " ".join(abschnitt.values())).lower()
    art = "rueckruf" if re.search(r"recall|withdraw", alles) else "warnung"
    return _eintrag("ie_fsai", "IE", "Ireland", "en", VERMERK_IE, pfad, tag, IE_BASIS + urllib.parse.quote(pfad, safe="/"), titel,
                    produkt, grund, art, los=los, mhd=mhd,
                    ursprung=_kurz(tab.get("country of origin", ""), 120) if IE_URSPRUNG else "")


@_abgesichert("ie_fsai")
def q_ie(seit):
    """Irland, FSAI Food Alerts und Food Allergen Alerts (Weiterverwendung mit Quellenangabe).
    Die Listen zeigen kein Datum, deshalb wird jede Detailseite gelesen; beide Listen teilen sich MAX_DETAIL."""
    aus, gesehen, abrufe, fehler = [], set(), 0, 0
    offen = {liste: 1 for liste in IE_LISTEN}  # Liste → nächste Seite; fertige Listen fallen heraus
    while offen and abrufe < MAX_DETAIL:
        for liste in list(offen):  # seitenweise abwechseln, damit keine Liste leer ausgeht
            seite = offen[liste]
            h = _holen(IE_BASIS + liste + (f"?page={seite}" if seite > 1 else ""))
            pfade = list(dict.fromkeys(IE_KARTE.findall(h)))
            if not pfade:
                if seite == 1:
                    raise ValueError(f"FSAI-Liste {liste} enthält keine Karten (Aufbau geändert?)")
                del offen[liste]
                continue
            neu = [p for p in pfade if p not in gesehen]
            bekannt = [p for p in neu if html.unescape(p) in UEBERSPRINGEN]
            gesehen.update(bekannt)
            neu = [p for p in neu if p not in bekannt]
            tage = []
            for pfad in neu:
                if abrufe >= MAX_DETAIL:
                    break
                gesehen.add(pfad)
                abrufe += 1
                try:
                    e = _ie_detail(html.unescape(pfad))
                except Exception as f:
                    fehler += 1
                    print(f"[ie_fsai] Detailseite übersprungen ({type(f).__name__}: {str(f)[:100]})", flush=True)
                    continue
                tage.append(e["veroeffentlicht_am"])
                if e["veroeffentlicht_am"] >= seit:
                    aus.append(e)
            # Liste beenden: keine neuen Adressen mehr (Seite wiederholt sich) oder ganze Seite älter als seit
            if not (neu or bekannt) or (tage and max(tage) < seit) or seite >= 60:
                del offen[liste]
            else:
                offen[liste] = seite + 1
    if offen:
        _melden("ie_fsai", f"Grenze von {MAX_DETAIL} Detailseiten erreicht, ältere Meldungen seit {seit} fehlen (Listen noch offen: {', '.join(offen)})")
    _melden("ie_fsai", f"Detailseiten gelesen {abrufe}, Meldungen {len(aus)}, Lesefehler {fehler}")
    if fehler > max(3, abrufe // 4):
        raise ValueError("zu viele FSAI-Detailseiten nicht lesbar")
    return aus


# ---------- Polen: GIS ----------
PL_BASIS = "https://www.gov.pl"
PL_ZEILE = re.compile(r'<span class="date">\s*([\d.]+)\s*</span>\s*</div>\s*<div class="title">\s*<a href="(/web/gis/[^"#?]+)"[^>]*>\s*(.*?)\s*</a>', re.S)


def _pl_detail(pfad):
    h = _holen(PL_BASIS + pfad)
    art_html = _eins(r"<article\b[^>]*>(.*?)</article>", h)
    inhalt = _eins(r'<div class="editor-content">(.*?)(?:<h3>\s*Zdj|<div class="gallery"|$)', art_html) or art_html
    if not inhalt:
        raise ValueError(f"GIS-Detailseite ohne Inhalt: {pfad}")
    zeilen = _text(inhalt).split("\n")
    d = {"datum": _datum_ziffern(_eins(r'<p class="event-date">(.*?)</p>', art_html))}
    d["gefahr"] = _text(_eins(r"<h3>\s*Zagro[^<]*</h3>(.*?)(?:<h3|$)", inhalt)).replace("\n", " ")
    d["produkt"] = ", ".join(_felder(zeilen, r"(?:Nazw[ay] produkt(?:u|ów)|Produkty?|Nazw[ay](?: handlow[ae])?)\s*:\s*(.*)", 4))
    d["los"] = " | ".join(_felder(zeilen, r"(?:Numery? parti[ia]|Nr parti[ia]|Parti[ae]|Numery? serii|Seri[ae])[^:]{0,40}:\s*(.*)", 4))
    d["mhd"] = " | ".join(_felder(zeilen, r"(?:Dat[ay] minimalnej trwałości|Terminy? przydatności(?: do spożycia)?|Najlepiej spożyć przed(?: końcem)?|Należy spożyć do|Dat[ay] ważności)[^:]{0,40}:\s*(.*)", 4))
    d["hersteller"] = ", ".join(_felder(zeilen, r"(?:Producen(?:t|ci)|Wytwórca|Wyprodukowano (?:przez|dla)|Dystrybutor|Importer|Podmiot[^:]{0,40})\s*:\s*(.*)", 2))
    d["rueckruf"] = bool(re.search(r"wycofa", _text(art_html), re.I))
    return d


@_abgesichert("pl_gis")
def q_pl(seit):
    """Polen, GIS „Ostrzeżenia publiczne dotyczące żywności“ (Texte CC BY-SA 4.0).
    Warnungen zu Bedarfsgegenständen („wyrobu do kontaktu z żywnością“) werden aussortiert."""
    funde, seite, kontakt = {}, 1, 0
    while seite <= 60:
        h = _holen(f"{PL_BASIS}/web/gis/ostrzezenia?page={seite}&size=10")
        zeilen = PL_ZEILE.findall(h)
        if not zeilen:
            if seite == 1:
                raise ValueError("GIS-Liste enthält keine Einträge (Aufbau geändert?)")
            break
        tage = []
        for roh_tag, pfad, roh_titel in zeilen:
            tag, titel = _datum_ziffern(roh_tag), _kurz(_text(roh_titel), 400)
            if not tag or not titel:
                raise ValueError(f"GIS-Eintrag ohne Datum oder Titel: {pfad}")
            tage.append(tag)
            if tag < seit or pfad in funde or pfad in UEBERSPRINGEN:
                continue
            if re.search(r"do kontaktu z żywnością", titel, re.I) or not re.search(r"żywno|suplement|spożyw", titel, re.I):
                kontakt += 1
                continue
            funde[pfad] = (tag, titel)
        if max(tage) < seit:  # erst aufhören, wenn eine ganze Seite älter ist (einzelne Ausreißer kommen vor)
            break
        seite += 1
    aus, fehler = [], 0
    reihenfolge = sorted(funde.items(), key=lambda x: (x[1][0], x[0]), reverse=True)
    for nr, (pfad, (tag, titel)) in enumerate(reihenfolge):
        d = {}
        if nr < MAX_DETAIL:
            try:
                d = _pl_detail(pfad)
            except Exception as f:
                fehler += 1
                print(f"[pl_gis] Detailseite nicht lesbar, Eintrag nur mit Titel ({type(f).__name__}: {str(f)[:100]})", flush=True)
        # Titel: „Ostrzeżenie publiczne dotyczące żywności: <Gefahr in Produkt>“ – der Teil nach dem Doppelpunkt ist der Grund
        kern = titel.split(":", 1)[1].strip() if ":" in titel else titel
        kern = re.sub(r"^Aktualizacja ostrzeżenia publicznego dotyczącego żywności(?: z dnia [\d.]+)?(?: r\.)?[\s:.-]*", "", kern, flags=re.I) or kern
        grund = kern + (" – " + d["gefahr"] if d.get("gefahr") else "")
        aus.append(_eintrag("pl_gis", "PL", "Poland", "pl", VERMERK_PL, pfad, tag, PL_BASIS + pfad, titel, d.get("produkt") or kern, grund,
                            "rueckruf" if d.get("rueckruf") or re.search(r"wycofa", titel, re.I) else "warnung",
                            hersteller=d.get("hersteller", ""), los=d.get("los", ""), mhd=d.get("mhd", "")))
    _melden("pl_gis", f"Listenseiten {seite}, Meldungen {len(aus)}, Bedarfsgegenstände/sonstiges aussortiert {kontakt}, Detailseiten nicht lesbar {fehler}")
    return aus


QUELLEN_EU = {"nl_nvwa": q_nl, "es_aesan": q_es, "ie_fsai": q_ie, "pl_gis": q_pl}
