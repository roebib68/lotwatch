"""LotWatch – Einordnung einer Meldung (Stand 24.12.2026).

Trennt sauber:
- typ:   rohstoff (Zutat, wie Bäckereien und Hersteller sie einkaufen) | frisch (Fleisch, Fisch, Obst, Gemüse)
         | fertig (verzehrfertige oder zubereitete Ware) | raus (keine echte Meldung, z. B. Tierfutter)
- grund: nur aus dem Rückrufgrund, nie aus dem Produktnamen
- erreger_stoff: deutsch; „nicht deklariert“ nur, wenn der Grund ein Allergen ist
- rohstoff_id: Eintrag der Alatik-Rohstoffdatenbank (alatik.de/rohstoff-datenbank/), sonst leer
Geprüfte Urteile (daten/pruefung.csv) gehen vor der Automatik.
"""
import csv, pathlib, re

BASIS = pathlib.Path(__file__).resolve().parent

# ---------- Rohstoffe: Muster (Produktname, DE/FR/EN/ES/IT/PL) → Datenbank-ID, deutscher Name ----------
ROH = [
    (None, "Keimsaat", r"sprouting seed|seeds? for sprouting|graines? [àa] germer|alfalfa seed|broccoli seed|keimsaat"),
    ("SAAT-006", "Sesam", r"s[ée]sam|tahin"),
    ("SAAT-003", "Leinsaat", r"\blin\b|linseed|flax ?seed|leinsa|graine de lin"),
    ("SAAT-009", "Chiasaat", r"\bchia\b"),
    ("SAAT-002", "Kürbiskerne", r"graines? de courge|pumpkin seed|kürbiskern"),
    ("SAAT-001", "Sonnenblumenkerne", r"graines? de tournesol|sunflower seed|sonnenblumenkern"),
    ("SAAT-007", "Mohn", r"pavot|poppy|\bmohn|\bmak\b"),
    ("SAAT-015", "Pinienkerne", r"pignon|pine ?nut|pinienkern"),
    ("SAAT-017", "Erdnüsse", r"arachide|cacahu[èe]te|peanut|erdnuss|groundnut"),
    ("SAAT-018", "Cashewnüsse", r"cajou|cashew"),
    ("NUSS-004", "Pistazien", r"pistach|pistaz"),
    (None, "Chufa (Tigernuss)", r"\btiger ?nuts?\b|erdmandel|\bchufas?\b"),  # Erdmandel: Knolle, keine Nuss; Name ohne „mandel“ und „nüsse“, sonst löst sie im Rohstoff-Alarm fremde Abos aus
    ("NUSS-001", "Mandeln", r"amande|almond|mandel|almendra"),
    ("NUSS-002", "Haselnüsse", r"noisette|hazelnut|haselnu|hazelnoot|f[ıi]nd[ıi]k"),
    (None, "Paranüsse", r"noix du br[ée]sil|brazil ?nut|paranu"),
    ("NUSS-003", "Walnüsse", r"\bnoix\b(?! de (saint|st|coco|cajou|p[ée]can|macadamia|muscade))|walnut|walnu|orzech"),
    ("SAAT-019", "Macadamia", r"macadamia"),
    ("NUSS-007", "Nüsse", r"\bnuts?\b|pecan|p[ée]can|brazil ?nut|paranu|noix de p[ée]can"),
    ("SAAT-016", "Kokosraspel", r"desiccated coconut|coconut (flakes|chips)|noix de coco r[âa]p|kokos"),
    ("KAKAO-002", "Kakaopulver", r"cacao en poudre|cocoa powder|kakaopulver|poudre de cacao"),
    ("KAKAO-001", "Kakao", r"\bcacao\b|cocoa (beans?|mass|liquor|nibs?)|f[èe]ves de cacao|kakaobohn"),
    ("AROMA-026", "Chili", r"piment|\bchil+i(?!n)|cayenne|pul biber"),
    ("AROMA-031", "Paprikapulver", r"paprika"),
    ("AROMA-032", "Pfeffer", r"poivre|black pepper|white pepper|pepper (powder|ground|whole)|ground pepper|pfeffer|pimienta"),
    ("AROMA-030", "Kurkuma", r"curcuma|turmeric|kurkuma"),
    ("AROMA-004", "Zimt", r"cannelle|cinnamon|zimt|cassia|canela"),
    (None, "Kreuzkümmel", r"\bcumin\b|kreuzkümmel|comino"),
    ("AROMA-006", "Kümmel", r"caraway|\bcarvi\b|\bkümmel|kminek"),
    ("AROMA-007", "Koriander", r"coriand|koriander"),
    ("AROMA-012", "Ingwer", r"gingembre|ginger|ingwer|jengibre"),
    ("AROMA-010", "Muskat", r"muscade|nutmeg|muskat|\bmace\b"),
    ("AROMA-011", "Kardamom", r"cardamom|kardamom"),
    ("AROMA-013", "Nelken", r"girofle|\bcloves?\b|gewürznelke"),
    ("AROMA-001", "Vanille", r"vanill"),
    ("AROMA-033", "Safran", r"safran|saffron|azafr"),
    ("AROMA-029", "Kräuter, getrocknet", r"oregano|origan|thym|basil|persil|parsley|herbes de|dried herbs|sarriette|marjoram|marjolaine|\bdill\b|rosemary|romarin|sage\b|sauge"),
    ("AROMA-027", "Gewürzmischung", r"\bcurry\b|[ée]pices|spices?\b|gew[üu]rz|tandoori|masala|ras el hanout|seasoning|assaisonnement"),
    ("HONIG-001", "Honig", r"\bmiel\b|\bhoney\b|\bhonig\b|\bmi[oó]d\b|\bmed\b"),
    ("ZUCK-004", "Glucosesirup", r"glucose syrup|sirop de glucose|glukosesirup"),
    ("ZUCK-001", "Zucker", r"\bsucre\b|\bsugar\b|\bzucker\b|\bcukier\b|az[uú]car"),
    (None, "Pfeilwurzelmehl", r"arrowroot"),
    # Mehl: jede Art nennt ihren Rohstoff selbst, Weizenmehl nur, wenn Weizen dasteht (24.12.2026). Mehl ohne erkannte Art: letzte Zeile.
    ("MEHL-006", "Buchweizenmehl", r"buckwheat|sarrasin|buchweizen|farine de bl[ée] noir|trigo sarraceno"),
    ("MEHL-014", "Weizenvollkornmehl", r"whole ?wheat flour|weizenvollkornmehl"),
    ("MEHL-004", "Roggenmehl", r"rye flour|farine de seigle|roggen(vollkorn)?mehl"),
    ("MEHL-005", "Reismehl", r"rice flour|farine de riz|reis(vollkorn)?mehl"),
    ("MEHL-025", "Maismehl", r"corn ?meal|farine de ma[iï]s|maize flour|polenta|maismehl"),
    (None, "Sojamehl", r"soy(a|bean)? ?flour|farine de soja|harina de soja|sojamehl"),
    ("LEGUM-002", "Erbsenmehl", r"(?<!chick )(?<!chick-)\bpea flour|farine de pois(?! chiche)|harina de guisante|\berbsenmehl"),
    (None, "Maniokmehl", r"(cassav[ae]|manioc) flour|farine de manioc|harina de (yuca|mandioca)|maniokmehl"),
    (None, "Glutenfreie / weizenfreie Mehlmischung", r"(wheat|gluten)[- ]free (all.purpose |plain |white )?flour|farine sans (gluten|bl[ée])|(gluten|weizen)freies mehl"),
    ("MEHL-001", "Weizenmehl", r"wheat flour|farine de bl[ée]|all.purpose flour|weizenmehl|harina de trigo"),
    ("MEHL-027", "Hartweizengrieß", r"semolina|semoule|grie(ß|ss)"),
    ("FASER-014", "Weizenkleie", r"wheat bran|son de bl[ée]|weizenkleie"),
    ("FASER-013", "Weizenkeime", r"wheat germ|germe de bl[ée]|weizenkeim"),
    ("MEHL-023", "Haferflocken", r"flocons d.avoine|oat ?flakes|rolled oats|porridge oats|haferflock"),
    ("MEHL-022", "Hafer", r"\boats?\b|avoine|\bhafer"),
    ("MEHL-042", "Dinkel", r"spelt|[ée]peautre|dinkel"),
    ("MEHL-040", "Bulgur", r"bulgur|boulgour"),
    ("SAAT-011", "Quinoa", r"quinoa"),
    ("MEHL-047", "Reis", r"\brice\b|\briz\b|\breis\b|basmati|\barroz\b|\bryż\b"),
    (None, "Weizen (Korn)", r"\bwheat\b|\bbl[ée] (tendre|dur)\b|\bweizen\b"),
    ("LEGUM-005", "Linsen", r"lentil|lentille|\blinsen"),
    ("PROT-011", "Kichererbsen", r"chick[ -]?pea|pois chiche|kichererb|garbanzo"),
    ("MEHL-088", "Sorghum", r"sorghum|sorgho|mohrenhirse"),
    (None, "Bohnen, getrocknet", r"mung ?bean|dried beans|haricots secs|kidney beans|white beans"),
    (None, "Sojabohnen", r"soy ?beans?|soja en grains?|sojabohn"),
    ("MILCH-003", "Milchpulver", r"milk powder|powdered milk|lait en poudre|poudre de lait|milchpulver|whey powder|lactos[ée]rum en poudre|molkenpulver|skimmed milk powder"),
    ("FETT-001", "Butter", r"\bbeurre\b(?! de cacahu)|\bbutter\b(?! ?(bean|cookie|biscuit|toffee|chicken|cream|crunch|bars?))|\bmasło\b"),
    ("MILCH-002", "Sahne", r"cr[èe]me (fra[iî]che|crue|liquide|enti[eè]re|[àa] fouetter)|\bcream\b(?! ?(cheese|style|of|filled|sandwich|puff|cake|biscuit))|\bsahne\b"),
    ("MILCH-017", "Quark", r"fromage blanc|\bquark\b|twar[oó]g"),
    ("MILCH-001", "Milch", r"\blait\b(?! de (coco|soja|riz|amande|avoine|croissance))|\bmilk\b(?! ?(chocolate|shake|bar))|\bmilch\b"),
    ("EI-001", "Eier", r"\b(o|œ)ufs?\b|\beggs?\b|\beier?\b|\bjaja\b|ovoproduit|egg (powder|white|yolk)|liquid egg"),
    ("OEL-003", "Olivenöl", r"huile d.olive|olive oil|olivenöl|aceite de oliva|olio"),
    ("OEL-002", "Sonnenblumenöl", r"huile de tournesol|sunflower oil|sonnenblumenöl"),
    ("OEL-001", "Rapsöl", r"colza|rapeseed|canola|rapsöl"),
    ("OEL-004", "Palmöl", r"palm oil|huile de palme|palmöl|palm kernel"),
    ("OEL-009", "Pflanzenöl", r"\bhuile\b(?! min[ée]rale)|(?<!mineral )\boil\b|speiseöl|pflanzenöl|\baceite\b"),
    ("TRIEB-003", "Hefe", r"\blevure\b|\byeast\b|\bhefe\b"),
    ("ZUS-002", "Guarkernmehl", r"\bguar"),
    ("ZUS-003", "Johannisbrotkernmehl", r"caroube|carob|locust bean|johannisbrot"),
    ("ZUS-006", "Gelatine", r"g[ée]latine|gelatin"),
    ("ZUS-005", "Pektin", r"pectin"),
    ("ZUS-001", "Xanthan", r"xanthan"),
    ("MEHL-008", "Stärke", r"\bamidon\b|f[ée]cule|\bstarch\b|\bstärke\b"),
    ("OBST-003", "Rosinen", r"raisins? secs?|sultan|rosine|\bcurrants\b|\braisins\b"),
    ("SPEZ-007", "Trockenfrüchte", r"dried (fruit|apricot|fig|date|mango|papaya|pineapple|apple|pear|peach|kiwi|cranberr|plum|prune)|figues? s[èe]ch|abricots? secs?|\bdattes\b|\bdates\b|fruits? secs|pruneaux|trockenfr|dried figs"),
    ("KAFFEE-001", "Kaffee", r"\bcaf[ée]\b|\bcoffee\b|\bkaffee\b|\bkawa\b"),
    ("GETRAENK-002", "Tee", r"\bthé\b|\bth[ée] (vert|noir|blanc|en vrac)|\btea\b|\btee\b|matcha|\bherbata\b|rooibos"),
    ("NEM-004", "Algen", r"spirulin|chlorell|\bnori\b|seaweed|algue|\balgen\b|wakame|kombu"),
    ("SALZ-001", "Salz", r"\bsel\b(?! de)|\bsalt\b|\bsalz\b"),
    (None, "Mehl, Art nicht erkannt", r"\bfarine\b|\bflour\b|\bmehl\b|\bm[aą]ka\b"),  # immer zuletzt: lieber offen als falsch
]
ROH = [(i, n, re.compile(rx, re.I)) for i, n, rx in ROH]

