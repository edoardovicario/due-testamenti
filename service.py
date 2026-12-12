"""Daily Roman-rite readings and conservative matching of Epicoco articles."""
import re, os, unicodedata, logging, json, time, sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urlparse, urlencode
from difflib import SequenceMatcher
from pathlib import Path
from functools import lru_cache
import httpx
from bs4 import BeautifulSoup, Comment
from reader import brief, verified_cei_reading, CEI_TEXT_VERSION

ROOT=Path(__file__).parent
ROME=ZoneInfo('Europe/Rome')
MONTHS='gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split()
CEI='https://www.chiesacattolica.it/liturgia-del-giorno/'
EP='https://www.cercoiltuovolto.it/'
FC='https://www.famigliacristiana.it/riflessioni/epicoco-parola-del-giorno'
LOG=logging.getLogger(__name__)
FULL_CEI=os.getenv('AUTHORIZED_CEI_TEXT','0')=='1'
FULL_EP=os.getenv('AUTHORIZED_EPICOCO_TEXT','0')=='1'
DB=Path(os.getenv('CACHE_DB',str(ROOT/'cache.sqlite3')))
NT=set('Mt Mc Lc Gv At Rm 1Cor 2Cor Gal Ef Fil Col 1Ts 2Ts 1Tm 2Tm Tt Fm Eb Gc 1Pt 2Pt 1Gv 2Gv 3Gv Gd Ap'.split())
REF=re.compile(r'(?<!\w)((?:[123]\s*)?[A-Z][a-zA-Z]{0,4})\s*(\d{1,3})\s*[, :]\s*(\d{1,3}[a-z]?(?:\s*[-–.]\s*\d{1,3}[a-z]?)*(?:\s*[,;]\s*\d{1,3}[a-z]?(?:\s*[-–.]\s*\d{1,3}[a-z]?)*)*)')
GREF=re.compile(r'\b(Mt|Mc|Lc|Gv)\s*(\d{1,2})\s*[, :]\s*(\d{1,2}[a-z]?(?:\s*[-–.]\s*\d{1,2}[a-z]?)*)',re.I)
HEADS={'prima lettura','seconda lettura','salmo responsoriale','vangelo','acclamazione al vangelo','sulle offerte','antifona alla comunione','dopo la comunione','colletta','antifona'}

def today(): return datetime.now(ROME).date()
def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',s.lower()).encode('ascii','ignore').decode()))
def refkey(s):
    return re.sub(r'\s+','',s.lower()).replace('–','-').replace(':',',')
def date_url(d): return CEI+'?data-liturgia='+d.strftime('%Y%m%d')
def soup(html): return BeautifulSoup(html,'html.parser')
ALLOWED_HOSTS={'www.chiesacattolica.it','chiesacattolica.it','www.cercoiltuovolto.it','cercoiltuovolto.it','www.famigliacristiana.it','famigliacristiana.it'}
def allowed_url(url, hosts=ALLOWED_HOSTS):
    try:
        p=urlparse(url)
        return p.scheme=='https' and p.hostname in hosts and not p.username and not p.password and p.port in (None,443)
    except (TypeError,ValueError): return False

def fetch(client,url):
    initial=urlparse(url).hostname
    family={initial, initial.removeprefix('www.'), 'www.'+initial.removeprefix('www.')} if initial in ALLOWED_HOSTS else set()
    for _ in range(5):
        if not allowed_url(url,family): raise ValueError('Indirizzo esterno non consentito')
        with client.stream('GET',url,follow_redirects=False) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers.get('location','')); continue
            r.raise_for_status()
            data=bytearray()
            for chunk in r.iter_bytes():
                data.extend(chunk)
                if len(data)>8_000_000: raise ValueError('Pagina troppo grande')
            return soup(bytes(data).decode(r.encoding or 'utf-8',errors='replace'))
    raise ValueError('Troppi reindirizzamenti')
def clean(s): return ' '.join(s.split())
def lines(node): return [clean(t) for t in node.stripped_strings if clean(t)]
def excerpt(s,n=20): return ' '.join(s.split()[:n])+('…' if len(s.split())>n else '')

LITURGICAL_COLORS = {'verde','viola','bianco','rosso','rosa','nero'}

def liturgical_color(rows):
    # Only the explicit CEI field before the first reading, not mentions in scripture.
    header=[]
    for row in rows:
        if norm(row) in {'prima lettura','seconda lettura','vangelo','salmo responsoriale'}: break
        header.append(row)
    m=re.search(r'\bcolore\s+liturgico\s*[:–-]?\s*(verde|viola|bianco|rosso|rosa|nero)\b',' '.join(header),re.I)
    return m.group(1).lower() if m else None


