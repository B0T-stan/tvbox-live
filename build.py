"""Build TVBox lists from public HLS indexes. Python 3.10+, curl, ffprobe."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import gzip, hashlib, io, ipaddress, json, os, re, socket, subprocess, time
from pathlib import Path
from urllib.parse import urljoin, urlsplit, quote
import xml.etree.ElementTree as ET

OUT = Path('public')
SITE = (os.getenv('SITE_URL') or 'https://raw.githubusercontent.com/B0T-stan/tvbox-live/tv-output').rstrip('/')+'/'
assert re.fullmatch(r'https://[a-zA-Z0-9./_-]+/', SITE)
TZ = timezone(timedelta(hours=8))
now = datetime.now(TZ)
clock = time.monotonic
deadline = clock()+1100

def clean(url):
    return quote(url, safe=":/?&=%-_.~+@!$'()*;[],")

@lru_cache(maxsize=10000)
def address(host,port,family):
    for a in socket.getaddrinfo(host,port,family,socket.SOCK_STREAM):
        ip=ipaddress.ip_address(a[4][0])
        if ip.is_global and not ip.is_multicast and not ip.is_reserved:
            return str(ip)
    raise ValueError('Non-public endpoint')

def fetch(url,limit=2000000,family=0,timeout=7):
    for _ in range(5):
        u=urlsplit(url)
        host=u.hostname
        if not host or u.scheme not in ('https','http') or u.username is not None or not re.fullmatch(r'[a-zA-Z0-9.:-]+',host):
            raise ValueError('Bad address')
        port=u.port or (443 if u.scheme=='https' else 80)
        ip=address(host,port,family)
        flags=[] if host==ip or ':' in host else ['--resolve',f'{host}:{port}:{ip}']
        cmd=['curl','-q','-gs','--proto','=http,https','--connect-timeout','3','-m',str(timeout),
             '--max-filesize',str(limit),'-w','\n%{http_code}\n%{redirect_url}',*flags,clean(url)]
        p=subprocess.run(cmd,capture_output=True,timeout=timeout+3)
        b,code,loc=p.stdout.rsplit(b'\n',2)
        if code.startswith(b'3') and loc:
            url=loc.decode()
            continue
        if p.returncode or code not in (b'200',b'206') or not b:
            raise ValueError(code)
        if b.startswith(b'\x1f\x8b'):
            b=gzip.GzipFile(fileobj=io.BytesIO(b)).read(40000000)
        return b,url
    raise ValueError('Redirect limit')

aliases={'無綫新聞台':'无线新闻台','无线新闻':'无线新闻台','TVB翡翠台':'翡翠台',
         '凤凰中文':'凤凰中文台','凤凰香港':'凤凰香港台','凤凰资讯':'凤凰资讯台','ViuTV':'VIUTV',
         'HunanTV':'湖南卫视','HebeiTV':'河北卫视','GuizhouTV':'贵州卫视','XiamenStarTVChina':'厦门卫视',
         'ZhejiangInternationalChannel':'浙江国际','HunanEntertainmentChannel':'湖南娱乐'}
special=dict(zip("Billiards CultureofQuality Health NostalgiaTheater Golf&Tennis StormFootball StormTheater StormMusic TheFirstTheater Weapon&Technology Women'sFashion WorldGeography".split(),
                 "台球 文化精品 卫生健康 怀旧剧场 高尔夫网球 风云足球 风云剧场 风云音乐 第一剧场 兵器科技 女性时尚 世界地理".split()))

def norm(n):
    n=re.sub(r'\s+|[（(]\d+[pP][）)]|\[.*?\]|超高清|高清|标清','',n)
    n=re.sub(r'(1080P|720P|HD|SD)$','',n,flags=re.I).replace('＋','+').replace('央视','CCTV')
    if n.startswith('CCTV-') and n[5:] in special:
        return 'CCTV'+special[n[5:]]
    if n in special.values(): return 'CCTV'+n
    m=re.match(r'CCTV[-_]?0?(\d{1,2})(PLUS|\+|K|体育赛事)?',n,re.I)
    if m:
        for area in ['欧洲','美洲']:
            if area in n: return 'CCTV'+m[1]+area
        return 'CCTV'+m[1]+('K' if (m[2] or '').upper()=='K' else '+' if m[2] else '')
    if '卫视' in n: n=n.removesuffix('4K')
    return aliases.get(n,n)

def parse(b):
    meta=''
    for line in b.decode('utf-8-sig','replace').splitlines():
        line=line.strip()
        if line.startswith('#EXTINF:'): meta=line
        elif meta and line.startswith(('http://','https://')):
            attrs=dict(re.findall(r'([\w-]+)="([^"]*)"',meta))
            name=norm(meta.rsplit(',',1)[-1])
            meta=''
            group=attrs.get('group-title','')
            if not name or len(name)>55 or re.search(r'更新|付费|成人|购物|测试|广告|游戏|["<>#\x00-\x1f]',name+group): continue
            url=clean(re.split(r'[|#]|\$(?!\{)',line)[0].strip())
            try: host=urlsplit(url).hostname
            except ValueError: continue
            if not host: continue
            m=re.search(r'cctv[-_]?(5plus|5p|5[+]|4k|8k)(?=[./?&_-]|$)',url,re.I)
            if m and name in ('CCTV4','CCTV5','CCTV8'):
                name='CCTV'+('5+' if m[1].startswith('5') else m[1].upper())
            yield dict(name=name,group=group,logo=attrs.get('tvg-logo',''),url=url,host=host,v6=':' in host)

def probe(r):
    family=socket.AF_INET6 if r['v6'] else socket.AF_INET
    start=clock()
    link=r['url']
    for _ in range(4):
        b,base=fetch(link,family=family)
        s=b.decode('utf-8-sig').strip()
        if not s.startswith('#EXTM3U') or '#EXT-X-ENDLIST' in s: return
        variants=re.findall(r'#EXT-X-STREAM-INF:([^\n]+)\n([^#\n]+)',s)
        if not variants: break
        def rate(v):
            m=re.search(r'BANDWIDTH=(\d+)',v[0])
            return int(m[1]) if m else 0
        link=urljoin(base,max(variants,key=rate)[1].strip())
    parts=[i.strip() for i in s.splitlines() if i.strip() and not i.startswith('#')]
    if not parts or '#EXTINF:' not in s or 'METHOD=AES' in s: return
    delay=clock()-start
    seg=urljoin(base,parts[-2 if len(parts)>1 else -1])
    init=re.search(r'#EXT-X-MAP:URI="([^"]+)"',s)
    prefix=fetch(urljoin(base,init[1]),family=family)[0] if init else b''
    t=clock()
    data=fetch(seg,10000000,family,10)[0]
    speed=len(data)*8/1e6/max(.01,clock()-t)
    p=subprocess.run(['ffprobe','-v','error','-protocol_whitelist','pipe','-format_whitelist','mpegts,mov,flv',
        '-select_streams','v:0','-show_entries','stream=width,height','-of','json','pipe:0'],
        input=prefix+data,capture_output=True,timeout=6)
    height=json.loads(p.stdout)['streams'][0]['height']
    if height>=360 and speed>=.35:
        score=min(2160,height)**.6*min(1,speed/(8 if height>=1080 else 4))/(1+.12*delay)
        return dict(r,height=height,mbps=round(speed,2),delay=round(delay,2),score=score)

def scan():
    rows={}
    for src in Path('sources.txt').read_text().splitlines():
        if not src.startswith('https://'): continue
        try:
            for r in parse(fetch(src,12000000,timeout=25)[0]):
                rows.setdefault(r['url'],r)
        except Exception as e: print('Source unavailable',urlsplit(src).hostname,type(e).__name__)
    hosts=defaultdict(list)
    for r in rows.values(): hosts[r['host']].append(r)
    print('Candidates',len(rows),'hosts',len(hosts),flush=True)
    def worker(batch):
        fails=0
        ok=[]
        for r in batch:
            if clock()>deadline or fails>=10: break
            try: item=probe(r)
            except Exception: item=None
            if item:
                ok.append(item)
                fails=0
            else: fails+=1
        return ok
    good=[]
    with ThreadPoolExecutor(20) as pool:
        tasks=[pool.submit(worker,b[i::2]) for b in sorted(hosts.values(),key=len,reverse=True) for i in range(min(len(b),2))]
        for i,f in enumerate(as_completed(tasks)):
            good.extend(f.result())
            if i%100==0: print('Completed batches',i,'valid',len(good),flush=True)
    return good

def category(r):
    n,g=r['name'],r['group']
    m=re.fullmatch(r'CCTV(\d+)([+K]?)',n)
    if m: return '01 央视',int(m[1])+(100 if m[2]=='K' else .5 if m[2] else 0)
    if n.startswith(('CCTV','CGTN')): return '02 央视特色与国际',0
    if re.search('港澳台|港·澳·台|香港|澳门|台湾|翡翠|明珠|凤凰|无线新闻|TVB|HOYTV|VIUTV|RTHK',g+n): return '04 港澳台',0
    if '卫视' in n: return '03 省级卫视',0
    areas={'浙江':'上虞 东阳 开化 平湖 云和 余杭 兰溪 嵊州 嵊泗 庆元 遂昌 金华 温州 嘉兴 宁波 台州 杭州 绍兴 诸暨 缙云 龙泉 永嘉 松阳 衢江 龙游 象山 武义 文成 萧山 洞头 青田 普陀','河北':'邯郸 平泉 昌黎 邢台 清河','江苏':'苏州 武进 南京 句容 镇江','广东':'广州 深圳','福建':'福州 厦门'}
    for area,towns in areas.items():
        if n[:2] in towns.split(): return '11 地方 · '+area,0
    for key,cat in [('新闻|资讯|财经|News','05 新闻财经'),('体育|足球|篮球|Sports','06 体育赛事'),('少儿|动画|卡通|动漫|Kids','07 少儿动画'),('电影|影视|剧场|电视剧|Movies','08 影视剧场'),('纪录|科教|教育|地理|文化|CETV','09 纪录科教'),('音乐|综艺|娱乐','10 音乐综艺')]:
        if re.search(key,n+g): return cat,0
    for area in '北京 天津 河北 山西 内蒙古 辽宁 吉林 黑龙江 上海 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 广东 广西 海南 重庆 四川 贵州 云南 西藏 陕西 甘肃 青海 宁夏 新疆'.split():
        if area in g or n.startswith(area): return '11 地方 · '+area,0
    return '12 地方与其他',0

def select(rows):
    groups=defaultdict(list)
    for r in sorted(rows,key=lambda r:-r['score']):
        v=groups[r['name']]
        if len(v)<4 and all(x['host']!=r['host'] for x in v): v.append(r)
    return groups

def guide(names):
    result={}
    for url in ['https://epg.112114.xyz/pp.xml.gz','https://epg.pw/xmltv/epg_CN.xml.gz','https://live.fanmingming.com/e.xml','https://epg.pw/xmltv/epg_HK.xml.gz']:
        try:
            root=ET.fromstring(fetch(url,15000000,timeout=25)[0])
            ids={}
            for c in root.findall('channel'):
                n=norm(c.findtext('display-name',''))
                if n in names and n not in result: ids.setdefault(n,c.get('id'))
            rev={v:k for k,v in ids.items()}
            ps=defaultdict(list)
            upcoming=set()
            for p in root.findall('programme'):
                n=rev.get(p.get('channel'))
                if not n: continue
                try: stop=datetime.strptime(p.get('stop',''),'%Y%m%d%H%M%S %z')
                except ValueError: continue
                if not now-timedelta(hours=12)<stop<now+timedelta(days=8): continue
                if stop>now: upcoming.add(n)
                p.set('channel',n)
                ps[n].append(p)
            result.update({n:ps[n] for n in upcoming})
        except Exception as e: print('Guide unavailable',type(e).__name__)
    return result

def logo(item):
    n,rows=item
    links=['https://live.fanmingming.com/tv/'+quote(n)+'.png','https://epg.112114.xyz/logo/'+quote(n)+'.png']+[r['logo'] for r in rows]
    for url in dict.fromkeys(links):
        if not url.startswith('https://'): continue
        try:
            b=fetch(url,1000000,timeout=5)[0]
            ext='.png' if b.startswith(b'\x89PNG\r\n') else '.jpg' if b.startswith(b'\xff\xd8') else '.webp' if b[8:12]==b'WEBP' else ''
            if ext and len(b)>250:
                path='logos/'+hashlib.sha256(b).hexdigest()[:24]+ext
                (OUT/path).write_bytes(b)
                return n,SITE+path
        except Exception: pass
    return n,''

def render(rows):
    main=select(rows)
    print('Channels',len(main),flush=True)
    if len(main)<10: raise RuntimeError('Too few verified channels to publish')
    (OUT/'logos').mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(12) as pool:
        future=pool.submit(guide,main)
        icons=dict(pool.map(logo,main.items()))
        pg=future.result()
    if not pg or not any(icons.values()): raise RuntimeError('Missing guide or logos')
    xml=ET.Element('tv')
    for n in sorted(main):
        c=ET.SubElement(xml,'channel',id=n)
        ET.SubElement(c,'display-name').text=n
        if icons[n]: ET.SubElement(c,'icon',src=icons[n])
    for n in sorted(pg): xml.extend(pg[n])
    raw=ET.tostring(xml,encoding='utf-8',xml_declaration=True)
    (OUT/'epg.xml').write_bytes(raw)
    (OUT/'epg.xml.gz').write_bytes(gzip.compress(raw))
    epg=SITE+'epg.xml'
    def playlist(stem,groups):
        if not groups: return
        m=[f'#EXTM3U x-tvg-url="{epg}" url-tvg="{epg}"']
        txt=[]
        prev=None
        for n in sorted(groups,key=lambda n:(*category(groups[n][0]),n)):
            cat=category(groups[n][0])[0]
            if cat!=prev: txt.append(cat+',#genre#')
            prev=cat
            for r in groups[n]:
                m.extend([f'#EXTINF:-1 tvg-id="{n}" tvg-name="{n}" tvg-logo="{icons[n]}" group-title="{cat}",{n}',r['url']])
            txt.append(n+','+'#'.join(r['url'] for r in groups[n]))
        for ext,lines in [('m3u',m),('txt',txt)]:
            (OUT/(stem+'.'+ext)).write_text('\n'.join(lines)+'\n')
    playlist('live',main)
    playlist('best',{n:v[:1] for n,v in main.items()})
    playlist('hd',select([r for r in rows if r['height']>=720]))
    for six in [True,False]:
        playlist('ipv6' if six else 'ipv4',select([r for r in rows if r['v6']==six]))
    stats=dict(updated=datetime.now(TZ).isoformat(),channels=len(main),lines=sum(map(len,main.values())),
               hd=sum(any(r['height']>=720 for r in v) for v in main.values()),epg=len(pg),logos=sum(map(bool,icons.values())))
    print(stats,flush=True)
    stats['quality']={n:[{k:r[k] for k in ('height','delay','mbps','v6')} for r in v] for n,v in main.items()}
    (OUT/'status.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2))
    (OUT/'tvbox.json').write_text(json.dumps(dict(sites=[],lives=[dict(name='直播',type=0,url=SITE+'live.m3u',epg=epg)]),ensure_ascii=False))
    links=''.join(f'<p><a href="{f.name}">{f.name}</a></p>' for f in sorted(OUT.iterdir()) if f.is_file())
    (OUT/'index.html').write_text(f'<!doctype html><meta charset=utf-8><meta name="viewport" content="width=device-width"><title>电视直播</title><style>body{{max-width:44rem;margin:6vh auto;padding:1rem;font:18px/1.6 system-ui;color:#183248;overflow-wrap:anywhere}}a{{color:#006968}}</style><h1>电视直播</h1><p>{len(main)} 个频道 · {stats["lines"]} 条线路 · {stats["updated"][:16]} 北京时间</p><h2>TVBox 直播地址</h2><a href="live.m3u">{SITE}live.m3u</a><h2>全部文件</h2>'+links)

if __name__=='__main__':
    render(scan())