# Fertigprodukt-Wörter: kommt eines vor, ist es kein reiner Rohstoff
FERTIG = re.compile(
    r"terrine|rillette|rillon|p[âa]t[ée]\b|confit|civet|cassoulet|coq au vin|salade|salad|pizza|quiche|sandwich|\bplat\b|sauce|soupe|soup|"
    r"velout[ée]|tartinable|spread|raviol|lasagn|gratin|bourguignon|chili con|blanquette|tripes|t[êe]te de veau|saucisse|sausage|"
    r"jambon|\bham\b|kebab|nugget|burger|g[âa]teau|\bcake|cookie|biscuit|cracker|\bbars?\b|barre|snack|chips|bonbon|candy|gumm|"
    r"dessert|yaourt|yogh?urt|fromage(?! blanc)|cheese|munster|tomme|reblochon|b[ûu]che|ice cream|glace|boisson|drink|juice|\bjus\b|"
    r"\bale\b|beer|bi[èe]re|\bwine\b|\bvin\b|ready meal|tikka|soup|stew|wrap|tortilla|\bpie\b|tarte|croissant|\bpain\b|\bbread\b|"
    r"brioche|muffin|cr[eê]pe|baguette|noodle|nouilles|p[âa]tes|pasta|spaghetti|panini|feuillet|po[êe]l[ée]e|coulis|smoothie|compote|"
    r"confiture|\bjam\b|nougat|pralin|truffe|chocolat(?! de couverture)|chocolate|granola|cereal bar|muesli|m[üu]sli|popcorn|"
    r"supplement|compl[ée]ment alimentaire|capsule|gummies|protein bar|infant formula|baby|b[ée]b[ée]|dressing|dip\b|marinade|"
    r"tofu|tempeh|seitan|houmous|hummus|falafel|sushi|cordon|paupiette|roul[ée]|lomo|chorizo|salami|merguez|boudin|mousse|tiramisu|"
    r"crisps|doritos|\bbites\b|fried|flavou?r|coated|covered|stuffed|pickle|paneer|kathi|couscous|thai|roasted .*(ketchup|salt)|"
    r"gingerbread|pain d.[ée]pices|lebkuchen|strudel|strudle|infant|formula|multivitamin|vitamin|\bdrops\b|softgel|tablet|"
    r"inspiration|\bmeal\b|\bkit\b|\bbowl\b|entr[ée]e|frozen dinner|syrup collection|coffee syrup|bresaola|prosciutto|"
    r"raclette|cantal|camembert|\bbrie\b|comt[ée]|roquefort|ch[eè]vre|\bfeta\b|mozzarella|burrata|parmesan|parmigiano|cheddar|"
    r"gouda|emmental|morbier|salers|crottin|fourme|[ée]poisses|mimolette|halloumi|\baop\b.*lait|lait cru|"
    r"magret|s[ée]ch[ée] .*(poivre|piment)|pr[ée]par[ée]e?s?|amaretti|fusilli|penne|tagliatell|farfalle|gnocchi|candies|laddoo|pinni|"
    r"\bballs\b|\brtd\b|ready|enhancement|pigeon peas|human milk|boba|cuajada|\bcubes\b|pesto|cabbage|ketchup|mayonnais|hummus|"
    r"galette|\bflan\b|riz au lait|lit de fruit|\bcbd\b|\bthc\b|chien|halawa|halva|\bbark\b|preserved|galletas|gorditas|\bpan\b|cookware|"
    r"rice cake|rice pudding|nut butter|pâte [àa] tartiner|cr[ée]meux|saucisson|jelly|tostada|sp[ée]culoo|lassi|jordan almonds|"
    r"glac[ée]e?|dosage|\d+ ?mg\b|ballotine|vinaigrette|onigiri|bouch[ée]es?|[àa] la diable|fig paste|"
    r"doraditas|flakes(?! d.avoine)|\bcereal\b|\btray\b|bagel|tortilla|pretzel|cracker|wafer|tart\b|crumble|"
    r"cheesecake|framboisier|[ée]clair|macaron|madeleine|flapjack|brownie|waffle|gaufre|pancake|mix\b|m[ée]lange (de|pour) (g[âa]teau|cr[eê]pe|pain)",
    re.I)