def exact_reading(chunk, kind):
    """Extract the actual lectionary text, including source incipit and conclusion.
    Never retrieve adjacent Bible verses or infer missing text from the citation.
    """
    ref=None; pos=last=-1; metadata_open=False
    psalm=kind=='salmo responsoriale'
    for j,x in enumerate(chunk[:16]):
        ps=re.fullmatch(r'(?:Dal\s+|Da\s+)?(Sal\s+\d+(?:\s*\(\d+\))?)',x,re.I) if psalm else None
        m=REF.search(x)
        if ps:
            ref=clean(ps.group(1)); pos=last=j
            if j+1<len(chunk) and re.fullmatch(r'\(\d+\)',chunk[j+1]):
                ref+=' '+chunk[j+1]; last=j+1
            break
        if not m or (kind=='vangelo' and m.group(1) not in {'Mt','Mc','Lc','Gv'}): continue
        # The primary citation may be split across links and include NV / Greek
        # alternate numbering. Keep the primary reference, not the Greek cross-reference.
        segment=x[m.start():]
        meta=re.search(r'\s*(?:\(NV\)|\[\s*gr\.)',segment,re.I)
        if meta:
            suffix=segment[meta.start():]
            metadata_open='[' in suffix and ']' not in suffix
            segment=segment[:meta.start()]
        if not re.fullmatch(r'[123]?\s*[A-Za-z]+\s*\d[\dabc.,;: –-]*',segment.strip()): continue
        ref=clean(segment);pos=last=j
        for k in range(j+1,min(len(chunk),j+18)):
            part=chunk[k].strip()
            if metadata_open:
                last=k
                if ']' in part: metadata_open=False
                continue
            if re.match(r'^(?:\(NV\)|\[\s*gr\.)',part,re.I):
                metadata_open='[' in part and ']' not in part
                last=k;continue
            if re.fullmatch(r'[.,;:–-]',part) or re.fullmatch(r'[.,;:–-]\s*\d[\dabc.,;: –-]*',part) or (ref[-1:] in '.,;:–-' and re.fullmatch(r'\d[\dabc.,;: –-]*',part)):
                ref+=part;last=k
            else: break
        break
    if not ref or metadata_open or ref[-1:] in '.,;:–-': raise ValueError('Riferimento CEI non verificabile: '+kind)
    intro_re=r'^(?:Dal|Dalla|Dagli|Dalle|Da)\s'
    introduction=next((x for x in chunk[:pos] if re.match(intro_re,x,re.I)), '')
    body=chunk[last+1:]
    if not psalm and not introduction and body and re.match(intro_re,body[0],re.I):
        introduction=body.pop(0)
    if psalm: introduction=' '.join(chunk[:pos+1]) if re.match(r'^(?:Da|Dal)\s', ' '.join(chunk[:pos+1]),re.I) else ''
    if psalm and not introduction: introduction='Dal '+ref
    if not psalm and not introduction: raise ValueError('Introduzione liturgica assente: '+kind)
    if not body: raise ValueError('Testo liturgico assente: '+kind)
    # Source whitespace is presentational; do not rewrite words, punctuation,
    # accents or the liturgical opening. Keep paragraph/verse line boundaries.
    content='\n'.join(body)
    closing=''
    if not psalm:
        formula='Parola del Signore' if kind=='vangelo' else 'Parola di Dio'
        end=re.search(r'(?m)(?:^|(?<=\s))('+formula+r'\.?)(?=\s|$)',content)
        if not end: raise ValueError('Formula conclusiva CEI assente: '+kind)
        closing=end.group(1);content=content[:end.start()].strip()
    if len(content.split())<3 or re.search(r'display\s+subtitle|if\s+di\s+controllo|grandezza\s+testo',content,re.I):
        raise ValueError('Testo liturgico non verificabile: '+kind)
    return ref, introduction, content, closing, pos

