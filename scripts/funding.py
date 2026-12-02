"""Official-source funding watch. HTML link discovery; no search-engine candidates, no guessed dates.
Curated fields are a dated reference, not automatically re-verified by a successful HTTP fetch.
"""
from __future__ import annotations
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import re
import urllib.parse as up
import urllib.request as ur
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
KST=dt.timezone(dt.timedelta(hours=9))
UNKNOWN='공식 공고에서 확인 필요'

def load(): return json.loads((ROOT/'data/funding.json').read_text(encoding='utf-8'))
def norm(s): return ' '.join(str(s or '').split())
def allowed_host(url,host):
    try:
        u=up.urlsplit(url); h=(u.hostname or '').lower(); return u.scheme=='https' and (h==host or h.endswith('.'+host)) and not u.username and not u.password and u.port in (None,443)
    except ValueError: return False

def canonical(url):
    u=up.urlsplit(url); pairs=up.parse_qsl(u.query,keep_blank_values=True)
    pairs=[(k,v) for k,v in pairs if not k.startswith('utm_') and k not in ('ref','fbclid','gclid','page','searchkey','searchvalue')]
    return up.urlunsplit((u.scheme,u.netloc,u.path,up.urlencode(sorted(pairs)),''))

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.links=[];self.parts=[];self.a=None;self.skip=0;self.head=0;self.titles=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'): self.skip+=1
        if self.skip:return
        if tag=='a':self.a=[dict(attrs).get('href',''),[]]
        if tag in ('title','h1','h2','h3'):self.head+=1
    def handle_data(self,s):
        if self.skip:return
        s=norm(s)
        if not s:return
        self.parts.append(s)
        if self.a is not None:self.a[1].append(s)
        if self.head:self.titles.append(s)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip:self.skip-=1;return
        if self.skip:return
        if tag=='a' and self.a is not None:self.links.append((self.a[0],norm(' '.join(self.a[1]))));self.a=None
        if tag in ('title','h1','h2','h3') and self.head:self.head-=1

class HostRedirect(ur.HTTPRedirectHandler):
    def __init__(self,host):self.host=host
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed_host(newurl,self.host):raise ValueError('redirect outside official host')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url,host):
    if not allowed_host(url,host):raise ValueError('unapproved host')
    req=ur.Request(url,headers={'User-Agent':'GlassResearchHub/1.1 (public funding notice discovery)','Accept':'text/html,application/xhtml+xml','Accept-Language':'ko,en;q=0.8'})
    with ur.build_opener(HostRedirect(host)).open(req,timeout=12) as resp:
        if not allowed_host(resp.geturl(),host):raise ValueError('unapproved final host')
        ct=resp.headers.get_content_type()
        if ct not in ('text/html','application/xhtml+xml'):raise ValueError('not an HTML announcement')
        data=resp.read(2_500_000); charset=resp.headers.get_content_charset() or 'utf-8'; actual=resp.geturl()
    try: html=data.decode(charset)
    except (UnicodeDecodeError,LookupError):html=data.decode('cp949',errors='replace')
    p=Page();p.feed(html)
    if len(' '.join(p.parts))<120:raise ValueError('empty or blocked page')
    return p,actual

def hash_text(p):
    # Ignore volatile counters and navigation. Watch dates, money, eligibility and explicit status lines.
    text=' '.join(p.parts)
    snippets=[m.group(0) for m in re.finditer(r'[^.!?。]{0,70}(?:접수기간|신청기간|지원자격|지원금액|연구비|모집기간|모집종료|마감일|deadline|application period|eligibility|funding period|opening date|fellowship amount|applications? (?:are|is) (?:closed|open)|지원대상)[^.!?。]{0,160}',text,re.I)]
    return hashlib.sha256(norm(' '.join(snippets) if snippets else ' '.join(p.titles)).encode()).hexdigest()

def stage_for(title):
    t=title.lower()
    if re.search(r'박사후|포스트닥|postdoctoral|postdoc|세종과학펠로우십',t):return 'postdoc',['graduate','postdoc'],77
    if re.search(r'국비유학|해외박사|doctoral programmes|대학원 장학 프로그램',t):return 'degree',['degree'],40
    if re.search(r'학회|학술대회|travel grant|travel award|summer school',t):return 'conference',['now','phd'],85
    if re.search(r'방문연구|국외연수|해외연수|국제교류|research grants in germany',t):return 'visit',['now','phd'],88
    return 'domestic',['now','phd'],83

