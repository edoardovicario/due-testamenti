"""Original previews and validation of authorized official CEI lectionary texts."""
import re
import unicodedata
import os
import logging
import threading
from functools import lru_cache

VERSION=3
CEI_TEXT_VERSION=1
PREVIEW_VERSION=1

def key(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKD', s.lower()).encode('ascii','ignore').decode())

SUMMARIES = {
    "Ger 23,5-8": "Geremia annuncia che dalla stirpe di Davide nascerà un re giusto. Il Signore ricondurrà il suo popolo dalle terre in cui era stato disperso.",
    "Mt 1,18-24": "Giuseppe pensa di lasciare Maria in segreto. In sogno un angelo gli rivela l’origine del bambino e Giuseppe accoglie Maria nella sua casa.",
    "Gdc 13,2-7.24-25a": "Un angelo annuncia alla moglie di Manòach che avrà un figlio consacrato a Dio. Nasce Sansone, che inizierà a liberare Israele dai Filistei.",
    "Lc 1,5-25": "Nel tempio Gabriele annuncia a Zaccaria che Elisabetta avrà un figlio, Giovanni. Zaccaria dubita e rimane muto fino al compimento della promessa.",
    "2Sam 7,1-5.8b-12.14a.16": "Davide vuole costruire una casa per il Signore. Per mezzo di Natan, Dio gli promette che sarà lui a dare stabilità alla casa di Davide e al suo regno.",
    "Sal 88 (89)": "Il salmista canta l’amore fedele del Signore e ricorda la promessa fatta a Davide di rendere stabile il suo trono per tutte le generazioni.",
    "Rm 16,25-27": "Paolo rende gloria a Dio per il suo progetto, rimasto a lungo nascosto e ora rivelato a tutti i popoli attraverso l’annuncio di Gesù Cristo.",
    "Ct 2,8-14": "La giovane riconosce la voce dell’amato che arriva saltando sui monti. È finito l’inverno e lui la invita a uscire con lui tra i fiori e le viti in fiore.",
    "1Sam 1,24-28": "Anna porta il piccolo Samuele al santuario di Silo. Ricorda a Eli la preghiera con cui aveva chiesto quel figlio e lo affida al Signore per tutta la vita.",
    "Is 63,16b-17.19b;64,2-7": "Isaia si rivolge a Dio come a un padre e gli chiede di tornare vicino al suo popolo. Riconosce le colpe di Israele e ricorda che tutti sono nelle mani di Dio come l’argilla in quelle del vasaio.",
    "1Cor 1,3-9": "Paolo ringrazia Dio per i doni ricevuti dalla comunità di Corinto. Incoraggia i cristiani ad attendere la venuta di Gesù con fiducia, ricordando che Dio li sostiene ed è fedele.",
    "Mc 13,33-37": "Gesù racconta di un uomo che parte per un viaggio e affida la sua casa ai servi, chiedendo al portiere di vigilare. Invita tutti a restare pronti, perché nessuno sa quando il padrone tornerà.",
    "Zc 2,14-17": "Il profeta invita Gerusalemme a gioire: Dio promette di abitare in mezzo al suo popolo e di accogliere anche genti lontane.",
    "Lc 1,46-55": "Maria innalza il suo canto di gioia: ringrazia Dio perché guarda agli umili, rovescia i potenti e non dimentica le promesse fatte a Israele.",
    "Mt 12,46-50": "Mentre sua madre e i suoi fratelli lo cercano, Gesù indica i discepoli e spiega che la sua famiglia è fatta di chi compie la volontà del Padre.",
    "Ez 34,11-12.15-17": "Dio parla come un pastore che va in cerca delle pecore disperse, riporta a casa quelle smarrite e si prende cura delle più deboli.",
    "Ez 34,11-12": "Dio promette di cercare il suo gregge come un pastore che raduna le pecore disperse e le riporta al sicuro.",
    "Sal 22(23)": "Il salmista si affida a Dio come una pecora al proprio pastore: anche nella valle oscura trova guida, ristoro e protezione.",
    "1Cor 15,20-26.28": "Paolo annuncia che Cristo, risorto per primo, aprirà la strada alla vita per tutti. Alla fine anche la morte sarà sconfitta.",
    "Mt 25,31-46": "Gesù racconta il giudizio finale: il Re riconosce come rivolto a sé ogni gesto di cura verso chi ha fame, è straniero, malato o prigioniero.",
    "Ap 5,1-10": "Giovanni vede un libro sigillato che nessuno riesce ad aprire. Solo l’Agnello può farlo e attorno a lui esplode un canto di lode.",
    "Lc 19,41-44": "Avvicinandosi a Gerusalemme, Gesù piange sulla città: vorrebbe che riconoscesse la strada della pace, ma ne annuncia la rovina.",
    "Ap 10,8-11": "Giovanni riceve l’ordine di mangiare un piccolo libro: è dolce in bocca e amaro nello stomaco. Poi deve tornare a profetizzare.",
    "Lc 19,45-48": "Gesù entra nel tempio e manda via i venditori. Mentre insegna alla folla, i capi religiosi cercano il modo di fermarlo.",
    "Ap 14,1-3.4b-5": "Giovanni vede l’Agnello sul monte Sion insieme a coloro che gli sono rimasti fedeli. Davanti al trono risuona un canto nuovo.",
    "Ap 14,1-3": "Giovanni vede l’Agnello sul monte Sion con una moltitudine che porta il suo nome. Dal cielo si leva un canto nuovo.",
    "Lc 21,1-4": "Gesù osserva una vedova che lascia due monetine nel tesoro del tempio. Il suo piccolo dono vale più delle grandi offerte dei ricchi.",
    "Ap 14,14-19": "Giovanni vede una figura simile a un figlio d’uomo e degli angeli con falci affilate: arriva il momento della mietitura e della vendemmia della terra.",
    "Lc 21,5-11": "Mentre alcuni ammirano il tempio, Gesù annuncia che un giorno sarà distrutto. Parla di guerre e falsi messia, invitando a non lasciarsi spaventare.",
    "Ap 15,1-4": "Giovanni vede i vincitori della bestia presso un mare di cristallo. Cantano il canto di Mosè e dell’Agnello, lodando la giustizia di Dio.",
    "Lc 21,12-19": "Gesù avverte i discepoli che incontreranno arresti, tradimenti e persecuzioni. Proprio in quelle prove potranno testimoniare con coraggio.",
    "Ap 18,1-2.21-23;19,1-3.9a": "Un angelo annuncia la caduta di Babilonia e la fine del suo potere. Nel cielo risuona un canto di gioia e arriva l’invito alle nozze dell’Agnello.",
    "Lc 21,20-28": "Gesù annuncia giorni terribili per Gerusalemme e segni che sconvolgeranno il mondo. Poi invita ad alzare lo sguardo: la liberazione si avvicina.",
    "Ap 20,1-4.11-21,2": "Giovanni vede il male incatenato e il giudizio davanti al trono di Dio. Poi il mondo antico scompare e appare una Gerusalemme nuova, discesa dal cielo.",
    "Lc 21,29-33": "Gesù indica il fico: quando spuntano le foglie, si capisce che l’estate è vicina. Così i discepoli potranno riconoscere i segni del Regno.",
    "Ap 22,1-7": "Giovanni contempla un fiume d’acqua viva e l’albero della vita nella città di Dio. Non c’è più notte e una voce annuncia un ritorno ormai vicino.",
    "Lc 21,34-36": "Gesù invita i discepoli a non lasciarsi appesantire dalle preoccupazioni e dagli eccessi. Chiede di restare svegli e di pregare per affrontare ciò che verrà.",
    "Is 2,1-5": "Isaia immagina i popoli in cammino verso il monte del Signore: le spade diventano aratri e le nazioni imparano a vivere in pace.",
    "Rm 13,11-14": "Paolo invita i cristiani a svegliarsi dal sonno: la notte sta finendo e occorre abbandonare le opere delle tenebre per vivere nella luce.",
    "Mt 24,37-44": "Gesù ricorda i giorni di Noè, quando nessuno si accorse di ciò che stava per accadere. Invita a vigilare, perché il suo ritorno sorprenderà tutti.",
    "Rm 10,9-18": "Paolo spiega che la fede nasce dall’ascolto della parola di Cristo e che qualcuno deve annunciarla perché possa raggiungere ogni persona.",
    "Mt 4,18-22": "Gesù incontra alcuni pescatori sulle rive del lago e li chiama a seguirlo. Pietro, Andrea, Giacomo e Giovanni lasciano subito le reti.",
    "Is 11,1-10": "Isaia annuncia un germoglio della stirpe di Iesse: un sovrano guidato dallo Spirito porterà giustizia e una pace così profonda da riconciliare perfino gli animali.",
    "Lc 10,21-24": "Gesù ringrazia il Padre perché rivela i misteri del Regno ai piccoli. Poi dice ai discepoli che i loro occhi vedono ciò che molti avevano atteso.",
    "Is 25,6-10a": "Isaia descrive un banchetto preparato da Dio per tutti i popoli: il velo del dolore sarà tolto e perfino la morte verrà sconfitta.",
    "Mt 15,29-37": "Gesù guarisce molte persone sulla montagna e prova compassione per la folla affamata. Con pochi pani e pesci dà da mangiare a tutti.",
    "Is 26,1-6": "Il profeta immagina una città forte le cui porte si aprono ai giusti: chi confida nel Signore trova una pace stabile.",
    "Mt 7,21.24-27": "Gesù paragona chi ascolta e mette in pratica le sue parole a un uomo che costruisce la casa sulla roccia: la tempesta non riesce ad abbatterla.",
}
SUMMARIES.update({
    "Is 29,17-24": "Isaia annuncia un tempo di rinnovamento in cui ciechi e sordi potranno vedere e ascoltare. I poveri gioiranno nel Signore e gli oppressori perderanno il loro potere.",
    "Mt 9,27-31": "Due ciechi seguono Gesù chiedendogli misericordia. Dopo aver ascoltato la loro professione di fede, Gesù restituisce loro la vista.",
    "Is 30,19-21.23-26": "Isaia promette al popolo di Gerusalemme che Dio ascolterà il suo grido e gli indicherà la strada da seguire. La terra tornerà fertile e il Signore guarirà le ferite del suo popolo.",
    "Mt 9,35-38-10,1.6-8": "Gesù vede le folle smarrite e prova compassione per loro. Invita a pregare perché arrivino nuovi operai e manda i discepoli ad annunciare il Regno e a curare i malati.",
    "Is 40,1-5.9-11": "Isaia porta un annuncio di consolazione: una strada verrà preparata per il ritorno del Signore. Dio verrà con potenza e guiderà il suo popolo con la tenerezza di un pastore.",
    "2Pt 3,8-14": "Pietro spiega che il Signore non tarda a mantenere le promesse, ma offre a tutti tempo per convertirsi. Invita a vivere nella santità in attesa di un mondo rinnovato dalla giustizia.",
    "Mc 1,1-8": "Giovanni Battista predica nel deserto e invita il popolo a convertirsi attraverso il battesimo. Annuncia la venuta di qualcuno più grande di lui, che battezzerà nello Spirito Santo.",
    "Is 35,1-10": "Isaia descrive il deserto che rifiorisce e i malati che ritrovano vigore quando Dio viene a salvare il suo popolo. I liberati torneranno a Sion lungo una strada sicura, pieni di gioia.",
    "Lc 5,17-26": "Alcuni uomini calano un paralitico dal tetto per portarlo davanti a Gesù. Gesù gli perdona i peccati e lo guarisce, suscitando stupore tra i presenti.",
    "Gen 3,9-15.20": "Dopo la disobbedienza, Dio cerca Adamo ed Eva, che cercano di giustificarsi. Annuncia l’inimicizia tra il serpente e la discendenza della donna, che Adamo chiama Eva.",
    "Ef 1,3-6.11-12": "Paolo benedice Dio perché, attraverso Cristo, ha scelto i credenti prima della creazione. Li ha destinati a diventare suoi figli e a vivere per la sua gloria.",
    "Lc 1,26-38": "L’angelo Gabriele annuncia a Maria che concepirà Gesù per opera dello Spirito Santo. Maria, pur sorpresa, accoglie con fiducia il progetto di Dio.",
    "Is 40,25-31": "Isaia ricorda che Dio ha creato e sostiene l’universo senza stancarsi. Chi spera in lui ritroverà la forza anche quando le proprie energie vengono meno.",
    "Mt 11,28-30": "Gesù invita chi è stanco e oppresso ad avvicinarsi a lui per trovare riposo. Chiede di imparare dalla sua mitezza e umiltà.",
    "Is 41,13-20": "Dio rassicura Israele, piccolo e impaurito, promettendo di sostenerlo. Trasformerà il deserto in una terra ricca d’acqua e di alberi, affinché tutti riconoscano la sua opera.",
    "Mt 11,11-15": "Gesù riconosce la grandezza di Giovanni Battista, ma spiega che anche il più piccolo nel Regno dei cieli è più grande di lui. Presenta Giovanni come l’Elia atteso.",
    "Is 48,17-19": "Dio ricorda a Israele che gli insegna la via del bene. Se il popolo avesse ascoltato i suoi comandamenti, avrebbe conosciuto pace, prosperità e una discendenza numerosa.",
    "Mt 11,16-19": "Gesù paragona la sua generazione a bambini insoddisfatti che non accettano nessun invito. Le persone criticano sia l’austerità di Giovanni Battista sia la vicinanza di Gesù ai peccatori.",
    "Sal 71 (72)": "Il salmista invoca un re che governi con giustizia, difenda i poveri e assicuri la pace al popolo.",
    "Sal 117 (118)": "Il salmista invita a confidare nel Signore e ringrazia per la salvezza ricevuta, celebrando la sua bontà.",
    "Sal 26 (27)": "Il salmista riconosce nel Signore la propria luce e salvezza. Desidera abitare presso di lui e attende con fiducia la sua bontà.",
    "Sal 146 (147)": "Il salmista invita a lodare Dio, che raduna i dispersi, risana i cuori feriti e sostiene gli umili.",
    "Sal 84 (85)": "Il salmista ascolta la promessa di pace del Signore. Misericordia, giustizia e fedeltà accompagnano il ritorno della sua salvezza.",
    "Sal 97 (98)": "Il salmista invita tutta la terra a cantare al Signore, che ha manifestato la sua salvezza e ricordato la sua fedeltà.",
    "Sal 102 (103)": "Il salmista benedice il Signore per il perdono e la guarigione. Ricorda che Dio è misericordioso, paziente e ricco di amore.",
    "Sal 144 (145)": "Il salmista celebra la bontà e la misericordia del Signore, che sostiene le sue creature e manifesta la gloria del suo regno.",
    "Sal 1": "Il salmista contrappone la via del giusto, che medita la legge del Signore e porta frutto, alla via destinata a perdersi.",
    "Sal 24 (25)": "Il salmista chiede al Signore di insegnargli le sue vie, ricordarsi della propria misericordia e guidare gli umili sulla strada giusta.",
    "Sal 79 (80)": "Il salmista invoca Dio perché torni a proteggere il suo popolo, raffigurato come una vigna. Chiede nuova vita e promette di restare fedele al Signore.",
    "Sir 48,1-4.9-11": "Il Siracide ricorda le opere del profeta Elia, la forza della sua parola e la sua ascesa al cielo su un carro di fuoco. Annuncia il suo compito di riconciliare le generazioni e riunire Israele.",
    "Mt 17,10-13": "I discepoli chiedono a Gesù perché Elia debba venire prima del Messia. Gesù spiega che è già venuto senza essere riconosciuto, e i discepoli comprendono che si riferisce a Giovanni Battista.",
    "Is 61,1-2.10-11": "Il profeta annuncia di essere stato inviato da Dio a portare speranza ai poveri, libertà ai prigionieri e conforto a chi soffre. Esprime poi la gioia per la salvezza e la giustizia che Dio farà germogliare.",
    "Lc 1,46-54": "Maria esprime la sua gioia per ciò che Dio ha fatto per lei. Loda la sua misericordia, che rialza gli umili, soccorre gli affamati e sostiene Israele.",
    "1Ts 5,16-24": "Paolo invita i cristiani a gioire, pregare e ringraziare Dio in ogni circostanza. Li esorta a discernere ciò che è buono e ad affidarsi al Signore in attesa della sua venuta.",
    "Gv 1,6-8.19-28": "Giovanni Battista chiarisce di non essere il Messia, ma un testimone mandato a preparare la strada. Annuncia che in mezzo al popolo si trova già qualcuno che ancora non conoscono.",
    "Nm 24,2-7.15-17b": "Balaam contempla Israele e pronuncia una benedizione sul popolo. Nella sua profezia vede sorgere da Giacobbe una stella e uno scettro, segni di un futuro sovrano.",
    "Mt 21,23-27": "I capi dei sacerdoti e gli anziani chiedono a Gesù con quale autorità agisca. Gesù li interroga a sua volta sull’origine del battesimo di Giovanni, ma essi evitano di rispondere."
})
SUMMARIES.update({
    "Sof 3,1-2.9-13": "Sofonia denuncia la ribellione della città e annuncia che Dio purificherà i popoli. In Israele resterà un popolo umile e povero, che vivrà nella fiducia e nella giustizia.",
    "Sal 33 (34)": "Il salmista invita a lodare il Signore, che ascolta il grido dei poveri e libera chi è in difficoltà. Dio è vicino a chi soffre e offre rifugio ai suoi fedeli.",
    "Mt 21,28-32": "Gesù racconta di due figli invitati dal padre a lavorare nella vigna: uno cambia idea e obbedisce, l’altro promette ma non va. Mostra così il valore della conversione rispetto alle sole parole."
})
SUMMARIES = {key(reference): preview for reference, preview in SUMMARIES.items()}
# Only high-confidence, content-grounded scenarios. No generic keyword/theme labels.
SCENES = (
    (r'\bciec\w*\b', r'\bguari\w*\b', 'Gesù incontra una persona cieca e le restituisce la vista.'),
    (r'\b(?:reti|pescator\w*)\b', r'\b(?:seguir\w*|segu\w*|chiam\w*)\b', 'Gesù chiama alcuni pescatori a seguirlo: per rispondere lasciano il loro lavoro e le reti.'),
    (r'\b(?:pani|pane)\b', r'\b(?:folla|sazi\w*|sfam\w*)\b', 'Gesù si prende cura di una folla affamata e distribuisce il pane, finché tutti possono mangiare.'),
)

BAD_PREVIEW = re.compile(r'display\s+subtitle|if\s+di\s+controllo|grandezza\s+testo|nel brano emergono questi temi|<[^>]+>',re.I)
LOG=logging.getLogger(__name__)
MODEL_LOCK=threading.Lock()
MODEL_FAILED=False

def usable_preview(text):
    return isinstance(text,str) and not BAD_PREVIEW.search(text) and 8<=len(text.split())<=65 and 45<=len(text)<=360 and bool(re.search(r'[.!?]$',text.strip()))

@lru_cache(maxsize=1)
def model_components():
    # Local CPU inference, no API key, no text sent to an inference provider.
    import torch
    from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
    torch.set_num_threads(2)
    name='gsarti/it5-base-news-summarization'
    tokenizer=AutoTokenizer.from_pretrained(name,trust_remote_code=False)
    model=AutoModelForSeq2SeqLM.from_pretrained(name,trust_remote_code=False,use_safetensors=False)
    model.eval()
    return torch,tokenizer,model

def generated_preview(text):
    global MODEL_FAILED
    if not os.getenv('ENABLE_READING_SUMMARIZER')=='1' or MODEL_FAILED or not text:
        return ''
    text=' '.join(text.split())
    if BAD_PREVIEW.search(text) or len(text.split())<10:
        return ''
    with MODEL_LOCK:
        if MODEL_FAILED: return ''
        try:
            torch,tokenizer,model=model_components()
            inputs=tokenizer(text,return_tensors='pt',truncation=True,max_length=512)
            with torch.inference_mode():
                outputs=model.generate(**inputs,max_new_tokens=85,num_beams=4,num_return_sequences=3,no_repeat_ngram_size=3)
            source_words=re.findall(r"\w+",text.casefold())
            source_set=set(source_words)
            for raw in tokenizer.batch_decode(outputs,skip_special_tokens=True):
                sentences=re.split(r'(?<=[.!?])\s+',raw.strip())
                candidate=' '.join(sentences[:2]).strip()
                if not candidate: continue
                candidate=candidate[0].upper()+candidate[1:]
                if not re.search(r'[.!?]$',candidate): continue
                words=re.findall(r"\w+",candidate.casefold())
                if not usable_preview(candidate) or len(candidate)>=len(text): continue
                # Reject outputs detached from source and long verbatim copying.
                if len(set(words)&source_set)/max(1,len(set(words)))<0.45: continue
                if any(words[i:i+10]==source_words[j:j+10] for i in range(len(words)-9) for j in range(len(source_words)-9)): continue
                return candidate
        except Exception as exc:
            MODEL_FAILED=True
            LOG.warning('Local preview model unavailable: %s',exc)
    return ''

def brief(reference, text='', heading=''):
    """Original narrative previews only; never publish headings or technical metadata."""
    known=SUMMARIES.get(key(reference))
    if known: return known,'preview'
    if reference.lstrip().startswith(('Mt ', 'Mc ', 'Lc ', 'Gv ')) and text:
        normalized=' '.join(text.lower().split())
        for person_cue,action_cue,narrative in SCENES:
            if re.search(person_cue,normalized) and re.search(action_cue,normalized):
                return narrative,'preview'
    summary=generated_preview(text)
    if summary: return summary,'preview'
    return '','unavailable'

def verified_cei_reading(reading, day):
    """Reject legacy BibleGet/Martini or unverified strings."""
    if not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day): return False
    if reading.get('liturgical_text_version')!=CEI_TEXT_VERSION or reading.get('liturgical_text_date')!=day: return False
    if reading.get('liturgical_text_reference')!=reading.get('reference'): return False
    if reading.get('url')!='https://www.chiesacattolica.it/liturgia-del-giorno/?data-liturgia='+day.replace('-',''): return False
    if not isinstance(reading.get('text'),str) or not reading['text'].strip(): return False
    if not isinstance(reading.get('introduction'),str) or not reading['introduction'].strip(): return False
    kind=reading.get('kind')
    if kind=='salmo responsoriale': return reading.get('closing')==''
    if kind not in ('prima lettura','seconda lettura','vangelo'): return False
    expected='Parola del Signore' if kind=='vangelo' else 'Parola di Dio'
    return isinstance(reading.get('closing'),str) and reading['closing'].rstrip('.')==expected

