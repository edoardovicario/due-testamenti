"""Build dated JSON files; never substitute a different day's readings."""
import json, logging, os, argparse, httpx
from datetime import date, datetime, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
# The project owner confirms authorization to reproduce CEI liturgical texts.
# Limit publication to validated passages from the official dated CEI page.
os.environ['AUTHORIZED_CEI_TEXT'] = '1'
os.environ['AUTHORIZED_EPICOCO_TEXT'] = '0'
from urllib.parse import urlparse
from service import text_dates, exact_comment, refresh, today, ROME, ROOT, refkey, allowed_url, safe_ep, safe_fc, find_fc_comment, find_fc_archive, current_fc, archived_fc, archive_priority, fetch, date_url, parse_cei, LITURGICAL_COLORS
from reader import enrich_readings, VERSION, verified_cei_reading

DATA = ROOT / 'site' / 'data'
LOG = logging.getLogger(__name__)

def check_comment(obj):
    ref=next(r['reference'] for r in obj['readings'] if r['kind']=='vangelo')
    c=obj.get('comment') or {}
    if not exact_comment(c,ref):
        obj['comment']=dict(status='pending',reference=ref,message='In attesa di una meditazione verificata su questo passo.')

def date_archive_link(obj):
    c=obj.get('comment') or {}
    if c.get('source')=='Cerco il Tuo volto' and safe_ep(c.get('url','')):
        dates=text_dates(urlparse(c['url']).path.replace('-',' '))
        if len(dates)==1 and dates[0].isoformat()<=obj['date']:
            c.update(comment_date=dates[0].isoformat(),archived=dates[0].isoformat()<obj['date'])

def read_day(d):
    try:
        obj = json.loads((DATA / (d.isoformat()+'.json')).read_text(encoding='utf-8'))
        check_comment(obj)
        return obj if valid(obj, d) else None
    except (OSError, ValueError, TypeError, KeyError, StopIteration, AttributeError):
        return None

def valid(obj, d):
    if not isinstance(obj, dict) or obj.get('date') != d.isoformat(): return False
    readings = obj.get('readings', [])
    g = next((r for r in readings if r.get('kind') == 'vangelo'), None)
    if not g or not any(r.get('kind')=='prima lettura' for r in readings): return False
    if not all(allowed_url(r.get('url',''),{'www.chiesacattolica.it','chiesacattolica.it'}) for r in readings): return False
    c = obj.get('comment', {})
    return bool(g.get('reference') and refkey(g['reference']) == refkey(c.get('reference','')) and c.get('status') in ('matched','pending') and (c.get('status') != 'matched' or safe_ep(c.get('url','')) or safe_fc(c.get('url',''))))