def signature(title):return re.sub(r'[^\w]','',title.lower())

def parse_iso(s):
    try:return dt.date.fromisoformat(s)
    except (ValueError,TypeError):return None

def iris_dates(text):
    m=re.search(r'접수기간\s*:?\s*(20\d\d-\d\d-\d\d)\s*[~∼–—]\s*(20\d\d-\d\d-\d\d)',text)
    if m and parse_iso(m[1]) and parse_iso(m[2]) and m[1]<=m[2]:return m[1],m[2]
    return '', ''

def opportunity(source,title,url,p,actual,today):
    title=norm(title); txt=' '.join(p.parts); # evidence that linked page is about the announced program
    titlekey=signature(title)
    if len(titlekey)<9 or titlekey not in signature(txt):return None
    # Require actual funding notice content, not simply a generic list containing title.
    if not re.search(r'지원자격|신청자격|지원대상|접수기간|신청기간|모집기간|지원금액|연구비|application deadline|eligibility|who can apply|funding|awardees|application requirements',txt,re.I):return None
    category,stage,rank=stage_for(title)
    start,end=('', '')
    # Only an exact, labelled IRIS range is auto-extracted; it can include institution approval.
    if allowed_host(actual,'iris.go.kr') and 'retrieveBsnsAncmView' in actual:start,end=iris_dates(txt)
    published=''
    if allowed_host(actual,'iris.go.kr'):
        m=re.search(r'공고일자\s*:?\s*(20\d\d-\d\d-\d\d)',txt)
        if m and parse_iso(m[1]):published=m[1]
    if end and parse_iso(end)<today-dt.timedelta(days=400):return None
    if re.search(r'인문사회|예술체육|합격자 발표|결과 발표|선정결과|석사과정생만|학부생만|채용공고',title):return None
    return dict(id='fund:notice:'+hashlib.sha256(canonical(actual).encode()).hexdigest()[:20],title=title,source=source['org'],category=category,stage=stage,rank=rank,target=UNKNOWN,eligibility=UNKNOWN,amount=UNKNOWN,duration=UNKNOWN,selection=UNKNOWN,url=actual,application_url=actual,cycle='공식 신규 탐색',start=start,deadline=end,timing='confirmed' if end else 'unknown',note=('공식 상세 페이지에서 접수기간 추출; 개인·기관 승인 마감 차이 확인. ' if end else '')+'공식 페이지의 제목 및 지원 관련 문구 확인. 세부 요건·금액은 자동 확정하지 않음.',relevance='학위단계·전공 적합성 추가 확인 필요',checked_at=today.isoformat(),first_seen=today.isoformat(),published=published,kind='official_notice',recurring=False)

