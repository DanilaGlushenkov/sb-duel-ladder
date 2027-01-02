"""Builds the duel ladder missions and keeps SB_Duels_1v1_Join_Now.blk on the plane of the next official SB Air 1x1 tournament.

  python tools/update.py                 look at tss.warthunder.com, switch if needed
  python tools/update.py --plane yak-3   choose the plane by hand
  python tools/update.py --offline       only rebuild the files
"""
import argparse, datetime, json, os, re, sys, time, urllib.parse, urllib.request
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT=os.path.join(ROOT,"missions"); T=os.path.join(ROOT,"tools")
SITE="https://tss.warthunder.com/"; LIVE="SB_Duels_1v1_Join_Now"; OLD="SB_Duel_Ladder"; LIMIT=512*1024
load=lambda n,d:json.load(open(os.path.join(T,n),encoding="utf-8")) if os.path.exists(os.path.join(T,n)) else d
def save(path,text):
    if os.path.exists(path) and open(path,encoding="utf-8",newline="").read()==text: return
    with open(path,"w",encoding="utf-8",newline="\n") as f: f.write(text)
def title(name): return ("SB_Duel_"+re.sub(r"[^A-Za-z0-9]","",name))[:24]      # the game allows 24 letters, spaces are refused by the server
def ask(params,post=False):
    q=urllib.parse.urlencode(params); url=SITE+"functions.php"+("" if post else "?"+q)
    rq=urllib.request.Request(url,data=q.encode() if post else None,headers={"User-Agent":"sb-duel-ladder (github.com/DanilaGlushenkov)"})
    for i in range(3):
        try: return json.loads(urllib.request.urlopen(rq,timeout=60).read().decode("utf-8"))
        except Exception as e: err=e; time.sleep(5*(i+1))
    raise err
def upcoming(rows,now):
    r=[x for x in rows if (x.get("nameEN") or "").strip()=="SB Air 1x1" and int(x.get("timeFinal") or 0)>now]
    return sorted(r,key=lambda x:int(x["dateStartTournament"]))
def plane_of(detail):
    """first normal plane; reskins and copies of other nations have a special sign before the name"""
    T=detail.get("allTechnics") or {}
    c=[(p["image"],land,p["name"].strip()) for land,L in T.items() for p in L] if isinstance(T,dict) else []
    if not c: return None                                  # tournament is listed, plane not published yet
    good=[x for x in c if re.match(r"[A-Za-z0-9]",x[2])] or c
    p,land,name=good[0]; land=land.replace("country_","")
    if not (re.fullmatch(r"[a-z0-9_\-]+",p) and re.fullmatch(r"[a-z]+",land)): raise ValueError(f"strange plane: {good[0]}")
    return p,land,re.sub(r'[^A-Za-z0-9 .\-/]',"",name).strip()
def start_speed(p):
    """start speed of the official duels (true airspeed, km/h): SpawnSpeed of the flight model if it has one, else 420"""
    try:
        u="https://raw.githubusercontent.com/gszabi99/War-Thunder-Datamine/master/aces.vromfs.bin_u/gamedata/flightmodels/fm/"+p+".blkx"
        v=float(json.loads(urllib.request.urlopen(u,timeout=60).read()).get("SpawnSpeed") or 420)
        return round(v,1) if 200<=v<=900 else 420
    except Exception as e: print("::warning::no start speed for",p,e); return 420
def add_plane(planes,p,land,name):
    if p in planes: return
    if title(name) in [title(q["name"]) for q in planes.values()]: name=re.sub(r"[^A-Za-z0-9]","",p)[:16]   # two planes must not share one file
    planes[p]={"name":name,"speed":start_speed(p),"nations":{land:[p]}}
def add_nations(planes,p,detail):
    """the same aircraft of other nations, as the official tournament allows it"""
    for land,L in detail["allTechnics"].items():
        land=land.replace("country_","")
        for u in (q["image"] for q in L):
            if not (re.fullmatch(r"[a-z]+",land) and re.fullmatch(r"[a-z0-9_\-]+",u)): continue
            M=planes[p]["nations"].setdefault(land,[])
            if u not in M: M.append(u); print("allowed too:",p,"<-",land,u)
