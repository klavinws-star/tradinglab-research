from lab import *
import sqlite3,hashlib
from decimal import Decimal, ROUND_DOWN
from microstructure import levels
P=ROOT/"execution";P.mkdir(exist_ok=True)
U=("BTCUSDT","ETHUSDT","SOLUSDT")
BUDGETS=(100.,1000.,5000.)
COSTS=(.0015,.003)
PARTICIPATION=.25
MIN=60000
def floor_qty(q,step):
    return float((Decimal(str(q))/Decimal(str(step))).to_integral_value(rounding=ROUND_DOWN)*Decimal(str(step)))
def spend(asks,cash,participation=PARTICIPATION):
    q=0.;left=cash
    for p,v in asks:
        n=min(left,p*v*participation);q+=n/p;left-=n
        if left<=1e-8:return q
    return None
def fill(levels,qty,participation=PARTICIPATION):
    left=qty;value=0.
    for p,v in levels:
        q=min(left,v*participation);value+=q*p;left-=q
        if left<=max(1e-12,qty*1e-10):return value
    return None
def simulate(entry,exit,budget,fee,step,min_amount):
    qty=spend(entry["asks"],budget/(1+fee))
    if qty is None:return {"status":"ENTRY_DEPTH"}
    qty=floor_qty(qty,step)
    if qty<=0:return {"status":"MIN_QTY"}
    cost=fill(entry["asks"],qty)
    if cost is None or cost<min_amount:return {"status":"MIN_NOTIONAL"}
    gross=fill(exit["bids"],qty)
    if gross is None:return {"status":"EXIT_DEPTH","qty":qty}
    if gross<min_amount:return {"status":"EXIT_MIN_NOTIONAL","qty":qty}
    paid=cost*(1+fee);received=gross*(1-fee)
    return {"status":"OBSERVED","qty":qty,"paid":paid,"received":received,"net_pct":100*(received-paid)/budget,"entry_vwap":cost/qty,"exit_vwap":gross/qty,"unused_cash":budget-paid}
def instruments():
    out={}
    for s in U:
        x=public("/v5/market/instruments-info",category="spot",symbol=s)["result"]["list"][0]
        if x.get("status")!="Trading":raise ValueError("instrument unavailable "+s)
        l=x["lotSizeFilter"];step=float(l["basePrecision"]);mn=float(l["minOrderAmt"])
        if not math.isfinite(step) or not math.isfinite(mn) or step<=0 or mn<=0:raise ValueError("invalid lot filters")
        out[s]={"step":step,"min_amount":mn}
    return out
def fetch(s):
    try:
        x=public("/v5/market/orderbook",category="spot",symbol=s,limit=50)["result"];t=int(x.get("cts") or x["ts"]);received=now()
        if not -2000<=received-t<=15000:raise ValueError("stale book")
        b=levels(x["b"],True);a=levels(x["a"])
        if b[0][0]>=a[0][0]:raise ValueError("crossed book")
        return {"symbol":s,"exchange_ms":t,"received_ms":received,"bids":b,"asks":a}
    except Exception as e:return {"symbol":s,"error":str(e)[:250]}