# Fertigprodukt-Wörter NL/ES/PL (Ergänzung 05.12.2026)
FERTIG_EU = re.compile(
    r"gevuld|puree|stamppot|pudding|vlaai|\breep\b|schnitzel|\bworst|salame|spies|roulade|porridge|\bijs\b|\bsoep|\bsaus\b|"
    r"helado|postre|galleta|\bsalsa|confitura|\bqueso|cereales|f[óo]rmula|gominola|pandoro|batido|complemento|tostadas|salchich|"
    r"crema de|foie|yogur|surimi|preparaci[óo]n|bloc de|\bmix\b|"
    r"bigos|\bsos\b|lody|jogurt|herbatnik|\bwoda\b|nap[óo]j|przek[ąa]sk|makaron|kie[łl]bas|\bser\b|\bsera\b|filet|metka|tatar|"
    r"suplement|mleka pocz|niemowl|hummus|houmous|\bbrek\b|kit\b|noodles?|ramen|gummies|jelly|sea moss|\bgel\b|mayo|kaas|hachee|capri-sun|broth|\bmaliny mro",
    re.I)
# Frischware: Fleisch, Fisch, Meeresfrüchte, frisches Obst und Gemüse
FRISCH = re.compile(
    r"\bviande|hach[ée]|\bsteak|\bboeuf|\bbœuf|\bbeef\b|\bveau\b|\bporc\b|\bpork\b|poulet|chicken|volaille|poultry|dinde|turkey|canard|duck|"
    r"agneau|lamb|mouton|gibier|sanglier|cerf|chevreuil|lapin|rabbit|\bpoisson|\bfish\b|saumon|salmon|thon|tuna|maquereau|mackerel|sardine|"
    r"cabillaud|\bcod\b|crevette|shrimp|prawn|moule|mussel|hu[iî]tre|oyster|coquille|scallop|saint-jacques|palourde|clam|bulot|"
    r"seiche|calamar|squid|poulpe|octopus|crabe|crab|homard|lobster|escargot|"
    r"pomme de terre|potato|kartoffel|carotte|carrot|salade verte|laitue|lettuce|[ée]pinard|spinach|tomate|tomato|concombre|cucumber|"
    r"courgette|aubergine|poivron|bell pepper|oignon|onion|\bail\b|garlic|champignon|mushroom|chou|cabbage|brocoli|broccoli(?! seed)|"
    r"avocat|avocado|pomme\b|apple(?! ring|s dried)|poire|\bpear\b|raisin de table|table grapes|grape(?!fruit)|citron|lemon|lime|orange|"
    r"cl[ée]mentine|mandarin|banane|banana|fraise|strawberr|framboise|raspberr|myrtille|blueberr|cerise|cherr|p[êe]che|peach|abricot|"
    r"mangue|mango|ananas|pineapple|melon|past[èe]que|kiwi|figue fra|herbes fra|fresh herbs|sprouts|germes|pousses",
    re.I)