def write_json(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    s = json.dumps(obj, ensure_ascii=False, indent=2) + '\n'
    if p.exists() and p.read_text(encoding='utf-8') == s: return
    tmp = p.with_suffix('.tmp')
    tmp.write_text(s,encoding='utf-8'); tmp.replace(p)

def backfill_color(obj,d):
    if obj.get('liturgical_color') in LITURGICAL_COLORS: return
    try:
        with httpx.Client(timeout=httpx.Timeout(8,connect=5),headers={'User-Agent':'DueTestamenti/2.0 (educational reader)'}) as client:
            fresh,_=parse_cei(fetch(client,date_url(d)),d)
        if fresh.get('liturgical_color') in LITURGICAL_COLORS:
            obj['liturgical_color']=fresh['liturgical_color']
    except Exception as exc:
        LOG.info('CEI color unavailable %s: %s',d,exc)

def complete_cei(obj,d):
    readings=obj.get('readings',[])
    return bool(readings) and all(verified_cei_reading(r,d.isoformat()) for r in readings)

def backfill_readings(obj,d):
    """Update an archived day with official text without changing its meditation."""
    if complete_cei(obj,d): return True
    try:
        with httpx.Client(timeout=httpx.Timeout(12,connect=6),headers={'User-Agent':'DueTestamenti/2.0 (authorized liturgy reader)'}) as client:
            fresh,_=parse_cei(fetch(client,date_url(d)),d)
        if not complete_cei(fresh,d): return False
        gospel=next(r for r in fresh['readings'] if r['kind']=='vangelo')
        if refkey(gospel['reference'])!=refkey(obj['comment']['reference']):
            LOG.warning('CEI Gospel changed for %s; existing meditation must be revalidated',d)
            return False
        old={(r['kind'],refkey(r['reference'])):r for r in obj['readings']}
        for r in fresh['readings']:
            previous=old.get((r['kind'],refkey(r['reference'])),{})
            if previous.get('summary_kind')=='preview' and previous.get('summary'):
                r.update(summary=previous['summary'],summary_kind='preview')
        obj['readings']=fresh['readings']
        if fresh.get('liturgical_color') in LITURGICAL_COLORS:
            obj['liturgical_color']=fresh['liturgical_color']
        return True
    except Exception as exc:
        LOG.warning('CEI text unavailable for %s: %s',d,exc)
        return False

def update(d):
    old = read_day(d)
    # Preserve verified archived cards; retry pending cards and missing dates.
    if old and old['comment']['status']=='matched' and not old.get('stale') and (d!=today() or complete_cei(old,d)):
        # Upgrade an already verified card to the user's chosen publisher
        # only when that original page matches the exact Gospel and date.
        if not current_fc(old['comment'],d):
            try:
                ref=next(r['reference'] for r in old['readings'] if r['kind']=='vangelo')
                with httpx.Client(timeout=httpx.Timeout(8,connect=5),headers={'User-Agent':'DueTestamenti/2.0 (educational reader)'}) as client:
                    source=find_fc_comment(client,d,ref,existing_url=old['comment'].get('url'))
                    # Do not replace a previously verified current-day FC article with older material if the site is temporarily unreachable.
                    legacy_current=old['comment'].get('source')=='Famiglia Cristiana' and safe_fc(old['comment'].get('url','')) and old['comment'].get('text') and not old['comment'].get('archived') and not old['comment'].get('comment_date')
                    if not source and not legacy_current: source=find_fc_archive(client,d,ref,existing=old['comment'])
                if source: old['comment']=source
            except Exception as exc:
                LOG.info('FC fallback: %s',exc)
        backfill_readings(old,d)
        backfill_color(old,d)
        enrich_readings(old)
        if old['comment'].get('source')!='Famiglia Cristiana' or not safe_fc(old['comment'].get('url','')):
            old['comment']['text']=''
        old['comment'].pop('preview',None)
        write_json(DATA / (d.isoformat()+'.json'),old)
        return 'matched (archivio)'
    try:
        obj = refresh(d)
        check_comment(obj)
        if not valid(obj,d): raise ValueError('Scheda non valida per la data richiesta')
        if old and old['comment']['status']=='matched' and (obj['comment']['status']!='matched' or obj.get('stale') or (current_fc(old['comment'],d) and not current_fc(obj['comment'],d)) or (archived_fc(old['comment'],d,obj['comment'].get('reference','')) and not current_fc(obj['comment'],d) and (not archived_fc(obj['comment'],d,obj['comment'].get('reference','')) or archive_priority(old['comment'],obj['comment']['reference'])>archive_priority(obj['comment'],obj['comment']['reference'])))):
            if obj.get('stale') or refkey(old['comment']['reference'])!=refkey(obj['comment']['reference']):
                return 'matched (archivio conservato)'
            obj['comment']=old['comment']
        if old and not obj.get('liturgical_color') and old.get('liturgical_color') in LITURGICAL_COLORS:
            obj['liturgical_color']=old['liturgical_color']
        enrich_readings(obj)
        # Keep only verified, authorized liturgical texts (enrich_readings validates provenance).
        if old and complete_cei(old,d) and not complete_cei(obj,d):
            return old['comment']['status']+' (archivio conservato)'
        if obj['comment'].get('source')!='Famiglia Cristiana' or not safe_fc(obj['comment'].get('url','')):
            obj['comment']['text']=''
        obj['comment'].pop('preview',None)
        if old and obj.get('stale'): return old['comment']['status']+' (archivio conservato)'
        write_json(DATA / (d.isoformat()+'.json'),obj)
        return obj['comment']['status']+(' (copia)' if obj.get('stale') else '')
    except Exception as exc:
        LOG.warning('%s: %s',d,exc)
        return (old['comment']['status']+' (archivio conservato)') if old else 'non disponibile'

def repair_archived_titles():
    """Remove obsolete CEI accessibility labels from every dated archive."""
    for p in DATA.glob('????-??-??.json'):
        try:
            obj=json.loads(p.read_text(encoding='utf-8'))
            title=obj.get('celebration')
            key=' '.join(title.split()).casefold() if isinstance(title,str) else ''
            if key in {'','grandezza testo','liturgia del giorno','messa del giorno','la parola di oggi','la parola del giorno'}:
                if title!='La Parola del Giorno':
                    obj['celebration']='La Parola del Giorno'
                    write_json(p,obj)
        except (OSError,ValueError,TypeError,AttributeError) as exc:
            LOG.warning('Archive title repair %s: %s',p,exc)

def repair_archived_previews():
    """Update all stored readings; refetch only missing summaries, matching exact references."""
    for p in DATA.glob('????-??-??.json'):
        try:
            obj=json.loads(p.read_text(encoding='utf-8'))
            d=date.fromisoformat(p.stem)
            check_comment(obj)
            date_archive_link(obj)
            if not valid(obj,d): continue
            backfill_readings(obj,d)
            enrich_readings(obj)
            missing=[r for r in obj['readings'] if r.get('summary_kind')!='preview']
            if missing:
                try:
                    with httpx.Client(timeout=httpx.Timeout(8,connect=5),headers={'User-Agent':'DueTestamenti/2.0 (educational reader)'}) as client:
                        fresh,_=parse_cei(fetch(client,date_url(d)),d)
                    previews={(r['kind'],refkey(r['reference'])):r['summary'] for r in fresh['readings'] if r.get('summary_kind')=='preview' and r.get('summary')}
                    for r in missing:
                        summary=previews.get((r['kind'],refkey(r['reference'])))
                        if summary: r.update(summary=summary,summary_kind='preview')
                except Exception as exc:
                    LOG.warning('Preview source unavailable %s: %s',d,exc)
            for r in obj['readings']:
                if r.get('summary_kind')!='preview':
                    LOG.warning('Preview still unavailable after repair: %s %s; retry at next update',d,r.get('reference'))
            write_json(p,obj)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,StopIteration) as exc:
            LOG.warning('Archive preview repair %s: %s',p,exc)

def main():
    repair_archived_titles()
    parser=argparse.ArgumentParser(); parser.add_argument('--date',type=date.fromisoformat); args=parser.parse_args()
    now=today(); days=[args.date] if args.date else [now+timedelta(days=n) for n in (0,1,2,-1,-2)]
    # Initialize SQLite before starting threads.
    from service import read_cache
    read_cache(now)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results=dict(zip((d.isoformat() for d in days),executor.map(update,days)))
    if not args.date:
        repair_archived_previews()
    write_json(DATA/'status.json',{'checked_at':datetime.now(ROME).isoformat(),'days':results})
    for d,status in results.items(): print(d,status,flush=True)
    if not args.date and results.get(now.isoformat())=='non disponibile':
        LOG.warning('Letture odierne non disponibili: il sito rimane accessibile con collegamento CEI.')

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    main()