def parse_cei(doc,d):
    # Verify date in the liturgical content or document title, never the header's current date alone.
    h=next((x for x in doc.find_all(['h1','h2','h3']) if norm(x.get_text(' ',strip=True))=='messa del giorno'),None)
    if h is None: raise ValueError('Messa del giorno assente')
    expected=f'{d.day} {MONTHS[d.month-1]} {d.year}'
    title=norm(doc.title.get_text(' ',strip=True)) if doc.title else ''
    before=' '.join(norm(str(x)) for x in list(h.previous_elements)[:35] if isinstance(x,str))
    if expected not in title and expected not in before: raise ValueError('Data CEI non confermata')
    rows=[clean(str(x)) for x in h.next_elements if isinstance(x,str) and not isinstance(x,Comment) and x.parent.name not in {'script','style'} and clean(str(x))]
    rows=[row for row in rows if not re.search(r'display\s+subtitle|if\s+di\s+controllo|^grandezza\s+testo$',row,re.I)]
    if rows and norm(rows[0])=='messa del giorno': rows=rows[1:]
    # Only use a real liturgical observance, not accessibility or navigation labels
    # (e.g. "Grandezza Testo") accidentally scraped from the CEI page.
    header_rows=[]
    for row in rows:
        if norm(row) in {'prima lettura','seconda lettura','salmo responsoriale','vangelo'}:
            break
        header_rows.append(row)
    observance=re.compile(r'\b(?:domenica|solennit[aà]|festa|memoria|feria|settimana\s+di\s+(?:avvento|quaresima|pasqua)|(?:sant(?:[oaie])?|beat[oaie])\b)', re.I)
    celebration=next((x for x in header_rows if len(x)<160 and observance.search(x) and norm(x) not in HEADS), 'La Parola del Giorno')
    result=[]; evidence=''
    for i,label in enumerate(rows):
        if norm(label) not in {'prima lettura','seconda lettura','salmo responsoriale','vangelo'}: continue
        if any(r['kind']==label.lower() for r in result): continue
        end=next((j for j in range(i+1,len(rows)) if norm(rows[j]) in HEADS),len(rows))
        chunk=rows[i+1:end]
        kind=norm(label)
        ref,introduction,content,closing,pos=exact_reading(chunk,kind)
        book=re.sub(r'\s+','',re.match(r'([123]?\s*[A-Za-z]+)',ref).group(1))
        if kind=='vangelo': evidence=clean(content)
        testament='Nuovo Testamento' if book in NT else 'Antico Testamento'
        heading=next((x for x in chunk[:pos] if 3<=len(x.split())<=18 and not re.match(r'^(?:Dal|Dalla|Dagli|Dalle|Da)\b',x,re.I)), '')
        summary,summary_kind=brief(ref,content,heading)
        item=dict(kind=kind,label=label,reference=ref,testament=testament,text='',url=date_url(d),summary=summary,summary_kind=summary_kind)
        if FULL_CEI:
            item.update(text=content,introduction=introduction,closing=closing,liturgical_text_version=CEI_TEXT_VERSION,liturgical_text_date=d.isoformat(),liturgical_text_reference=ref)
        result.append(item)
    if not any(x['kind']=='prima lettura' for x in result) or not evidence or not any(x['kind']=='vangelo' for x in result): raise ValueError('Letture incomplete')
    return dict(date=d.isoformat(),celebration=celebration,liturgical_color=liturgical_color(rows),readings=result,source=date_url(d)), evidence

def article_body(doc):
    title=doc.find('h1')
    if not title or 'epicoco' not in norm(title.get_text(' ',strip=True)): return None
    node=doc.select_one('.td-post-content, .tdb_single_content .tdb-block-inner, .entry-content, .post-content') or doc.find('article')
    if node is None: return None
    # Use real content only; ignore navigation, related posts, ads and tags.
    for x in node.select('script,style,nav,aside,.td-a-ad,.td-post-sharing,.td_block_related_posts,.td-post-source-tags'):
        x.decompose()
    text='\n'.join(lines(node))
    # New format: the displayed Gospel is NOT the commentary. Older format: comment before Gospel.
    after=re.search(r'Fonte\s*:\s*Chiesa Cattolica',text,re.I)
    gospel_end=re.search(r'Parola del Signore\.?',text,re.I)
    old=re.search(r'LEGGI IL BRANO DEL VANGELO',text,re.I)
    if old: body=text[:old.start()]
    elif after: body=text[after.end():]
    elif gospel_end: body=text[gospel_end.end():]
    else: return None  # unknown layout -> no unsafe guess
    body=re.split(r'\b(?:Autore\s*:|A\s+utore\s*:|LEGGI LA PREGHIERA|Seguici anche|Tutti i commenti al Vangelo|Articolo precedente|PAGINA FACEBOOK)\b',body,flags=re.I)[0]
    body=clean(body)
    return body if len(body.split())>=35 else None

def matches(body,gospel):
    # Compare the commentary itself (not the copied Gospel, tags or title).
    # Conservative heuristic: require a long contiguous sequence of matching words
    # and at least two distinct matching windows. This is not semantic proof.
    a=norm(body).split(); b=norm(gospel).split()
    if len(a)<35 or len(b)<12: return False
    blocks=SequenceMatcher(None,a,b,autojunk=False).get_matching_blocks()
    return any(x.size>=9 for x in blocks) or sum(x.size for x in blocks if x.size>=5)>=13

def gospel_refs(s):
    # A spaced dash preceding the date or heading is not a verse range.
    s=re.split(r'\s+[-–—]\s+(?=\D|\d{1,2}\s+[A-Za-z])',s,maxsplit=1)[0]
    return [refkey(m.group(1)+' '+m.group(2)+','+m.group(3)) for m in GREF.finditer(s)]

