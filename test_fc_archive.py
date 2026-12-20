import unittest
from datetime import date
from unittest.mock import patch
from service import FC, soup, fc_result, find_fc_archive, current_fc, archived_fc, find_comment

REF='Mt 17,10-13'
DAY=date(2026,12,12)
URL=FC+'/prova-12-dicembre-2025-abcd'
BODY=''.join('<p>'+('Commento originale di esempio con parole sufficienti. '*15)+'</p>' for _ in range(3))
def page(ref=REF,day='13 dicembre 2025',published='2025-12-12'):
    return soup('<meta property="article:published_time" content="'+published+'T14:00:00+01:00"><article class="article-opinion"><h1>Titolo di esempio</h1><p>Don Luigi Maria Epicoco</p><p>'+ref+' - '+day+'</p><main class="article-content"><div class="article-body">'+BODY+'</div></main></article>')
class ArchiveTests(unittest.TestCase):
    def test_exact_reference_and_dates(self):
        c=fc_result(page(),DAY,REF,URL,archive=True)
        self.assertTrue(c['archived'])
        self.assertEqual(c['comment_date'],'2025-12-13')
        self.assertEqual(c['published_date'],'2025-12-12')
        self.assertTrue(archived_fc(c,DAY,REF))
        self.assertFalse(current_fc(c,DAY))
        self.assertIsNone(fc_result(page('Mt 17,10-12'),DAY,REF,URL,archive=True))
        self.assertIsNone(fc_result(page(day='13 dicembre 2026',published='2026-12-12'),DAY,REF,URL,archive=True))
    def test_daily_has_priority(self):
        c=fc_result(page(day='12 dicembre 2026',published='2026-12-11'),DAY,REF,URL)
        self.assertTrue(current_fc(c,DAY))
        with patch('service.find_fc_comment',return_value=c),patch('service.find_fc_archive') as old:
            self.assertEqual(find_comment(object(),DAY,REF,'testo'),c)
            old.assert_not_called()
    def test_reuse_verified_archive(self):
        c=fc_result(page(),DAY,REF,URL,archive=True)
        with patch('service.local_fc_archive',return_value=iter([])),patch('service.fetch',side_effect=RuntimeError('offline')),patch('service.fc_sitemap_urls') as discovery:
            self.assertEqual(find_fc_archive(object(),DAY,REF,existing=c),c)
            discovery.assert_not_called()
    def test_missing_today_uses_archive(self):
        c=fc_result(page(),DAY,REF,URL,archive=True)
        with patch('service.find_fc_comment',return_value=None),patch('service.find_fc_archive',return_value=c):
            self.assertEqual(find_comment(object(),DAY,REF,'testo'),c)


    def test_only_exact_archive(self):
        for kind in ('overlap','general','exact'):
            c=fc_result(page(),DAY,REF,URL,archive=True)
            c.update(match_kind=kind,source_reference='Mt 17,10-12')
            self.assertFalse(archived_fc(c,DAY,REF))
            with patch('service.local_fc_archive',return_value=iter([])),patch('service.fetch',side_effect=RuntimeError()),patch('service.fc_sitemap_urls',return_value=[]):
                self.assertIsNone(find_fc_archive(object(),DAY,REF,existing=c))

    def test_day_without_year(self):
        doc=page(day='Feria propria del 19 dicembre',published='2026-12-18')
        self.assertIsNotNone(fc_result(doc,date(2026,12,19),REF,URL))
        self.assertIsNone(fc_result(doc,date(2026,12,18),REF,URL))
