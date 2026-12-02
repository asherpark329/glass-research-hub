"""Public metadata discovery only. No LinkedIn login, scraping or private records."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, html, json, re, time, urllib.parse, urllib.request, urllib.error, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from html.parser import HTMLParser
import funding
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'data/config.json').read_text())
SEED=json.loads((ROOT/'data/seed.json').read_text())
CACHE=ROOT/'data/cache.json'
UTC=dt.timezone.utc
NOW=dt.datetime.now(UTC)
TODAY=NOW.date()

def stamp(): return NOW.isoformat(timespec='seconds')
def clean(s): return ' '.join(html.unescape(re.sub(r'<[^>]+>',' ',str(s or ''))).split())
def url_ok(u): return isinstance(u,str) and urllib.parse.urlsplit(u).scheme in ('https','http') and bool(urllib.parse.urlsplit(u).netloc)
def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'GlassResearchHub/1.0 (public research discovery)','Accept':'application/json, application/rss+xml, application/xml, text/xml, */*'})
    for i in range(2):
        try:
            with urllib.request.urlopen(req,timeout=25) as r: return r.read(8_000_000)
        except (OSError,urllib.error.URLError):
            if i==1: raise
            time.sleep(2)
def cr_date(item):
    # Use earliest known publication date, not deposit date; preserve date precision.
    ds=[]
    for field in ('published-online','published-print','issued','published'):
        parts=(item.get(field) or {}).get('date-parts',[[]])[0]
        if parts:
            try:
                norm=dt.date(parts[0],parts[1] if len(parts)>1 else 1,parts[2] if len(parts)>2 else 1)
                label='-'.join(str(v).zfill(4 if n==0 else 2) for n,v in enumerate(parts[:3]))
                ds.append((norm,label))
            except (ValueError,TypeError,IndexError): pass
    return min(ds)[1] if ds else ''
def datepart(s):
    try: return dt.date.fromisoformat(s[:10].ljust(10,'0') if len(s)>=10 else s+('-01-01' if len(s)==4 else '-01'))
    except (ValueError,TypeError): return dt.date.min

def topic_tags(txt):
    txt=txt.lower()
    return [t['id'] for t in CFG['topics'] if any(k in txt for k in t['terms'])]
def glass_related(txt):
    s=txt.lower()
    if not re.search(r'\bglass(?:es|y)?\b|glass[- ]forming|silicate',s): return False
    return not re.search(r'glass ceiling|glass transition of polymer|glassy polymer|spin glass|metallic glass|glassy carbon|glass fiber reinforced polymer',s)
def crossref(topic,query):
    start=(TODAY-dt.timedelta(days=CFG['lookback_days'])).isoformat()
    p={'query.bibliographic':query,'filter':f'from-pub-date:{start},until-pub-date:{TODAY},type:journal-article','rows':25,'sort':'score','order':'desc','select':'DOI,title,container-title,published,published-online,published-print,issued,author,abstract'}
    data=json.loads(get('https://api.crossref.org/works?'+urllib.parse.urlencode(p)))['message']['items']
    out=[]
    for v in data:
        title=clean((v.get('title') or [''])[0]); doi=v.get('DOI','').lower(); date=cr_date(v)
        abstract=clean(v.get('abstract','')); txt=title+' '+abstract[:2000]
        tags=topic_tags(txt)
        if not title or not doi or not glass_related(title+' '+abstract[:1000]) or topic['id'] not in tags or datepart(date)<TODAY-dt.timedelta(days=CFG['lookback_days']) or datepart(date)>TODAY: continue
        out.append({'id':'doi:'+doi,'title':title,'source':clean((v.get('container-title') or ['Crossref'])[0]),'date':date,'url':'https://doi.org/'+urllib.parse.quote(doi,safe='/().;:_-'),'topics':tags,'note':'Crossref 메타데이터 기반 후보. 논문 원문 및 방법·관련성은 추가 검토 필요.','kind':'discovery','priority':'원문 검토 필요','first_seen':stamp()})
    return out

def feed_jobs():
    feed=json.loads(get(CFG['jobs_feed'])); out=[]
    for x in feed.get('items',[]):
        jp=x.get('_jobposting') or {}; title=clean(x.get('title') or jp.get('title'))
        desc=clean(x.get('summary') or x.get('content_text') or jp.get('description') or x.get('content_html'))
        txt=title+' '+desc[:2500]
        if not re.search(r'glass|ceramic|silicat|materials informatics|computational materials|high.temperature|thermal processing|process modell|materials scientist|materials science|materials engineer',txt,re.I): continue
        u=x.get('url') or jp.get('url') or ''; date=x.get('date_published') or jp.get('datePosted') or ''
        if not title or not url_ok(u): continue
        org=jp.get('hiringOrganization') or {}; employer=org.get('name','') if isinstance(org,dict) else str(org)
        valid=str(jp.get('validThrough') or '')[:10]; expired=bool(valid and datepart(valid)!=dt.date.min and datepart(valid)<TODAY)
        if expired: continue
        out.append({'id':'job:'+str(x.get('id') or u),'title':title,'source':(employer+' · ' if employer else '')+'Materials Science Jobs','date':str(date)[:10],'deadline':valid,'url':u,'topics':topic_tags(txt),'note':'공개 채용 피드에서 수집한 후보. 회사/기관 공식 공고에서 지원 자격·비자·현재 모집 상태 확인 필요.','kind':'feed','priority':'공식 공고 확인','first_seen':stamp(),'attribution':'https://materialssciencejobs.co.uk/'})
    return out

# News tags are separate from paper topics; multilingual, multi-label filters.
NEWS_TOPICS={
 'melting':'용융·저탄소·재활용', 'advanced':'첨단유리·반도체·디스플레이',
 'ai':'소재 AI·자동화', 'science':'기초과학·용융 메커니즘',
 'industry':'산업·기업·시장', 'academic':'학회·연구기관', 'other':'기타 유리·소재',
}
NEWS_PATTERNS={
 'melting':r'용융|파유리|폐유리|재활용|탄소중립|저탄소|탈탄소|전기로|용해로|수소연료|에너지 효율|furnace|cullet|melting|recycl|decarbon|low.carbon|hydrogen|energy.efficien|emission|electrification',
 'advanced':r'유리기판|유리 기판|글라스기판|글라스 기판|인터포저|패키징|반도체|디스플레이|초박형|특수유리|저열팽창|광학유리|glass substrate|glass core|interposer|packaging|semiconductor|display|specialt[yies]+ glass|ultra.thin|low.expansion|optical glass|through.glass.via|\bTGV\b',
 'ai':r'인공지능|기계학습|머신러닝|소재정보학|인포매틱스|자율실험|자동화|스마트공장|공정 최적화|공정최적화|물성예측|영상분석|machine learning|materials informatics|artificial intelligence|\bAI\b|autonom|automation|digital twin|process optimi|computer vision|property prediction',
 'science':r'반응속도|열역학|열전달|물질전달|발포|청징|기포|점도|반응 메커니즘|실리카|실시간 관찰|kinetic|thermodynam|heat transfer|mass transfer|foaming|fining|bubble|viscosity|silica dissolution|in.situ|batch.to.melt',
 'industry':r'산업|기업|시장|공장|설비|양산|투자|생산|수주|공급|인수|협력|industry|industrial|market|manufactur|plant|factory|invest|production|acqui|capacity|partner|contract',
 'academic':r'학회|학술|연구원|연구기관|연구팀|연구성과|공동연구|기술개발|대학|심포지엄|워크숍|research|universit|laborator|conference|symposium|workshop|fellowship|\bACerS\b|\bICG\b',
}
RELEVANT_NEWS=r'유리|글라스|세라믹|무기소재|소재정보학|머티리얼즈 인포매틱스|\bglass(?:es|making|works|ware)?\b|ceramic|silicate|cullet|materials informatics|KCC글라스|LX글라스|Corning|SCHOTT'
IRRELEVANT_NEWS=r'유리천장|유리한 조건|유리하다|유리하게|소녀시대|권유리|유리멘탈|주가.*유리|glass ceiling|wine glass review|glass animals|spin glass|glass onion'

def news_tags(text):
    return [k for k,pattern in NEWS_PATTERNS.items() if re.search(pattern,text,re.I)] or ['other']
def relevant_news(text):
    return bool(re.search(RELEVANT_NEWS,text,re.I)) and not re.search(IRRELEVANT_NEWS,text,re.I)
def news_title_key(title,source):
    return re.sub(r'[^\w]+','',title.casefold())+'|'+re.sub(r'[^\w]+','',source.casefold())
def news_id(title,source):
    return 'news:'+hashlib.sha256(news_title_key(title,source).encode()).hexdigest()[:24]
def source_type(source,domain):
    domain=(domain or '').lower()
    trade=('glassjournal.co.kr','newsglass.co.kr','cerazine.net','glass-international.com','glassworldwide.co.uk','glassonline.com','glassglobal.com','glassonweb.com','glassmagazine.com','ceramics.org')
    if any(domain==d or domain.endswith('.'+d) for d in trade): return '산업·학술 전문매체'
    if any(domain==d or domain.endswith('.'+d) for d in ('glass-futures.org','icglass.org','kims.re.kr','kicet.re.kr','corning.com','schott.com','agc.com')): return '기업·기관 공식 소식'
    return '언론·기타 공개 매체'
def feed_news(q):
    region=q.get('region','global'); kr=region=='kr'
    p={'q':q['query']+' when:60d','hl':'ko' if kr else 'en-US','gl':'KR' if kr else 'US','ceid':'KR:ko' if kr else 'US:en'}
    root=ET.fromstring(get('https://news.google.com/rss/search?'+urllib.parse.urlencode(p)))
    out=[]
    for x in root.findall('./channel/item')[:35]:
        title=clean(x.findtext('title')); u=x.findtext('link',''); sn=x.find('source'); source=clean(x.findtext('source','Google News'))
        source_url=sn.get('url','') if sn is not None else ''; domain=urllib.parse.urlsplit(source_url).hostname or ''
        # Google News often appends a publisher suffix; show and deduplicate the article title only.
        if source and title.endswith(' - '+source): title=title[:-len(' - '+source)].strip()
        try: date=parsedate_to_datetime(x.findtext('pubDate')).astimezone(dt.timezone(dt.timedelta(hours=9)) if kr else UTC).date().isoformat()
        except (TypeError,ValueError,AttributeError): continue
        if not title or not url_ok(u) or not (TODAY-dt.timedelta(days=CFG.get('news_lookback_days',60))<=datepart(date)<=TODAY+dt.timedelta(days=1)): continue
        if not relevant_news(title): continue
        if kr and not re.search(r'[가-힣]',title): continue
        if not kr and re.search(r'[가-힣]',title): continue
        # Prefer one region per article; exclude LinkedIn from media searches.
        if domain=='linkedin.com' or domain.endswith('.linkedin.com'): continue
        out.append({'id':news_id(title,source),'title':title,'source':source,'source_url':source_url if url_ok(source_url) else '', 'source_type':source_type(source,domain),'region':region,'date':date,'url':u,'topics':topic_tags(title),'news_topics':news_tags(title),'note':q['name']+' · 공개 검색 RSS에서 발견한 기사. 매체 게시일 및 기사 본문은 원문에서 재확인.','kind':'discovery','priority':'원문 확인','first_seen':stamp()})
    return out

def linkedin_discovery(q):
    # Best-effort public search RSS, never fetch LinkedIn pages or login.
    p={'q':q['query'],'format':'rss','count':30}
    root=ET.fromstring(get('https://www.bing.com/search?'+urllib.parse.urlencode(p)))
    out=[]
    for x in root.findall('./channel/item')[:30]:
        title=clean(x.findtext('title')); u=x.findtext('link','')
        if not title or not url_ok(u): continue
        parts=urllib.parse.urlsplit(u); host=parts.hostname or ''
        if not (host=='linkedin.com' or host.endswith('.linkedin.com')) or not parts.path.startswith(('/posts/','/pulse/','/feed/update/')): continue
        if not relevant_news(title+' '+clean(x.findtext('description'))[:600]): continue
        u=urllib.parse.urlunsplit(('https','www.linkedin.com',parts.path.rstrip('/'),'',''))
        out.append({'id':'linkedin:'+hashlib.sha256(u.encode()).hexdigest()[:24],'title':title,'source':'LinkedIn · 공개 웹 검색','source_type':'공개 게시물 검색 후보','region':'linkedin','date':'','url':u,'topics':topic_tags(title),'news_topics':news_tags(title+' '+clean(x.findtext('description'))[:600]),'note':q['name']+' · 공개 검색에서 발견된 게시물. 실제 게시일·게시물 접근 가능 여부 미확인. LinkedIn 개인 피드 수집 아님.','kind':'discovery','priority':'원문 확인','first_seen':stamp()})
    return out

def normalize_news(items):
    normalized=[]
    for x in items:
        v=dict(x); v.setdefault('region','global'); v.setdefault('source_type','언론·기타 공개 매체'); v.setdefault('news_topics',news_tags(v.get('title','')))
        if v['region']!='linkedin':
            title=v.get('title',''); source=v.get('source','')
            if source and title.endswith(' - '+source): title=title[:-len(' - '+source)].strip()
            v['title']=title; v.setdefault('id',news_id(title,source))
        normalized.append(v)
    return normalized

def merge_news(old,new):
    # Keep existing metadata and first seen; union topic tags across search queries.
    result={}
    for v in normalize_news(old)+normalize_news(new):
        k=v['id'] if v['region']=='linkedin' else news_id(v.get('title',''),v.get('source','')); prior=result.get(k)
        if prior:
            v={**prior,**v,'id':prior['id'],'first_seen':prior.get('first_seen') or v.get('first_seen'),'news_topics':list(dict.fromkeys(prior.get('news_topics',[])+v.get('news_topics',[])))}
        result[k]=v
    limit=CFG.get('max_news_per_region',150); rows=[]
    for region in ('kr','global','linkedin'):
        items=[v for v in result.values() if v['region']==region]
        if region=='linkedin':
            items=[v for v in items if datepart(v.get('first_seen',''))>=TODAY-dt.timedelta(days=CFG.get('linkedin_max_age_days',30))]
        # Retain historical media results (bounded by cap); latest first.
        rows+=sorted(items,key=lambda v:v.get('date') or v.get('first_seen','')[:10],reverse=True)[:limit]
    return rows

def refresh_news(d):
    work=[(q,feed_news) for q in CFG['news_queries']]+[(q,linkedin_discovery) for q in CFG.get('linkedin_queries',[])]
    def run(pair):
        q,fn=pair; linkedin=fn is linkedin_discovery; label='LinkedIn 공개 검색' if linkedin else ('국내 뉴스' if q.get('region')=='kr' else '해외 뉴스')
        try:
            rows=fn(q)
            detail=('공개 웹 검색 후보; 게시일 미확인. 0건은 검색 미노출 가능' if linkedin else '검색 RSS 후보; 원문 미검증')
            return rows,{'name':label+' · '+q['name'],'state':'ok','count':len(rows),'detail':detail}
        except Exception as e:
            return [],{'name':label+' · '+q['name'],'state':'error','count':0,'detail':type(e).__name__+' · 기존 결과 유지'}
    fresh=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for rows,status in pool.map(run,work): fresh.extend(rows); d['status'].append(status)
    d['news']=merge_news(d.get('news',[]),fresh)

# Domestic opportunities: official board + public discovery feed, not verified vacancies.
KIMS_BOARD='https://www.kims.re.kr/v17/bbx/board.php?bx_table=03_05'
KR_QUERIES=[
 ('유리·세라믹','유리 세라믹 연구개발 채용 OR 연구원'),
 ('반도체·디스플레이','유리기판 OR 반도체 패키징 소재 연구개발 채용'),
 ('소재 AI·공정','소재 인공지능 OR 머티리얼즈 인포매틱스 OR 공정 최적화 채용'),
 ('공공 연구기관','한국세라믹기술원 OR 한국재료연구원 OR 한국생산기술연구원 연구직 채용'),
 ('고온·친환경 공정','무기소재 OR 고온 소재 OR 탄소중립 공정 연구개발 채용'),
]
def kr_category(text):
    if re.search(r'인포매틱스|인공지능|기계학습|머신러닝|\bAI\b|자율실험|물성예측|공정 최적화|시뮬레이션',text,re.I): return '소재 AI·공정'
    if re.search(r'반도체|디스플레이|유리기판|패키징|첨단기판',text): return '반도체·디스플레이'
    if re.search(r'유리|세라믹|무기소재',text): return '유리·세라믹'
    if re.search(r'연구원|연구기관|기술원|출연연|박사후',text): return '공공 연구기관'
    return '고온·친환경 공정'
class KimsRows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.rows=[]; self.row=None; self.anchor=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr': self.row={'text':[],'links':[]}
        elif tag=='a' and self.row is not None:
            self.anchor=[dict(attrs).get('href',''),[]]
    def handle_data(self,data):
        if self.row is not None: self.row['text'].append(data)
        if self.anchor is not None: self.anchor[1].append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.anchor is not None:
            if self.row is not None: self.row['links'].append((self.anchor[0],clean(' '.join(self.anchor[1]))))
            self.anchor=None
        elif tag=='tr' and self.row is not None:
            self.rows.append(self.row); self.row=None; self.anchor=None

def kims_jobs():
    raw=get(KIMS_BOARD); parser=KimsRows()
    try: parser.feed(raw.decode('utf-8'))
    except UnicodeDecodeError:
        parser=KimsRows(); parser.feed(raw.decode('cp949',errors='replace'))
    out=[]; found=0
    for row in parser.rows:
        txt=clean(' '.join(row['text'])); m=re.search(r'20\d{2}-\d{2}-\d{2}',txt)
        for href,title in row['links']:
            u=urllib.parse.urljoin(KIMS_BOARD,href); parts=urllib.parse.urlsplit(u); qs=urllib.parse.parse_qs(parts.query)
            if parts.hostname!='www.kims.re.kr' or qs.get('bx_table')!=['03_05'] or not qs.get('wr_id') or not title or not m: continue
            found+=1; date=m.group(); ident=qs['wr_id'][0]
            if not ident.isdigit() or not (TODAY-dt.timedelta(days=90)<=datepart(date)<=TODAY): continue
            if not re.search(r'채용|모집|연구원',title) or re.search(r'미화|경비|청년인턴|석사후|행정직|기능직',title): continue
            u=KIMS_BOARD+'&wr_id='+ident
            out.append({'id':'kr:kims:'+ident,'title':title,'source':'한국재료연구원 · 공식 게시판','date':date,'url':u,'topics':[],'category':'공공 연구기관','kind':'official','priority':'직무기술서 확인','note':'기관 공식 게시판 등록 공고. 모집 분야, 박사학위 요건, 마감 및 현재 접수 여부는 원문에서 확인.','first_seen':stamp()})
    if not found: raise ValueError('공식 게시판의 공고 행을 인식하지 못함')
    return list({x['id']:x for x in out}.values())

def kr_discovery(category,query):
    p={'q':query+' when:30d','hl':'ko','gl':'KR','ceid':'KR:ko'}
    root=ET.fromstring(get('https://news.google.com/rss/search?'+urllib.parse.urlencode(p)))
    out=[]
    for x in root.findall('./channel/item')[:20]:
        title=clean(x.findtext('title')); u=x.findtext('link',''); source=clean(x.findtext('source','Google News'))
        try: date=parsedate_to_datetime(x.findtext('pubDate')).date().isoformat()
        except (TypeError,ValueError): continue
        if not title or not url_ok(u) or not (TODAY-dt.timedelta(days=30)<=datepart(date)<=TODAY): continue
        if not re.search(r'채용|모집|공채|박사후|채용공고',title) or not re.search(r'유리|세라믹|소재|재료|반도체|디스플레이|패키징|공정|한국세라믹기술원|한국재료연구원|한국생산기술연구원',title): continue
        if re.search(r'채용 마감|합격자 발표|면접 결과|서류전형 결과|취업박람회|채용설명회',title): continue
        out.append({'id':'kr:news:'+hashlib.sha256((title.lower()+'|'+source.lower()).encode()).hexdigest()[:24],'title':title,'source':source+' · 검색 RSS','date':date,'url':u,'topics':[],'category':kr_category(title),'kind':'discovery','priority':'공식 공고 확인','note':'채용 관련 기사·검색 후보 (날짜는 기사 게시일). 실제 공고/현재 모집 여부/학위 요건/근무지/마감은 공식 채용 사이트에서 확인.','first_seen':stamp()})
    return out

def domestic_refresh(d):
    old=d.get('domestic_jobs',[]); curated=SEED.get('domestic_jobs',[])
    fresh=[]; successful=0
    for name,fn in [('한국재료연구원 공식 게시판',kims_jobs)]+[(name,lambda n=name,q=q:kr_discovery(n,q)) for name,q in KR_QUERIES]:
        try:
            items=fn(); fresh.extend(items); successful+=1
            d['status'].append({'name':'국내 채용 · '+name,'state':'ok','count':len(items),'detail':'공고·검색 후보; 실제 접수 상태 미확인'})
        except Exception as e:
            d['status'].append({'name':'국내 채용 · '+name,'state':'error','count':0,'detail':type(e).__name__+' · 기존 후보 유지'})
    # Retain recent discovered entries, even when the source fails; mark all as unverified.
    recent=[x for x in old if x.get('kind')=='example' or datepart(x.get('date',''))>=TODAY-dt.timedelta(days=90 if x.get('kind')=='official' else 30)]
    d['domestic_jobs']=merge(merge(curated,recent),fresh,100)

def merge(old,new,limit=None):
    result={x['id']:dict(x) for x in old}
    for v in new:
        if v['id'] in result:
            prior=result[v['id']]; tags=list(dict.fromkeys(prior.get('topics',[])+v.get('topics',[])))
            # Preserve curated notes and dates.
            if prior.get('kind') in ('curated','example'): prior['topics']=tags; continue
            v={**v,'first_seen':prior.get('first_seen',v.get('first_seen')),'topics':tags}
        result[v['id']]=v
    data=sorted(result.values(),key=lambda x:x.get('date') or '',reverse=True)
    if limit:
        pinned=[x for x in data if x.get('kind') in ('curated','example')]; rest=[x for x in data if x not in pinned][:max(0,limit-len(pinned))]
        data=sorted(pinned+rest,key=lambda x:x.get('date') or '',reverse=True)
    return data

def refresh():
    cache=json.loads(CACHE.read_text()) if CACHE.exists() else SEED
    # Merge curated changes from seed on each run.
    d={**cache,'seed_date':SEED['seed_date'],'checked_at':stamp(),'status':[]}
    for k in ('papers','jobs','news','events','domestic_jobs'): d[k]=merge(SEED.get(k,[]),cache.get(k,[]))
    for topic in CFG['topics']:
        errors=[]; items=[]; success=0
        for q in topic['queries']:
            try: items+=crossref(topic,q); success+=1
            except Exception as e: errors.append(type(e).__name__)
            time.sleep(0.4)
        d['papers']=merge(d['papers'],items,CFG['max_papers'])
        d['status'].append({'name':'Crossref · '+topic['name'],'state':'ok' if not errors else ('partial' if success else 'error'),'count':len({x['id'] for x in items}),'detail':', '.join(errors) if errors else '관련성 필터 적용'})
    try:
        fresh=feed_jobs(); d['jobs']=merge(SEED['jobs'],fresh)
        d['status'].append({'name':'Materials Science Jobs','state':'ok','count':len(fresh),'detail':'피드 최신 50건 중 관련 후보; 전체 채용시장 아님'})
    except Exception as e:
        d['jobs']=merge(d['jobs'],[]); d['status'].append({'name':'Materials Science Jobs','state':'error','count':0,'detail':type(e).__name__+' · 이전 결과 유지, 최신성 미확인'})
    refresh_news(d)
    domestic_refresh(d)
    try:
        funding.monitor(d)
    except Exception as e:
        d['status'].append({'name':'펀딩 자동 수집','state':'error','count':0,'detail':type(e).__name__+' · 이전 결과 유지'})
    CACHE.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(d['status'],ensure_ascii=False,indent=2))

def build(dest):
    d=json.loads(CACHE.read_text()) if CACHE.exists() else SEED
    d['domestic_jobs']=merge(SEED.get('domestic_jobs',[]),d.get('domestic_jobs',[]))
    d['news']=merge_news(d.get('news',[]),[])
    funding.for_build(d)
    # Embed JSON for file:// preview and static hosting (escape markup).
    payload=json.dumps({'data':d,'topics':CFG['topics'],'newsTopics':NEWS_TOPICS},ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template=(ROOT/'site/template.html').read_text(encoding='utf8')
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'index.html').write_text(template.replace('__HUB_DATA__',payload),encoding='utf8')
    (dest/'.nojekyll').touch()
    print('Built',dest/'index.html')
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--offline',action='store_true'); p.add_argument('--output',default=str(ROOT/'_site')); a=p.parse_args()
    if not a.offline: refresh()
    build(Path(a.output))
