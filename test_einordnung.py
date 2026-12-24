"""Test für einordnung.py: Sudan (Land oder Farbstoff) und Mehl (nach Rohstoff). Stand 24.12.2026.
Aufruf: python test_einordnung.py   (ohne Netz, nur Standardbibliothek)
"""
import unittest

import einordnung as e

FARBSTOFF = "Nicht zugelassener Farbstoff"


def ordne(produkt, grund_text, quelle="eu_rasff", kategorie=""):
    return e.einordnen({"produkt": produkt, "quelle": quelle}, kategorie, grund_text)


class Sudan(unittest.TestCase):
    def test_land_ist_kein_farbstoff(self):
        for t in ("Absence of official certificate(s) in sesame seeds from Sudan –",
                  "Mismatching identification code in official certificate and on packagings of sesame seeds from Sudan –",
                  "Incorrect official certificate in sesame seeds from South Sudan –",
                  "Fehlende Papiere bei Sesam aus Sudan", "Absence de certificat, sésame du Soudan",
                  "Sudanese sesame without certificate", "Absence of certificate in sesame from Sudan in transit"):
            with self.subTest(t):
                m = ordne("SESAME SEEDS", t)
                self.assertNotIn(FARBSTOFF, m["erreger_stoff"])
                self.assertEqual((m["grund"], m["rohstoff_name"]), ("sonstiges", "Sesam"))

    def test_land_verdeckt_den_echten_grund_nicht(self):
        m = ordne("sesame seeds", "Salmonella in sesame seeds from Sudan – Salmonella - {pathogenic micro-organisms}")
        self.assertEqual((m["grund"], m["erreger_stoff"]), ("krankheitserreger", "Salmonellen"))

    def test_farbstoff_bleibt_farbstoff(self):
        for t in ("Sudan IV in palm oil from Nigeria", "Sudan-4 in palmoil from Nigeria", "Sudan red dyes in palm oil from Ivory Coast",
                  "Sudan dye IV in palm oil", "Soudan red IV dye in palm oil from Ghana", "Sudan 1 in chili powder", "Sudan I and Sudan IV in sumac",
                  "Sudanrot in Paprika", "Colorant Soudan dans le piment", "Farbstoff Sudan in Chili", "Sudan III in chili from Sudan",
                  "Unauthorised colours in green tea"):
            with self.subTest(t):
                m = ordne("palm oil", t)
                self.assertEqual((m["grund"], m["erreger_stoff"]), ("gesundheitsschaedlich", FARBSTOFF))


class Mehl(unittest.TestCase):
    def test_weizenmehl(self):
        for p in ("Wheat flour T65", "farine de blé t65", "farine de blé dur fine et complète", "All-Purpose Flour", "Weizenmehl Type 550", "Harina de trigo"):
            with self.subTest(p):
                self.assertEqual(e.rohstoff_finden(p), ("MEHL-001", "Weizenmehl"))

    def test_andere_mehle(self):
        for p, soll in {"chickpea flour": "Kichererbsen", "Besan Chick Pea Flour": "Kichererbsen", "farine de pois chiche": "Kichererbsen",
                        "Kichererbsenmehl": "Kichererbsen", "Organic pea flour": "Erbsenmehl", "farine de pois": "Erbsenmehl",
                        "Red sorghum flour": "Sorghum", "farine de sorgho (500g)": "Sorghum", "Cassave flour": "Maniokmehl",
                        "farine de manioc": "Maniokmehl", "toasted soy flour": "Sojamehl", "Buckwheat flour": "Buchweizenmehl",
                        "farine de blé noir": "Buchweizenmehl", "rye flour type 720": "Roggenmehl", "Roggenvollkornmehl": "Roggenmehl",
                        "Rice flour": "Reismehl", "maize flour": "Maismehl", "whole wheat flour": "Weizenvollkornmehl", "oat flour": "Hafer",
                        "spelt flour": "Dinkel", "lentil flour": "Linsen", "hazelnut flour": "Haselnüsse", "Linseeds flour": "Leinsaat",
                        "Wheat Free Flour": "Glutenfreie / weizenfreie Mehlmischung", "gluten free rice flour": "Reismehl"}.items():
            with self.subTest(p):
                self.assertEqual(e.rohstoff_finden(p)[1], soll)

    def test_unklares_mehl_bleibt_offen_und_rohstoff(self):
        for p in ("FLOUR", "yam flour", "Mehl", "farine"):
            with self.subTest(p):
                m = ordne(p, "the presence of metallic foreign bodies in flour –")
                self.assertEqual((m["typ"], m["rohstoff_id"], m["rohstoff_name"]), ("rohstoff", "", "Mehl, Art nicht erkannt"))

    def test_ursache(self):
        self.assertEqual(ordne("baguette", "alcaloïdes de l'ergot dans la farine de blé t65")["ursache_rohstoff"], "Weizenmehl")
        self.assertEqual(ordne("baguette", "alcaloïdes d'ergot retrouvés dans la farine de base")["ursache_rohstoff"], "Mehl, Art nicht erkannt")

    def test_kennungen_stehen_in_der_datenbank(self):
        for i, name, _ in e.ROH:
            if i:
                self.assertIn(i, e.DB, name)


if __name__ == "__main__":
    unittest.main()