def mission(p,q,t):
    s=open(os.path.join(T,"base.blk"),encoding="utf-8").read(); N=q["nations"]
    units="".join(f"{u}:b=yes\n" for L in N.values() for u in L)
    slots="".join(f"country_{c}{{\n"+"".join(f"{u}{{\ncrewSkillsPercent:i=100\nallWeapons:b=yes\nallModifications:b=yes\n}}\n" for u in L)+"}\n" for c,L in N.items())
    for a,b in(("@UNITS@",units),("@SLOTS@",slots),("@NAME@",q["name"]),("@TITLE@",t),("@SPEED@",f"{q['speed']:g}")): s=s.replace(a,b)
    if re.search("@(UNITS|SLOTS|NAME|TITLE|SPEED)@",s) or len(s.encode())>=LIMIT or s.count("{")!=s.count("}") or p+":b=yes" not in s: raise ValueError("bad mission file: "+t)
    return s
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--plane",default=""); ap.add_argument("--offline",action="store_true"); a=ap.parse_args()
    planes=load("planes.json",{}); state=load("state.json",{"plane":"la-5fn","next":[]}); now=time.time()
    if a.plane:
        if a.plane not in planes: sys.exit("unknown plane. Known: "+", ".join(planes))
        state["plane"]=a.plane
    elif not a.offline:
        nxt=[]
        rows=ask({"action":"GetActiveTournaments","countCard":15},post=True)["data"]; seen=state.get("seen",[])
        for x in upcoming(rows,0):                                  # finished ones: only once, for the list of allowed nations
            i=int(x["tournamentID"])
            if int(x["timeFinal"])>now or i in seen: continue
            try:
                d=ask({"action":"DetailTournament","id":i}); f=plane_of(d)
                if f: add_plane(planes,*f); add_nations(planes,f[0],d)
                seen=(seen+[i])[-60:]
            except Exception as e: print("::warning::old tournament",i,e)
        state["seen"]=seen
        for x in upcoming(rows,now)[:4]:
            d=ask({"action":"DetailTournament","id":x["tournamentID"]}); f=plane_of(d)
            if f: add_plane(planes,*f); add_nations(planes,f[0],d)
            nxt.append({"id":int(x["tournamentID"]),"start":int(x["dateStartTournament"]),"plane":f[0] if f else ""})
        if nxt and nxt[0]["plane"]: state["plane"]=nxt[0]["plane"]
        else: print("::warning::next SB Air 1x1 or its plane is not published yet, plane stays",state["plane"])
        state["next"]=nxt
    os.makedirs(OUT,exist_ok=True)
    for p,q in planes.items(): save(os.path.join(OUT,title(q["name"])+".blk"),mission(p,q,title(q["name"])))
    p=state["plane"]; 
    for t in (LIVE,OLD): save(os.path.join(OUT,t+".blk"),mission(p,planes[p],LIVE))      # OLD = first link, still in use; same name inside, because the game filters the planes only if the title in the list = the name inside
    save(os.path.join(T,"planes.json"),json.dumps(planes,indent=1,ensure_ascii=False)+"\n"); save(os.path.join(T,"state.json"),json.dumps(state,indent=1)+"\n")
    # no https:// on purpose: the game sends POST, GitHub refuses it (403); via http it is redirected and becomes a normal GET
    raw=f"raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY','DanilaGlushenkov/sb-duel-ladder')}/main/missions/"
    utc=lambda t,h=0:datetime.datetime.fromtimestamp(t+h*3600,datetime.timezone.utc)
    def day_en(t): return utc(t).strftime("%a %d %b %Y, %H:%M UTC")
    def day_ru(t):
        d=utc(t,3); return f"{'пн вт ср чт пт сб вс'.split()[d.weekday()]} {d:%d.%m.%Y, %H:%M} МСК"
    LANDS={"germany":("Germany","Германия"),"ussr":("USSR","СССР"),"usa":("USA","США"),"britain":("Britain","Британия"),"japan":("Japan","Япония"),"china":("China","Китай"),"italy":("Italy","Италия"),"france":("France","Франция"),"sweden":("Sweden","Швеция"),"israel":("Israel","Израиль")}
    for ru,(src,dst,day,none,link) in enumerate((("README.template.md","README.md",day_en,"not published yet","details"),("README.ru.template.md","README.ru.md",day_ru,"ещё не объявлен","подробнее"))):
        R=open(os.path.join(T,src),encoding="utf-8").read()
        rows="\n".join(f"| {day(x['start'])} | {'**'+planes[x['plane']]['name']+'**' if x['plane'] else none} | [{link}]({SITE}index.php?action=tournament&id={x['id']}) |" for x in state["next"]) or f"| {none} | | |"
        table="\n".join(f"| {q['name']} | {', '.join(LANDS.get(c,(c,c))[ru] for c in q['nations'])} | `{title(q['name'])}` | `{raw}{title(q['name'])}.blk` |" for q in sorted(planes.values(),key=lambda q:q["name"]))
        for k,v in(("@NOW@",planes[p]['name']),("@TITLE@",LIVE),("@LIVE@",raw+LIVE+".blk"),("@NEXT@",rows),("@PLANES@",table)): R=R.replace(k,v)
        save(os.path.join(ROOT,dst),R)
    print("live plane:",planes[p]['name'])
if __name__=="__main__": main()