# Sudan ist auch ein Land: Farbstoff (Sudan I bis IV, Sudanrot) nur mit Nummer oder Farbwort, nie das Wort allein (24.12.2026)
SUDAN = (r"(?<!from )(?<!aus )(?<!south )\bso?udan[ -]?\(?(?:[1-4]\b|i{1,3}\b|iv\b|red\b|rot\b|rouge\b|orange\b|black\b|dyes?\b|farbstoff)|"
         r"\b(?:dyes?|colorants?|farbstoffe?|rouge) so?udan\b")

# Ganze Wörter statt Teilwörter (24.12.2026):
# Metall = Fund von Metallteilen, nicht die Befundgruppe {metals}, Schwermetalle, das Pestizid Metalaxyl oder ein Aluminiumgehalt
METALL = (r"(?<!\{)(?<!heavy )(?<!traces )(?<!zware )\b(?:metals?|metal ?pieces?|m[ée]tal(?:lique)?s?|m[ée]taux(?! lourds)|metallic|metall(?:teil|stück|splitter|isch)?\w{0,3}(?! pesanti)|"
          r"metalow\w+|metalen|metaal\w*)\b|alumini\w* (?:particle|piece|fragment|shaving)|(?:part[ií]culas?|fragmentos?|trozos?) de alumini")