def has_reference(doc,ref):
    key=refkey(ref)
    for tag in doc.find_all(['a','h2','h3','p','strong']):
        s=tag.get_text(' ',strip=True)
        if len(s)>170: continue
        if key in gospel_refs(s): return True
    return False

def safe_ep(url):
    return allowed_url(url,{'www.cercoiltuovolto.it','cercoiltuovolto.it'}) and 'epicoco' in urlparse(url).path.lower() and not urlparse(url).path.startswith('/tag/')

def safe_fc(url):
    """Only original Epicoco pages on the publisher's secure domain."""
    return (allowed_url(url,{'www.famigliacristiana.it','famigliacristiana.it'})
            and urlparse(url).path.startswith('/riflessioni/epicoco-parola-del-giorno/')
            and not urlparse(url).query and not urlparse(url).fragment)

# Preverified original pages: only reference URLs, no article text.
FC_VERIFIED = {
    '2026-11-24': ('Lc 21,5-11', FC+'/lamore-che-abbiamo-dato-ci-sopravvivra-24-novembre-uksv4fud'),
    '2026-11-25': ('Lc 21,12-19', FC+'/dio-si-prende-cura-di-noi-mentre-siamo-nella-tempesta-25-novembre-uksv4fud'),
    '2026-11-26': ('Lc 21,20-28', FC+'/il-signore-non-ci-lascia-soli-nel-buio-26-novembre-uksv4fud'),
}

def fc_matches(doc,d,ref):
    """Exact liturgical day, year, author and Gospel reference: no text copied."""
    h=doc.find('h1')
    if not h or f'{d.day} {MONTHS[d.month-1]}' not in norm(h.get_text(' ',strip=True)):
        return False
    content=norm(doc.get_text(' ',strip=True))
    return (f'{d.day} {MONTHS[d.month-1]} {d.year}' in content
            and 'don luigi maria epicoco' in content
            and has_reference(doc,ref))

def fc_article_text(doc):
    """Extract the original commentary paragraphs, without site chrome."""
    article=doc.select_one('article.article-opinion main.article-content .article-body')
    if article is None:
        return None
    paragraphs=[]
    for p in article.select('p'):
        if p.find_parent('div',class_='article-body') is not article:
            continue
        para=clean(p.get_text(' ',strip=True))
        if para:
            paragraphs.append(para)
    text='\n\n'.join(paragraphs)
    return text if len(paragraphs)>=3 and 600<=len(text)<=15000 else None


# Reviewed archive URLs: the date is checked against the actual publisher page again.
FC_ARCHIVE_SEEDS = {
    'mt17,10-13': [('2025-12-13',FC+'/la-vera-luce-ci-guida-anche-al-buio-12-dicembre-2025-tjp8vzdu')],
    'mt21,23-27': [('2024-12-16',FC+'/disfattismo-e-superbia-sono-i-veri-ostacoli-al-dialogo-con-dio-oepmy28t')],
}
DATE_WORDS=re.compile(r'\b(\d{1,2})\s+('+'|'.join(MONTHS)+r')\s+(\d{4})\b',re.I)
def text_dates(s):
    out=[]
    for m in DATE_WORDS.finditer(s):
        try: out.append(date(int(m[3]),MONTHS.index(m[2].lower())+1,int(m[1])))
        except ValueError: pass
    return out

def fc_article_dates(doc,ref):
    """Liturgical day and original publication day, not the site's current header or modified date."""
    article=doc.select_one('article.article-opinion') or doc.find('article')
    if article is None: return None,None
    published=None
    meta=doc.select_one('meta[property="article:published_time"],meta[itemprop="datePublished"]')
    if meta:
        try: published=date.fromisoformat(meta.get('content','')[:10])
        except ValueError: pass
    if published is None:
        for tag in article.select('time'):
            try: published=date.fromisoformat(tag.get('datetime','')[:10]);break
            except ValueError: pass
    if published is None:
        for line in lines(article):
            if 'aggiornamento' not in line.lower() and re.search(r'\d{1,2}:\d{2}',line):
                dates=text_dates(line)
                if dates: published=dates[0];break
    # Prefer the liturgical day printed alongside the exact Gospel reference.
    for line in lines(article):
        if refkey(ref) in gospel_refs(line):
            dates=text_dates(line)
            if dates: return dates[0],published
    # Related official daily Gospel link explicitly identifies the liturgical date.
    for a in article.find_all('a',href=True)+doc.find_all('a',href=True):
        if '/fede-spiritualita/vangelo-del-giorno/' not in a['href']: continue
        if not allowed_url(urljoin(FC,a['href']),{'www.famigliacristiana.it','famigliacristiana.it'}): continue
        label=a.get_text(' ',strip=True)
        dates=text_dates(label) or text_dates(a['href'].replace('-',' '))
        if dates and published and abs((dates[0]-published).days)<=1: return dates[0],published
    h=article.find('h1') or doc.find('h1')
    dates=text_dates(h.get_text(' ',strip=True)) if h else []
    if dates and (published is None or abs((dates[0]-published).days)<=1): return dates[0],published
    return None,published

