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


    def test_sunday_overlap_fallback(self):
        from service import find_fc_related, overlap_score, archive_priority
        target='Gv 1,6-8.19-28'; source='Gv 1,19-28'
        d=date(2026,12,13)
        self.assertAlmostEqual(overlap_score(target,source),10/13)
        self.assertEqual(overlap_score(target,'Mt 1,19-28'),0)
        with patch('service.fetch',return_value=page(ref=source,day='2 gennaio 2025',published='2025-01-01')):
            c=find_fc_related(object(),d,target)
        self.assertEqual(c['source_reference'],source)
        self.assertEqual(c['reference'],target)
        self.assertEqual(c['comment_date'],'2025-01-02')
        self.assertEqual(c['match_kind'],'overlap')
        self.assertTrue(archived_fc(c,d,target))
        self.assertLess(archive_priority(c,target),archive_priority(dict(c,source_reference=target),target))


    def test_general_fallback_preserves_original_reference(self):
        from service import find_fc_general, archive_priority
        from pathlib import Path
        import tempfile,json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); data=root/'site'/'data'; data.mkdir(parents=True)
            c=fc_result(page(),DAY,REF,URL,archive=True)
            self.assertIsNotNone(c)
            (data/'2025-12-13.json').write_text(json.dumps({'date':'2025-12-13','comment':c}))
            with patch('service.ROOT',root):
                result=find_fc_general(date(2026,12,13),'Lc 1,26-38')
            self.assertEqual(result['match_kind'],'general')
            self.assertEqual(result['source_reference'],REF)
            self.assertEqual(result['reference'],'Lc 1,26-38')
            self.assertEqual(result['text'],c['text'])
            self.assertTrue(archived_fc(result,date(2026,12,13),'Lc 1,26-38'))
            self.assertEqual(archive_priority(result,'Lc 1,26-38')[0],1)