SCHWERMETALL = r"heavy metal|m[ée]taux lourds|traces m[ée]talliques|metalli pesanti|zware metalen|schwermetall|metale ciężkie|alumini?um (?:high|too high|migration)"
STEIN = r"\bstones?\b|\bpierres?\b|\bcaillou"  # nicht Livingstone, Blackstone
CYAN = r"cyan(?:id|hyd|ic\b|ique|ur(?!ic)|og)"  # Blausäure, nicht Cyantraniliprole
MOSH = r"\bmosh\b|\bmoah\b"  # nicht die Marke Mushmoshi
TIERARZNEI = r"veterinary (?:drug|medic|residue|product|substance)|residues? of veter|m[ée]dicaments? v[ée]t[ée]rinaire|antibiot"  # nicht veterinary control/certificate

# Rückrufgrund → grund (Reihenfolge: speziell vor allgemein)
GRUND = [
    ("krankheitserreger", r"listeri|salmonell|e\.? ?coli|\bstec\b|ehec|botul|clostrid|norovir|hepatit|bacillus cereus|campylob|cronobacter|"
                          r"vibrio|yersin|staphyloc|shigell|pathogen|path[oo]g[eè]ne|parasit|anisakis|{pathogenic micro-organisms}|{biological contaminants}"),
    ("kontaminant", r"aflatox|ochratox|mycotox|mykotox|patulin|zearalenon|deoxynival|fumonis|ergot|mutterkorn|alcalo|alkaloid|tropane|"
                    r"pyrrolizid|dioxin|\bpcb|pfas|benzo|pak\b|pah\b|\blead\b|plomb|\bblei\b|cadmium|mercur|arsen|nickel|chlorate|perchlorat|"
                    r"histamin|acrylamid|3-mcpd|glycidyl|ethylen|[ée]thyl[èe]ne|2-chloro|blausäure|solanin|glycoalcalo|glykoalkalo|" + CYAN + "|" + MOSH + "|" + SCHWERMETALL + "|"
                    r"mineral oil|huile min[ée]rale|toxin|{mycotoxins}|{natural toxins|{metals}|{environmental pollutants}|"
                    r"{industrial contaminants}|{process contaminants}|reinigungsmittel|d[ée]tergent|cleaning agent|moisissure|mould|mold\b|schimmel"),
    ("rueckstand", r"pesticid|residue|r[ée]sidu|r[üu]ckstand|chlorpyrif|metalaxyl|cyantraniliprole|" + TIERARZNEI + r"|{pesticide residues}|"
                   r"{residues of veterinary"),
    ("allergen", r"allerg|undeclared|non d[ée]clar|not declared|nicht deklar|absence (de mention|d.[ée]tiquetage)|{allergens}"),
    ("fremdkoerper", r"foreign (body|bodies|matter|material)|corps [ée]tranger|fremdk|glass|verre|\bglas\b|plastic|plastique|" + METALL + "|" + STEIN + "|"
                     r"kunststoff|insect|insecte|{foreign bodies}|\bbones?\b|\bos\b|feather|plume"),
    ("gesundheitsschaedlich", r"unsafe|toxic|toxique|gesundheitssch|unapproved|unauthori[sz]ed|non autoris|nicht zugelassen|ashwagandha|"
                              r"\bcbd\b|\bthc\b|cannabi|sildenafil|tadalafil|m[ée]dicament|drug|{novel food}|{food additives and flavourings}|"
                              r"{adulteration|(?<!abnormal )colou?r|colorant|farbstoff|" + SUDAN),
    ("kennzeichnung", r"label|[ée]tiquet|kennzeich|\bdlc\b|\bddm\b|best before|use by|date limite|misbrand|{labelling"),
    ("qualitaet", r"quality|qualit[ée]|organoleptic|organoleptique|{poor or insufficient controls}|{composition}|spoil|alt[ée]r|"
                  r"gonfl|swollen|leak|fuite|{packaging"),
]
# Ergänzung 05.12.2026 für die Länderquellen NL (NVWA), ES (AESAN), IE (FSAI), PL (GIS); aus 394 echten Meldungen abgeleitet
GRUND_EU = {
    "krankheitserreger": r"(?<!cereulide )(?<!cereulida )bacteri|bakteri|ziekmakend|rauwe kip|onvoldoende gegaard",
    "kontaminant": r"cereul|ochratoks|aflatoks|mykotoks|mikotoks|toksyn|akryl|acrilam|pleś|moho\b|cianh|cyjan|nikotyn|rtęć|ołów|kadm",
    "rueckstand": r"pestycyd|plaguicid|bestrijdingsmiddel|pozostałoś|chlorpiryf|tetrametr|óxido de etileno",
    "allergen": r"alerg|no declarad|niezadeklarowan|niet (op het etiket|vermeld)|niet in het nederlands .{0,40}allerg|alergenu|allergenen",
    "fremdkoerper": r"vidrio|cristal|cuerpos? extra|fragmentos? de|plástico|astillas|madera|molde|szkł|plastik|"
                    r"vreemde (voorwerpen|deeltjes|stoffen)|stukjes|rubber|larv|\bowad|insecto|kunststof|kamień|piedra|ciała obce",
    "gesundheitsschaedlich": r"melaton|sibutram|psychoaktyw|medicinal product|not permitted|niet toegestaan|no autorizad|niedozwolon|"
                             r"unregistered|niet geregistreerd|asfixia|choking|verstikk|zadław|elevado contenido",
    "kennzeichnung": r"houdbaarheidsdatum|etiket|etiquet|oznakowan|etykie|use-by|best-before|caducidad|data ważności|verkeerde datum",
    "qualitaet": r"organolept|zmiany sensor|bederf|gisting|fermentac",
}
GRUND = [(g, rx + "|" + GRUND_EU[g] if g in GRUND_EU else rx) for g, rx in GRUND]
GRUND = [(g, re.compile(rx, re.I)) for g, rx in GRUND]