def fc_result(doc,d,ref,url,archive=False,expected=None):
    if not safe_fc(url) or not has_reference(doc,ref): return None
    article=doc.select_one('article.article-opinion') or doc.find('article')
    if article is None or 'don luigi maria epicoco' not in norm(article.get_text(' ',strip=True)): return None
    lit,pub=fc_article_dates(doc,ref)
    if lit is None and not archive and fc_matches(doc,d,ref):
        # Older templates have no machine-readable date, but the article itself
        # must contain the full date and the title the corresponding day/month.
        if d in text_dates(article.get_text(' ',strip=True)) and (pub is None or abs((d-pub).days)<=1): lit=d
    if lit is None and archive and expected and pub and abs((expected-pub).days)<=1:
        # A reviewed candidate is accepted only with source date evidence.
        if expected in text_dates(doc.get_text(' ',strip=True)): lit=expected
    if lit is None or (archive and (lit.year>=d.year or lit>=d)) or (not archive and lit!=d): return None
    if pub and pub>d and archive: return None
    body=fc_article_text(doc)
    if not body: return None
    return dict(status='matched',author='don Luigi Maria Epicoco',reference=ref,url=url,source='Famiglia Cristiana',
                archived=archive,text=body,comment_date=lit.isoformat(),published_date=pub.isoformat() if pub else None,
                permission='Riproduzione autorizzata secondo quanto comunicato dal gestore dell’app',
                method='Data liturgica e riferimento evangelico verificati sulla pagina originale')

def gospel_verses(ref):
    """Expand simple, single-chapter Gospel references for comparison only."""
    m=re.fullmatch(r'(Mt|Mc|Lc|Gv)\s*(\d{1,2})\s*,\s*(\d{1,3}(?:-\d{1,3})?(?:[.;]\d{1,3}(?:-\d{1,3})?)*)',ref.strip(),re.I)
    if not m: return set()
    verses=set()
    for part in re.split(r'[.;]',m[3]):
        start,_,end=part.partition('-')
        lo=int(start); hi=int(end or start)
        if not 1<=lo<=hi<=200: return set()
        verses.update((m[1].lower(),int(m[2]),n) for n in range(lo,hi+1))
    return verses

# Manually checked publisher URL for the main passage of the third Sunday of Advent B.
FC_RELATED_SEEDS={
    'gv1,6-8.19-28': [('2025-01-02','Gv 1,19-28',FC+'/riconoscersi-segno-e-non-fine-per-una-vita-autentica-dffx7ews')],
}

def overlap_score(target,original):
    a,b=gospel_verses(target),gospel_verses(original)
    if not a or not b: return 0
    return len(a&b)/len(a|b)

def archive_priority(comment,ref):
    if not comment: return (0,0,'')
    original=comment.get('source_reference',comment.get('reference',''))
    exact=refkey(original)==refkey(ref)
    return (3 if exact else 2 if comment.get('match_kind')=='overlap' else 1,
            1 if exact else overlap_score(ref,original),comment.get('comment_date',''))

def find_fc_general(d,ref,existing=None):
    """Last resort: a genuinely published meditation, never attributed to the
    selected Gospel when its reference differs. Prefer relevant themes."""
    stop=set('della delle degli dello nella nelle nello dalla dalle dalla alla alle allo come quando questo questa quello quella sono essere anche dalla della giorno vangelo gesu signore dio dice ogni tutto tutti fatto fare loro nostro nella quello'.split())
    def words(value):
        return {w for w in norm(value).split() if len(w)>=5 and w not in stop}
    target=brief(ref)[0]
    try:
        card=json.loads((ROOT/'site'/'data'/(d.isoformat()+'.json')).read_text(encoding='utf-8'))
        target+=' '+next((r.get('summary','') for r in card.get('readings',[]) if r.get('kind')=='vangelo'),'')
    except (OSError,ValueError,TypeError): pass
    tokens=words(target)
    options=[]
    if existing and archived_fc(existing,d,ref):
        options.append(((0,False,existing['comment_date']),existing))
    for p in (ROOT/'site'/'data').glob('????-??-??.json'):
        try:
            card=json.loads(p.read_text(encoding='utf-8')); c=card.get('comment',{})
            if c.get('status')!='matched' or c.get('source')!='Famiglia Cristiana' or not safe_fc(c.get('url','')) or not c.get('text'): continue
            original=c.get('source_reference',c.get('reference',''))
            day=c.get('comment_date') or (card['date'] if not c.get('archived') else None)
            if not day or date.fromisoformat(day)>=d or not original: continue
            exact=refkey(ref)==refkey(original)
            overlap=overlap_score(ref,original)
            kind='exact' if exact else 'overlap' if overlap>=0.25 else 'general'
            candidate=dict(c,reference=ref,source_reference=original,comment_date=day,archived=True,match_kind=kind)
            common=len(tokens & words(c['text']))
            rank=(common,original.split()[0]==ref.split()[0],day)
            options.append((rank,candidate))
        except (OSError,ValueError,TypeError,KeyError,IndexError): continue
    return max(options,key=lambda pair:(archive_priority(pair[1],ref)[:2],pair[0]),default=(None,None))[1]