def enrich_readings(obj):
    for reading in obj.get('readings',[]):
        reading.pop('reader',None)

        if not verified_cei_reading(reading,obj.get('date')):
            reading['text']=''
            for field in ('introduction','closing','liturgical_text_version','liturgical_text_date','liturgical_text_reference'):
                reading.pop(field,None)
        known=SUMMARIES.get(key(reading['reference']))
        if known:
            reading.pop('summary_extract',None)
            reading['summary'],reading['summary_kind']=known,'preview'
        elif reading.get('summary_kind')!='preview' or not usable_preview(reading.get('summary','')):
            # Never keep a source heading or an interface string as a teaser.
            reading['summary'],reading['summary_kind']=brief(reading['reference'],reading['text'])
            if not reading['summary'] and reading['text']:
                # Keep an extract grounded in the verified passage when the model is offline.
                body=re.sub(r'(?m)^R[.]\s*','',reading['text'])
                body=' '.join(body.split())
                sentences=re.split(r'(?<=[.!?])\s+',body)
                excerpt=next((x for x in sentences if 8<=len(x.split())<=55 and len(x)<=300),body)
                if len(excerpt)>300 or len(excerpt.split())>55:
                    excerpt=' '.join(excerpt.split()[:55])[:300].rsplit(' ',1)[0]+'…'
                if not BAD_PREVIEW.search(excerpt) and len(excerpt.split())>=8:
                    reading.update(summary=excerpt,summary_kind='preview',summary_extract=True)
        reading['preview_version']=PREVIEW_VERSION
    obj['reader_version']=VERSION
    return obj