def monitor(d, today=None, fetcher=fetch):
    today=today or dt.datetime.now(KST).date(); cfg=load(); old={x['id']:x for x in d.get('funding',[])}; old_watch=d.get('funding_watch',{}); watch={}; programs=[]; statuses=[]; cache={}
    # Each program URL plus official indices. Restrict links to official host and details.
    tasks={}
    for x in cfg['programs']:
        host=up.urlsplit(x['url']).hostname
        if host: tasks[x['url']]=host.removeprefix('www.')
    for s in cfg['sources']:tasks[s['url']]=s['host']
    def fetch_safe(url,host):
        try:return fetcher(url,host)
        except Exception as e:return e
    with cf.ThreadPoolExecutor(max_workers=5) as pool:
        fs={pool.submit(fetch_safe,u,h):u for u,h in tasks.items()}
        for f in cf.as_completed(fs):cache[fs[f]]=f.result()
    known_urls={canonical(x['url']) for x in cfg['programs']}
    known_names={signature(x['title']) for x in cfg['programs']}
    for x0 in cfg['programs']:
        x=dict(x0); prev=old.get(x['id'],{}); res=cache[x['url']]; prev_w=old_watch.get(x['url'],{})
        if isinstance(res,Exception):
            x['source_check']='error';x['last_attempt']=today.isoformat();x['last_checked']=prev.get('last_checked','');x['changed']=prev.get('changed',False);watch[x['url']]=prev_w
        else:
            page,actual=res; h=hash_text(page);changed=bool(prev_w.get('hash') and prev_w['hash']!=h) or prev.get('changed',False)
            x.update(source_check='ok',last_attempt=today.isoformat(),last_checked=today.isoformat(),changed=changed)
            watch[x['url']]={'hash':h,'last_checked':today.isoformat()}
        programs.append(x)
    # Discover links only from curated official indexes, then verify direct detail pages.
    detail={}; per_source={}
    for s in cfg['sources']:
        res=cache[s['url']]; name=s['name']; per_source[name]={'ok':not isinstance(res,Exception),'candidates':0,'accepted':0,'errors':0}
        if isinstance(res,Exception):continue
        page,actual=res
        for href,title in page.links:
            title=norm(title)
            if len(title)<10 or len(title)>250 or not re.search(s['pattern'],title,re.I):continue
            if re.search(r'인문사회|선정결과|합격자|FAQ|자주 묻는',title):continue
            u=up.urljoin(actual,href)
            if not allowed_host(u,s['host']) or up.urlsplit(u).path.lower().endswith(('.pdf','.hwp','.hwpx','.zip','.xlsx')):continue
            key=canonical(u)
            if key in known_urls or key==canonical(actual) or key in detail or signature(title) in known_names:continue
            # Reject navigation, anchor-only and generic listings. Require a recognizable detail identifier or MSCA/ACerS program path.
            if not re.search(r'ancmId=|seqNo=|seq=|articleNo=|nttId=|bbsidx=|wr_id=|ssap20Seq=|mode=read|/funding/msca-postdoctoral-fellowships-20\d\d|/student-travel-grants/[^/]+|/grant/(postdoc|graduatestem)/',u,re.I):continue
            if per_source[name]['candidates']>=5:break
            detail[key]=(s,title,u);per_source[name]['candidates']+=1
    with cf.ThreadPoolExecutor(max_workers=5) as pool:
        fs={pool.submit(fetch_safe,u,s['host']):(s,t,u) for s,t,u in detail.values()}
        for f in cf.as_completed(fs):
            s,t,u=fs[f];res=f.result(); stat=per_source[s['name']]
            if isinstance(res,Exception):stat['errors']+=1;continue
            page,actual=res; row=opportunity(s,t,u,page,actual,today)
            if not row:continue
            if canonical(row['url']) in known_urls or signature(row['title']) in known_names:continue
            prior=old.get(row['id'],{});row['first_seen']=prior.get('first_seen',row['first_seen']);row['source_check']='ok';row['last_checked']=today.isoformat();programs.append(row);known_urls.add(canonical(row['url']));known_names.add(signature(row['title']));stat['accepted']+=1
    # Keep previous official notices if no longer listed; never imply current verified status.
    current={x['id'] for x in programs}
    for x in old.values():
        if x.get('kind')!='official_notice' or x['id'] in current or canonical(x['url']) in known_urls or signature(x['title']) in known_names:continue
        seen=parse_iso(x.get('first_seen'))
        if seen and seen>=today-dt.timedelta(days=365):programs.append({**x,'source_check':'stale'})
    n=sum(x.get('source_check')=='ok' for x in programs if x['kind']=='curated');total=len(cfg['programs'])
    d['status'].append({'name':'펀딩 · 등록 프로그램 공식 페이지','state':'ok' if n==total else 'partial' if n else 'error','count':n,'detail':f'{n}/{total} 페이지 확인 · 내용 변경 감지; 세부 필드 자동 검증 아님'})
    for name,s in per_source.items():d['status'].append({'name':'펀딩 · '+name,'state':'error' if not s['ok'] else 'partial' if s['errors'] else 'ok','count':s['accepted'],'detail':f"공식 상세 신규 후보 {s['accepted']}건 / 링크 {s['candidates']}건; 동적·첨부 공고는 누락 가능"})
    d['funding']=programs;d['funding_watch']=watch;d['funding_checked_at']=today.isoformat()
    return d

def for_build(d):
    cfg=load(); cached={x['id']:x for x in d.get('funding',[])}
    d['funding']=[{**x,**{k:v for k,v in cached.get(x['id'],{}).items() if k in ('source_check','last_attempt','last_checked','changed')}} for x in cfg['programs']]+[x for x in cached.values() if x.get('kind')=='official_notice']
    d['funding_sources']=cfg['sources'];d['funding_reviewed_at']=cfg['reviewed_at'];return d