def find_fc_related(client,d,ref,existing=None):
    """Use a real authorized reflection on an overlapping passage; otherwise a
    clearly separate thematic reflection, never claim that it covers today's Gospel."""
    best=None
    for day,original,url in FC_RELATED_SEEDS.get(refkey(ref),[]):
        if date.fromisoformat(day)>=d: continue
        try:
            candidate=fc_result(fetch(client,url),d,original,url,archive=True,expected=date.fromisoformat(day))
            if candidate and overlap_score(ref,original)>0:
                candidate.update(reference=ref,source_reference=original,match_kind='overlap')
                best=candidate
        except Exception as exc: LOG.info('FC related seed %s: %s',url,exc)
    # Reuse known, verified FC articles stored locally, including from earlier
    # days of this year. Preserve the source date instead of the card date.
    for p in (ROOT/'site'/'data').glob('????-??-??.json'):
        try:
            card=json.loads(p.read_text(encoding='utf-8')); c=card.get('comment',{})
            if c.get('source')!='Famiglia Cristiana' or c.get('status')!='matched' or not safe_fc(c.get('url','')) or not c.get('text'): continue
            original=c.get('source_reference',c.get('reference',''))
            original_day=c.get('comment_date') or (card['date'] if not c.get('archived') else None)
            if not original_day or date.fromisoformat(original_day)>=d: continue
            score=overlap_score(ref,original)
            if refkey(original)==refkey(ref): kind='exact'
            elif score>=0.25: kind='overlap'
            else: continue
            candidate=dict(c,reference=ref,source_reference=original,comment_date=original_day,archived=True,match_kind=kind)
            if archive_priority(candidate,ref)>archive_priority(best,ref): best=candidate
        except (OSError,ValueError,TypeError,KeyError): continue
    if existing and archived_fc(existing,d,ref) and archive_priority(existing,ref)[0]>=2 and archive_priority(existing,ref)>archive_priority(best,ref):
        best=existing
    return best

def current_fc(comment,d):
    return isinstance(comment,dict) and comment.get('status')=='matched' and comment.get('source')=='Famiglia Cristiana' and safe_fc(comment.get('url','')) and bool(comment.get('text')) and not comment.get('archived') and comment.get('comment_date')==d.isoformat()

def archived_fc(comment,d,ref):
    if not isinstance(comment,dict): return False
    try: day=date.fromisoformat(comment.get('comment_date',''))
    except (ValueError,TypeError): return False
    return (comment.get('status')=='matched' and comment.get('source')=='Famiglia Cristiana' and safe_fc(comment.get('url',''))
            and bool(comment.get('text')) and refkey(comment.get('reference',''))==refkey(ref) and day<d and (not comment.get('source_reference') or refkey(comment['source_reference'])==refkey(ref) or (comment.get('match_kind')=='overlap' and overlap_score(ref,comment['source_reference'])>=0.25) or (comment.get('match_kind')=='general' and bool(comment.get('source_reference')))))

def local_fc_archive(d,ref):
    """Reuse previously verified original publisher articles, preserving their date."""
    for p in (ROOT/'site'/'data').glob('????-??-??.json'):
        try:
            comment=json.loads(p.read_text(encoding='utf-8')).get('comment',{})
            if archived_fc(comment,d,ref):
                yield dict(comment,archived=True,reference=ref)
        except (OSError,ValueError,TypeError): continue

