import unittest
from datetime import date
from unittest.mock import patch
from service import parse_cei, soup, exact_reading
from reader import enrich_readings, verified_cei_reading

class OfficialTextTests(unittest.TestCase):
    def test_discontinuous_with_alternate_numbering(self):
        rows=['Titolo','Dal libro di prova','Sir 48,1-4','.','9-11','(NV) [gr.','48,1-4','.','9-11b',']','Incipit liturgico di prova.','Ultima frase senza aggiunte.','Parola di Dio.','Testo da escludere.']
        ref,intro,text,closing,_=exact_reading(rows,'prima lettura')
        self.assertEqual(ref,'Sir 48,1-4.9-11')
        self.assertEqual(intro,'Dal libro di prova')
        self.assertEqual(text,'Incipit liturgico di prova.\nUltima frase senza aggiunte.')
        self.assertEqual(closing,'Parola di Dio.')
    def test_psalm_with_refrain(self):
        ref,intro,text,closing,_=exact_reading(['Dal Sal 79 (80)','R. Ritornello di esempio.','Ultima strofa. R.'],'salmo responsoriale')
        self.assertEqual(ref,'Sal 79 (80)')
        self.assertEqual(intro,'Dal Sal 79 (80)')
        self.assertEqual(text,'R. Ritornello di esempio.\nUltima strofa. R.')
        self.assertEqual(closing,'')
    def test_missing_end_rejected(self):
        with self.assertRaises(ValueError):
            exact_reading(['Dal Vangelo secondo Matteo','Mt 1,1-2','Testo di prova senza conclusione.'],'vangelo')
    def test_source_data_survives_sanitization(self):
        html='<title>Liturgia del giorno 12 Dicembre 2026</title><h1>Messa del Giorno</h1><h2>Prima Lettura</h2><p>Dal libro di prova</p><a>Sir 48,1-4</a>.<a>9-11</a> (NV) [gr. <a>48,1-4</a>.<a>9-11b</a>]<p>Inizio della lettura di prova.<br>Fine della lettura di prova.</p><p>Parola di Dio.</p><h2>Vangelo</h2><p>Dal Vangelo secondo Matteo</p><a>Mt 17,10-13</a><p>Inizio liturgico di prova.<br>Conclusione liturgica di prova.</p><p>Parola del Signore.</p><h2>Sulle offerte</h2>'
        with patch('service.FULL_CEI',True):
            obj,_=parse_cei(soup(html),date(2026,12,12))
        self.assertTrue(all(verified_cei_reading(r,obj['date']) for r in obj['readings']))
        self.assertEqual(enrich_readings(obj)['readings'][0]['text'],'Inizio della lettura di prova.\nFine della lettura di prova.')
        self.assertFalse(verified_cei_reading(obj['readings'][0],'2026-12-13'))