# Erreger/Stoff → deutsch
STOFF = [
    ("Listeria monocytogenes", r"listeri"), ("Salmonellen", r"salmonell"), ("E. coli (STEC)", r"\bstec\b|ehec|o157|o26\b|o103|o145"),
    ("E. coli", r"e\.? ?coli"), ("Clostridium botulinum", r"botul"), ("Bacillus cereus", r"bacillus cereus"), ("Norovirus", r"norovir"),
    ("Hepatitis A", r"hepatit"), ("Cronobacter", r"cronobacter"), ("Campylobacter", r"campylob"),
    ("Aflatoxine", r"aflatox"), ("Ochratoxin A", r"ochratox"), ("Patulin", r"patulin"), ("Mutterkorn-Alkaloide", r"ergot"),
    ("Deoxynivalenol", r"deoxynival|\bdon\b"), ("Zearalenon", r"zearalenon"), ("Pyrrolizidinalkaloide", r"pyrrolizid"),
    ("Tropanalkaloide", r"tropane|atropin|scopolamin"), ("Ethylenoxid", r"ethylen|[ée]thyl[èe]ne|2-chloro"),
    ("Blausäure", CYAN + r"|blausäure"), ("Dioxine", r"dioxin"), ("PCB", r"\bpcb"), ("Blei", r"\blead\b|plomb|\bblei\b"),
    ("Cadmium", r"cadmium"), ("Quecksilber", r"mercur"), ("Arsen", r"arsen"), ("Chlorat", r"chlorate"), ("Histamin", r"histamin"),
    ("Glycidylester", r"glycidyl"), ("Mineralöl", r"mineral oil|huile min[ée]rale|" + MOSH), ("Solanin", r"solanin|glyco?alcalo|glykoalkalo"),
    ("Schimmel", r"moisissure|mould|mold\b|schimmel"), ("Pestizidrückstände", r"pesticid|chlorpyrif|metalaxyl|cyantraniliprole|r[ée]sidus? de"),
    ("Tierarzneimittel", TIERARZNEI), ("Sulfite (nicht deklariert)", r"sulph?it|sulfit|so2\b"),
    ("Glas", r"glass|verre|\bglas\b"), ("Metall", METALL), ("Kunststoff", r"plastic|plastique|kunststoff"),
    ("Steine", STEIN), ("Insekten", r"insect"), ("Nicht zugelassener Farbstoff", SUDAN + r"|unauthori[sz]ed colou?r|colorant non"),
]
STOFF_EU = {"Ochratoxin A": r"ochratoks", "Aflatoxine": r"aflatoks", "Blausäure": r"cianh|cyjan", "Schimmel": r"pleś|moho\b",
            "Pestizidrückstände": r"pestycyd|plaguicid|bestrijdingsmiddel|chlorpiryf|tetrametr", "Glas": r"vidrio|cristal|szkł",
            "Kunststoff": r"plástico|plastik|kunststof\b", "Insekten": r"larv|\bowad|insecto", "Pyrrolizidinalkaloide": r"pirolizyd",
            "Ethylenoxid": r"óxido de etileno|tlenek etylenu"}
