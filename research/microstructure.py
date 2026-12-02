from lab import *
import sqlite3
P=ROOT/"microstructure";P.mkdir(exist_ok=True)
MARKETS=[("spot",s) for s in ("BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","LINKUSDT","DOGEUSDT")]+[("linear",s) for s in ("BTCUSDT","ETHUSDT","SOLUSDT","ZECUSDT","HYPEUSDT")]
HORIZONS=(5,15,60)
NOTIONALS=(100.,1000.,5000.)
FEE=.0015
def levels(rows,reverse=False):
    a=[(float(p),float(q)) for p,q in rows]
    if not a or any(not math.isfinite(p) or not math.isfinite(q) or p<=0 or q<=0 for p,q in a):raise ValueError("invalid level")
    if a!=sorted(a,key=lambda x:x[0],reverse=reverse) or len({p for p,q in a})!=len(a):raise ValueError("invalid book ordering")
    return a
def sweep(a,usd):
    remain=usd;qty=0.
    for p,q in a:
        used=min(remain,p*q);qty+=used/p;remain-=used
        if remain<=1e-8:return usd/qty
    return None
def metrics(b,a):
    if b[0][0]>=a[0][0]:raise ValueError("crossed book")
    mid=(b[0][0]+a[0][0])/2
    bv=sum(p*q for p,q in b if p>=mid*.999);av=sum(p*q for p,q in a if p<=mid*1.001)
    micro=(a[0][0]*b[0][1]+b[0][0]*a[0][1])/(a[0][1]+b[0][1])
    out={"mid":mid,"bid":b[0][0],"ask":a[0][0],"spread_bps":(a[0][0]-b[0][0])/mid*10000,"bid_depth_10bps":bv,"ask_depth_10bps":av,"imbalance_10bps":(bv-av)/(bv+av) if bv+av else None,"microprice_bps":(micro/mid-1)*10000,"sweeps":{}}
    for n in NOTIONALS:
        buy=sweep(a,n);sell=sweep(b,n)
        out["sweeps"][str(int(n))]={"buy_vwap":buy,"sell_vwap":sell,"roundtrip_bps":(buy/sell-1)*10000 if buy and sell else None}
    return out
def fetch(pair):
    cat,s=pair
    try:
        x=public("/v5/market/orderbook",category=cat,symbol=s,limit=50);r=x["result"];t=int(r.get("cts") or r["ts"]);received=now()
        if not -2000<=received-t<=15000:raise ValueError("stale exchange book")
        b=levels(r["b"],True);a=levels(r["a"])
        return {"category":cat,"symbol":s,"exchange_ms":t,"received_ms":received,**metrics(b,a)}
    except Exception as e:return {"category":cat,"symbol":s,"error":str(e)[:200]}
def dbopen():
    c=sqlite3.connect(P/"observations.sqlite",timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, category TEXT,symbol TEXT,t INTEGER,received INTEGER,mid REAL,bid REAL,ask REAL,spread REAL,imb REAL,buy REAL,sell REAL,raw TEXT,UNIQUE(category,symbol,t));
    CREATE TABLE IF NOT EXISTS outcomes(snapshot_id INTEGER,h INTEGER,status TEXT,observed INTEGER,delay_ms INTEGER,mid_ret REAL,net_long REAL,net_short REAL,PRIMARY KEY(snapshot_id,h));
    CREATE INDEX IF NOT EXISTS ix_snap ON snapshots(category,symbol,t);""")
    return c
def persist(c,rows):
    for r in rows:
        if "error" in r:continue
        sw=r["sweeps"]["1000"]
        c.execute("INSERT OR IGNORE INTO snapshots(category,symbol,t,received,mid,bid,ask,spread,imb,buy,sell,raw) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(r["category"],r["symbol"],r["exchange_ms"],r["received_ms"],r["mid"],r["bid"],r["ask"],r["spread_bps"],r["imbalance_10bps"],sw["buy_vwap"],sw["sell_vwap"],json.dumps(r,allow_nan=False)))
    for r in rows:
        if "error" in r:continue
        t=r["exchange_ms"];sw=r["sweeps"]["1000"];cat=r["category"];sym=r["symbol"]
        for h in HORIZONS:
            due=h*60000
            old=c.execute("SELECT id,t,mid,buy,sell FROM snapshots s WHERE category=? AND symbol=? AND t<=? AND NOT EXISTS(SELECT 1 FROM outcomes o WHERE o.snapshot_id=s.id AND o.h=?)",(cat,sym,t-due,h)).fetchall()
            for id,ts,mid,buy,sell in old:
                late=t-ts-due
                if late>150000:
                    c.execute("INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?,?,?,?,?)",(id,h,"MISSED",t,late,None,None,None));continue
                # Fixed quote-notional approximations, not quantity-exact exchange fills.
                lr=(sw["sell_vwap"]*(1-FEE)/(buy*(1+FEE))-1) if buy and sw["sell_vwap"] else None
                sr=(sell*(1-FEE)-sw["buy_vwap"]*(1+FEE))/sell if sell and sw["buy_vwap"] and cat=="linear" else None
                c.execute("INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?,?,?,?,?)",(id,h,"OBSERVED",t,late,r["mid"]/mid-1,lr,sr))
    c.commit()
def summary(c):
    total=c.execute("SELECT count(*) FROM snapshots").fetchone()[0]
    n=c.execute("SELECT count(*) FROM outcomes WHERE status='OBSERVED'").fetchone()[0]
    missed=c.execute("SELECT count(*) FROM outcomes WHERE status='MISSED'").fetchone()[0]
    groups=c.execute("""SELECT s.category,o.h,CASE WHEN s.imb>=.25 THEN 'BID_HEAVY' WHEN s.imb<=-.25 THEN 'ASK_HEAVY' ELSE 'BALANCED' END AS band,count(*),avg(o.mid_ret),avg(o.net_long),avg(o.net_short) FROM outcomes o JOIN snapshots s ON s.id=o.snapshot_id WHERE o.status='OBSERVED' AND s.imb IS NOT NULL GROUP BY s.category,o.h,band""").fetchall()
    return {"snapshots":total,"labelled":n,"missed":missed,"groups":[{"category":a,"minutes":h,"imbalance":b,"n":n,"mean_mid_pct":m*100 if m is not None else None,"mean_net_long_pct":l*100 if l is not None else None,"mean_net_short_pct":s*100 if s is not None else None} for a,h,b,n,m,l,s in groups]}
def main():
    status={"at":iso(now()),"mode":"OBSERVATION_ONLY","real_orders":False}
    try:
        with ThreadPoolExecutor(max_workers=4) as ex:rows=list(ex.map(fetch,MARKETS))
        with dbopen() as c:persist(c,rows);status["summary"]=summary(c)
        status["rows"]=rows;status["valid"]=sum("error" not in r for r in rows);status["health"]="OK" if status["valid"]==len(MARKETS) else "DEGRADED"
        status["note"]="50-level snapshots, not full order-flow or actual fills. Approximate $1000 sweep label includes fees; funding omitted on short observations. Correlated observations, descriptive only."
    except Exception as e:status["health"]="DEGRADED";status["error"]=str(e);status["trace"]=traceback.format_exc()[-2000:]
    status["finished"]=iso(now());atomic(P/"status.json",status);print(json.dumps({k:v for k,v in status.items() if k!="rows"}))
if __name__=="__main__":main()