def fc_sitemap_urls(client,d):
    """Bounded discovery from the publisher's public sitemap, not an external proxy."""
    root='https://www.famigliacristiana.it'
    allowed={'www.famigliacristiana.it','famigliacristiana.it'}
    maps=[root+'/sitemap.xml']
    try:
        # robots.txt is plain text; fetch applies the same host and size restrictions.
        robots=fetch(client,root+'/robots.txt').get_text()
        maps.extend(re.findall(r'(?im)^sitemap:\s*(https://[^\s]+)',robots))
    except Exception: pass
    seen=set(); found=set(); depth=0
    while maps and depth<24:
        url=maps.pop(0)
        if url in seen or not allowed_url(url,allowed): continue
        seen.add(url);depth+=1
        try: doc=fetch(client,url)
        except Exception: continue
        for item in doc.find_all('sitemap'):
            loc=item.find('loc')
            if not loc: continue
            link=loc.get_text(strip=True)
            if allowed_url(link,allowed) and link not in seen: maps.append(link)
        # Prioritize the relevant year's dated/monthly maps over unrelated maps.
        maps.sort(key=lambda u: (not any(str(d.year-i) in u for i in range(1,5)),not any(s in u.lower() for s in ('article','news','sitemap')),u))
        for item in doc.find_all('url'):
            loc=item.find('loc')
            if not loc: continue
            link=loc.get_text(strip=True)
            if not safe_fc(link) or link in found: continue
            found.add(link)
            dates=text_dates(urlparse(link).path.replace('-',' '))
            if dates and dates[0].year<d.year:
                delta=abs((dates[0].month-d.month)*31+dates[0].day-d.day)
                if min(delta,372-delta)<=45: yield link,dates[0]
            elif not dates:
                last=item.find('lastmod')
                try: changed=date.fromisoformat(last.get_text(strip=True)[:10])
                except (AttributeError,ValueError): continue
                delta=abs((changed.month-d.month)*31+changed.day-d.day)
                if changed.year<d.year and min(delta,372-delta)<=45: yield link,None

def find_fc_archive(client,d,ref,existing=None):
    best=max((c for c in local_fc_archive(d,ref) if archive_priority(c,ref)[0]==3),key=lambda c:c['comment_date'],default=None)
    if existing and archived_fc(existing,d,ref) and archive_priority(existing,ref)[0]==3 and (best is None or existing['comment_date']>best['comment_date']):
        best=dict(existing,archived=True)
    for day,url in FC_ARCHIVE_SEEDS.get(refkey(ref),[]):
        expected=date.fromisoformat(day)
        if expected.year>=d.year or (best and day<=best['comment_date']): continue
        try:
            result=fc_result(fetch(client,url),d,ref,url,archive=True,expected=expected)
            if result and (not best or result['comment_date']>best['comment_date']): best=result
        except Exception as exc: LOG.info('FC archive seed %s: %s',url,exc)
    # A verified previous-year match is retained until the daily article appears.
    # Avoid repeatedly downloading a large archive once a usable match exists.
    if best: return best
    # For verified overlapping passages, avoid re-scanning the full sitemap on every refresh.
    related=find_fc_related(client,d,ref,existing=existing)
    if related and archive_priority(related,ref)[0]==3: return related
    if related and refkey(ref) in FC_RELATED_SEEDS: return related
    try:
        candidates=list(fc_sitemap_urls(client,d))
        candidates.sort(key=lambda pair:(pair[1] or date.min,pair[0]),reverse=True)
        for url,expected in candidates[:36]:
            try:
                result=fc_result(fetch(client,url),d,ref,url,archive=True)
                if result and (not best or result['comment_date']>best['comment_date']): best=result
            except Exception as exc: LOG.info('FC archive article %s: %s',url,exc)
    except Exception as exc: LOG.info('FC archive unavailable: %s',exc)
    return best or related or find_fc_general(d,ref,existing=existing)

def find_fc_comment(client,d,ref,existing_url=None):
    """Retrieve original source URL, not the protected commentary itself."""
    if not re.fullmatch(r'(?:Mt|Mc|Lc|Gv)\s*\d{1,2}\s*,\s*\d{1,2}[a-z]?(?:\s*[-–.]\s*\d{1,2}[a-z]?)*',ref):
        return None
    candidates=[existing_url] if existing_url and safe_fc(existing_url) else []
    verified=FC_VERIFIED.get(d.isoformat())
    if verified and refkey(verified[0])==refkey(ref):
        candidates.append(verified[1])
    try:
        index=fetch(client,FC)
        day=f'{d.day}-{MONTHS[d.month-1]}'
        for a in index.find_all('a',href=True):
            url=urljoin(FC+'/',a['href'])
            if safe_fc(url) and day in urlparse(url).path:
                candidates.append(url)
    except Exception as exc:
        LOG.info('FC listing unavailable: %s',exc)
    seen=set()
    for url in candidates[:20]:
        if url in seen or not safe_fc(url):
            continue
        seen.add(url)
        try:
            page=fetch(client,url)
            result=fc_result(page,d,ref,url)
            if result: return result
        except Exception as exc:
            LOG.info('FC article %s: %s',url,exc)
    return None