STOFF = [(n, rx + "|" + STOFF_EU[n] if n in STOFF_EU else rx) for n, rx in STOFF]
STOFF += [("Acrylamid", r"acrylamid|akryl|acrilam"), ("Cereulid (Bacillus cereus)", r"cereul"), ("Melatonin", r"melaton"),
          ("Sibutramin", r"sibutram"), ("Opiumalkaloide", r"opium|morfin|morphin"), ("Sildenafil", r"sildenaf")]
STOFF = [(n, re.compile(rx, re.I)) for n, rx in STOFF]
ALLERGENE = [("Milch", r"\bmilk\b|\blait\b|lactose|dairy"), ("Gluten/Weizen", r"gluten|wheat|\bbl[ée]\b"), ("Sesam", r"s[ée]sam"),
             ("Erdnuss", r"peanut|arachide"), ("Schalenfrüchte", r"tree nut|fruits? [àa] coque|almond|hazelnut|walnut|cashew|pecan|pistach|amande|noisette"),
             ("Soja", r"\bsoy|soja"), ("Ei", r"\begg|\b(o|œ)uf"), ("Senf", r"mustard|moutarde"), ("Sellerie", r"celer|c[ée]leri"),
             ("Fisch", r"\bfish|poisson"), ("Krebstiere", r"crustac|shrimp|crevette"), ("Lupine", r"lupin")]
ALLERGENE_EU = {"Milch": r"\bleche\b|lactosa|\bmelk\b|mleko|mleka|\bzuivel", "Gluten/Weizen": r"trigo|tarwe|pszen",
                "Sesam": r"sezam", "Erdnuss": r"cacahu|pinda|arachid|orzeszk", "Schalenfrüchte": r"nuec|nuez|almendra|avellana|anacardo|"
                r"macadamia|\bnoten\b|amandel|hazelno|orzech|migdał", "Soja": r"sojow", "Ei": r"huevo|\beieren\b|\bei\b|\bjaj",
                "Senf": r"mostaza|mosterd|gorczyc", "Sellerie": r"\bapio\b|selderij|seler", "Fisch": r"pescado|\bvis\b|\bryb",
                "Krebstiere": r"crustáceo|gamba|garnal|skorupiak", "Lupine": r"altramuz"}
ALLERGENE = [(n, rx + "|" + ALLERGENE_EU[n] if n in ALLERGENE_EU else rx) for n, rx in ALLERGENE]
ALLERGENE += [("Sulfite", r"sulfit|sulphit|sulphur dioxide|siarczyn|sulfiet")]
ALLERGENE = [(n, re.compile(rx, re.I)) for n, rx in ALLERGENE]


def _db():
    d = {}
    f = BASIS / "rohstoffe-kurz.csv"
    if f.exists():
        for z in csv.DictReader(f.open(encoding="utf-8")):
            d[z["id"]] = z
    return d


DB = _db()


def _pruefung():
    d = {}
    f = BASIS / "daten" / "pruefung.csv"
    if f.exists():
        for z in csv.DictReader(f.open(encoding="utf-8")):
            d[z["id"]] = z
    return d


PRUEFUNG = _pruefung()


KURZNAME = {}
for _i, _n, _rx in ROH:
    if _i and _i not in KURZNAME:
        KURZNAME[_i] = _n


MIT_MEHL = re.compile(r"(?<=\w )(?:coated |dusted )?with (?:[\w-]+ ){0,2}flour\b")  # „dried figs with rice flour“: die Feige zählt


def rohstoff_finden(text, laenge=90):
    """Gibt (Datenbank-ID, kurzer deutscher Name) zurück; der lange Datenbankname steht über die ID auf alatik.de."""
    kopf = MIT_MEHL.sub("", (text or "").lower())[:laenge]
    for i, n, rx in ROH:
        if rx.search(kopf):
            return i, n
    return None, ""


def grund_finden(text):
    for g, rx in GRUND:
        if rx.search(text or ""):
            return g
    return "sonstiges"


def stoff_finden(text, grund):
    t = text or ""
    if grund == "allergen":
        al = [n for n, rx in ALLERGENE if rx.search(t)]
        return "|".join(f"{a} (nicht deklariert)" for a in al)
    return "|".join(dict.fromkeys(n for n, rx in STOFF if rx.search(t) and not n.startswith("Sulfite")))