def connect():
    c=sqlite3.connect(P/"books.sqlite",timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""CREATE TABLE IF NOT EXISTS books(id INTEGER PRIMARY KEY,symbol TEXT,t INTEGER,received INTEGER,book TEXT,step REAL,min_amount REAL,UNIQUE(symbol,t));
    CREATE TABLE IF NOT EXISTS intents(id INTEGER PRIMARY KEY,symbol TEXT,slot INTEGER,issued INTEGER,UNIQUE(symbol,slot));
    CREATE TABLE IF NOT EXISTS outcomes(intent INTEGER,latency INTEGER,budget REAL,fee REAL,status TEXT,entry_id INTEGER,exit_id INTEGER,detail TEXT,PRIMARY KEY(intent,latency,budget,fee));""")
    return c
def choose(c,s,due,grace):
    x=c.execute("SELECT id,t,received,book,step,min_amount FROM books WHERE symbol=? AND t>=? AND received>=? AND received<=? ORDER BY received,t LIMIT 1",(s,due,due,due+grace)).fetchone()
    return x
def update(c,t):
    # Register time-based control observations, not trading signals.
    slot=t//(15*MIN)*15*MIN
    if 0<=t-slot<=3*MIN:
        for s in U:c.execute("INSERT OR IGNORE INTO intents(symbol,slot,issued) VALUES(?,?,?)",(s,slot,t))
    for id,s,issued in c.execute("SELECT id,symbol,issued FROM intents WHERE issued>=?",(t-3*HOUR,)).fetchall():
        for latency in (0,120000,240000):
            due=issued+latency;entry=choose(c,s,due,150000)
            if entry is None and t<due+150000:continue
            exit=None
            if entry:
                end=entry[1]+15*MIN;exit=choose(c,s,end,150000)
                if exit is None and t<end+150000:continue
            for budget in BUDGETS:
                for fee in COSTS:
                    if not entry:res={"status":"MISSED_ENTRY"}
                    elif not exit:res={"status":"MISSED_EXIT"}
                    else:res=simulate(json.loads(entry[3]),json.loads(exit[3]),budget,fee,entry[4],max(entry[5],exit[5]))
                    c.execute("INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?,?,?,?,?)",(id,latency,budget,fee,res["status"],entry[0] if entry else None,exit[0] if exit else None,json.dumps(res,allow_nan=False)))
def report(c):
    out=[]
    for latency,budget,fee,n,ok in c.execute("SELECT latency,budget,fee,count(*),sum(status='OBSERVED') FROM outcomes GROUP BY latency,budget,fee"):
        a=[json.loads(r[0])["net_pct"] for r in c.execute("SELECT detail FROM outcomes WHERE latency=? AND budget=? AND fee=? AND status='OBSERVED'",(latency,budget,fee))]
        out.append({"latency_seconds":latency/1000,"budget":budget,"fee_per_side":fee,"n":n,"observed":ok,"mean_net_pct":float(np.mean(a)) if a else None})
    return {"books":c.execute("SELECT count(*) FROM books").fetchone()[0],"intents":c.execute("SELECT count(*) FROM intents").fetchone()[0],"outcomes":c.execute("SELECT count(*) FROM outcomes").fetchone()[0],"groups":out}
def main():
    status={"at":iso(now()),"mode":"OBSERVATION_ONLY","real_orders":False}
    try:
        m=read(P/"instruments.json",{})
        if now()-m.get("observed_ms",0)>24*HOUR:
            m={"observed_ms":now(),"symbols":instruments()};atomic(P/"instruments.json",m)
        with ThreadPoolExecutor(max_workers=3) as ex:rows=list(ex.map(fetch,U))
        with connect() as c:
            for r in rows:
                if "error" in r:continue
                s=r["symbol"];i=m["symbols"][s]
                c.execute("INSERT OR IGNORE INTO books(symbol,t,received,book,step,min_amount) VALUES(?,?,?,?,?,?)",(s,r["exchange_ms"],r["received_ms"],json.dumps(r,allow_nan=False),i["step"],i["min_amount"]))
            update(c,now());status["summary"]=report(c)
        status["health"]="OK" if all("error" not in r for r in rows) else "DEGRADED"
        status["errors"]=[r for r in rows if "error" in r]
        status["note"]="Time-based control intents, not a strategy; independent 50-level snapshots, 25% of visible depth, full quantity matched, no partial fill or market impact model. Delays are minimum 0/120/240 seconds plus sampling lag. Assumed fees, spot only. Not actual fills."
    except Exception as e:status.update(health="DEGRADED",error=str(e),trace=traceback.format_exc()[-2000:])
    atomic(P/"status.json",status);print(json.dumps(status))
if __name__=="__main__":main()