def get_candidates(client,d,ref):
    slug=f'{d.day}-{MONTHS[d.month-1]}-{d.year}'
    yield EP+'don-luigi-maria-epicoco-commento-al-vangelo-del-'+slug+'/'
    # WordPress search by exact scripture and author, then the scripture tag archive.
    query='Epicoco '+ref
    try:
        r=client.get(EP+'wp-json/wp/v2/search',params={'search':query,'per_page':20}); r.raise_for_status()
        for x in r.json():
            url=x.get('url','')
            if safe_ep(url): yield url
    except Exception as exc: LOG.info('WP search: %s',exc)
    tag=re.sub(r'[^a-z0-9]+','-',ref.lower()).strip('-')
    for path in (f'tag/{tag}/',f'tag/{tag}/page/2/',f'tag/{tag}/page/3/', '?'+urlencode({'s':query})):
        try:
            doc=fetch(client,EP+path)
            seen=set()
            for a in doc.find_all('a',href=True):
                url=urljoin(EP,a['href'])
                if safe_ep(url) and url not in seen and 'epicoco' in norm(a.get_text(' ',strip=True)):
                    seen.add(url); yield url
        except Exception as exc: LOG.info('Archive search: %s',exc)

def find_comment(client,d,ref,gospel):
    if not re.fullmatch(r'(?:Mt|Mc|Lc|Gv)\s*\d{1,2}\s*,\s*\d{1,2}[a-z]?(?:\s*[-–.]\s*\d{1,2}[a-z]?)*',ref):
        return dict(status='pending',reference=ref,message='Riferimento evangelico complesso: nessun abbinamento automatico sicuro.')
    publisher=find_fc_comment(client,d,ref)
    if publisher: return publisher
    archive=find_fc_archive(client,d,ref)
    if archive: return archive
    # Individually reviewed source, also revalidated when reachable.
    manual={'mt12,46-50':'https://www.cercoiltuovolto.it/vangelo-del-giorno-martedi-24-luglio-2018-don-luigi-maria-epicoco/?amp=1'}
    seen=set(); attempts=0
    from itertools import chain
    candidates=iter(get_candidates(client,d,ref))
    first=next(candidates,None)
    for url in chain([first], [manual.get(refkey(ref))],candidates):
        if not url or url in seen or not safe_ep(url): continue
        seen.add(url); attempts+=1
        if attempts>12: break
        try:
            doc=fetch(client,url); body=article_body(doc)
            if body and has_reference(doc,ref) and matches(body,gospel):
                return dict(status='matched',author='don Luigi Maria Epicoco',reference=ref,url=url,source='Cerco il Tuo volto',archived=url!=first,text=body if FULL_EP else '',preview='' if FULL_EP else excerpt(body,18),method='Riferimento esatto e confronto testuale del commento')
        except Exception as exc: LOG.info('Candidate %s: %s',url,exc)
    return dict(status='pending',reference=ref,message='Nessuna meditazione con corrispondenza sufficientemente verificabile. Nuovo tentativo automatico.')

def read_cache(d):
    DB.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(DB) as con:
        con.execute('CREATE TABLE IF NOT EXISTS days (day TEXT PRIMARY KEY, ts REAL, data TEXT)')
        row=con.execute('SELECT ts,data FROM days WHERE day=?',(d.isoformat(),)).fetchone()
    return (row[0],json.loads(row[1])) if row else (0,None)
def save_cache(d,data):
    with sqlite3.connect(DB) as con:
        con.execute('INSERT OR REPLACE INTO days VALUES (?,?,?)',(d.isoformat(),time.time(),json.dumps(data,ensure_ascii=False)))
def refresh(d):
    ts,cached=read_cache(d)
    ttl=12*3600 if cached and current_fc(cached['comment'],d) else 1800
    if cached and time.time()-ts<ttl and (not FULL_CEI or all(verified_cei_reading(r,d.isoformat()) for r in cached.get('readings',[]))): return cached
    try:
        with httpx.Client(timeout=httpx.Timeout(8,connect=5),headers={'User-Agent':'DueTestamenti/2.0 (personal liturgy reader; respectful cached requests)'}) as client:
            result,gospel=parse_cei(fetch(client,date_url(d)),d)
            ref=next(x['reference'] for x in result['readings'] if x['kind']=='vangelo')
            result['comment']=find_comment(client,d,ref,gospel)
        result['updated_at']=datetime.now(ROME).isoformat(); result['stale']=False
        save_cache(d,result); return result
    except Exception as exc:
        LOG.warning('Refresh %s: %s',d,exc)
        if cached: return dict(cached,stale=True)
        seed=ROOT/'verified_example.json'
        if seed.exists():
            sample=json.loads(seed.read_text())
            if sample['date']==d.isoformat(): return dict(sample,stale=True)
        raise RuntimeError('Fonti temporaneamente non disponibili. Riprova tra poco.') from exc