def typ_finden(produkt, kategorie, rohstoff_id, rohstoff_name, eu=False):
    p = (produkt or "").lower()
    k = (kategorie or "").lower()
    if re.search(r"animaux|pet ?food|animal feed|\bfeed\b|futter|pour (chiens?|chats?)|for (dogs?|cats?)|tableware|microwave use", k + " " + p):
        return "raus"
    fertig = bool(FERTIG.search(p)) or (eu and bool(FERTIG_EU.search(p))) or bool(re.search(r"plats? pr[ée]par|prepared dish|confectionery|\bices\b|dietetic|alcoholic|"
                                                       r"non-alcoholic|beverage|boisson|soups|aliments pour b[ée]b[ée]s|snack", k))
    frisch = bool(FRISCH.search(p)) or bool(re.search(r"viandes|meat|poultry|p[êe]che|fish|crustacean|bivalve|cephalopod|gast[ée]ropode", k))
    getrocknet = bool(re.search(r"dried|s[ée]ch|sec\b|secs\b|getrocknet|deshydrat|powder|poudre|pulver|ground|moulu", p))
    if (rohstoff_id or rohstoff_name) and not fertig:
        if frisch and not getrocknet and not re.search(r"seed|graine|saat", p):
            return "frisch"
        return "rohstoff"
    if re.search(r"fruits et l[ée]gumes|fruits and vegetables", k) and not fertig:
        return "rohstoff" if getrocknet else "frisch"
    if frisch and not fertig:
        return "frisch"
    if re.search(r"herbs and spices|herbes et [ée]pices|nuts, nut products and seeds|noix et graines|cocoa|cacao, caf[ée]|fats and oils|"
                 r"huiles|honey|miel|food additives|additifs|eggs|oeufs", k) and not fertig:
        return "rohstoff"
    return "fertig"


def relevanz(typ, grund, ursache):
    kritisch = grund in ("krankheitserreger", "kontaminant", "fremdkoerper", "rueckstand", "gesundheitsschaedlich", "allergen")
    if typ == "rohstoff":
        return "1" if kritisch and grund != "allergen" else "2" if kritisch else "3"
    if ursache:
        return "2"
    if typ == "frisch":
        return "3" if kritisch else "4"
    return "4" if kritisch else "5"


def einordnen(m, kategorie="", grund_text="", geprueft_id=None):
    """Ergänzt m um typ, grund, erreger_stoff, rohstoff_id, rohstoff_name, ursache_rohstoff, relevanz, einordnung."""
    grund = grund_finden(grund_text)
    stoff = stoff_finden(grund_text, grund)
    # USA/GB/CA haben keine Produktkategorie und lange Beschreibungen mit Zutatenlisten: nur den Namensanfang lesen
    rid, rname = rohstoff_finden(m.get("produkt", ""), 32 if m.get("quelle") in ("us_openfda", "uk_fsa", "ca_recalls") else 90)
    typ = typ_finden(m.get("produkt", ""), kategorie, rid, rname,
                     eu=m.get("quelle") in ("nl_nvwa", "es_aesan", "ie_fsai", "pl_gis"))  # FERTIG_EU nur für die Länderquellen
    if typ not in ("rohstoff",):
        rid_u, rname_u = (None, "")
        # Zutat als Ursache, wenn der Grundtext sie nennt (z. B. „Aflatoxine in Pistazien“)
        # nur den Teil nach „in“/„dans les“ lesen, sonst trifft z. B. „mineral oil“ auf Pflanzenöl
        teil = re.search(r"\b(?:in|dans (?:les?|la|l'))\s+(.{3,80})", grund_text or "", re.I)
        if teil and grund in ("krankheitserreger", "kontaminant", "fremdkoerper", "rueckstand"):
            rid_u, rname_u = rohstoff_finden(teil.group(1))
        ursache = rname_u if rname_u and rname_u not in ("Salz",) else ""
        rid, rname = None, ""  # Rohstoff-ID nur bei typ rohstoff
    else:
        ursache = ""
    m.update(typ=typ, grund=grund, erreger_stoff=stoff, rohstoff_id=rid or "", rohstoff_name=rname if typ == "rohstoff" else "",
             ursache_rohstoff=ursache, relevanz=relevanz(typ, grund, ursache), einordnung="automatisch")
    if geprueft_id and geprueft_id in PRUEFUNG:
        p = PRUEFUNG[geprueft_id]
        for k in ("typ", "grund", "erreger_stoff", "rohstoff_id", "rohstoff_name", "ursache_rohstoff", "produkt_de", "relevanz"):
            if p.get(k) is not None and (p[k] != "" or k in ("rohstoff_id", "rohstoff_name", "ursache_rohstoff")):
                m[k] = p[k]
        if m.get("rohstoff_id") in KURZNAME:
            m["rohstoff_name"] = KURZNAME[m["rohstoff_id"]]  # gleiche Namen wie die Automatik, sonst doppelte Filtereinträge
        m["einordnung"] = "geprueft"
    return m
