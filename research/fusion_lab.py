from lab import *
import sqlite3,hashlib
P=ROOT/"fusion";P.mkdir(exist_ok=True)
U=("BTCUSDT","ETHUSDT","SOLUSDT")
PRICE=["r1","r4","r24","rel4","rel24","vol24","dist24","volume_z","btc24"]
EXTRA=["funding","basis","log_oi","book_imb","spread","flow","liq_ratio","DFF","DGS10","DTWEXBGS","WALCL","CPIAUCSL","UNRATE","VIXCLS","news24"]
F=PRICE+EXTRA
MIN=60000
def ms(x):return int(pd.Timestamp(x).timestamp()*1000)
def fresh(x,t,ttl,field="at"):
    try:
        a=x[field];stamp=int(a) if isinstance(a,(int,float)) else ms(a)
        return 0<=t-stamp<=ttl
    except Exception:return False
def dbopen():
    c=sqlite3.connect(P/"evidence.sqlite",timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""CREATE TABLE IF NOT EXISTS features(id INTEGER PRIMARY KEY,symbol TEXT,bar INTEGER,issued INTEGER,values_json TEXT,provenance_json TEXT,complete INTEGER,UNIQUE(symbol,bar));
    CREATE TABLE IF NOT EXISTS entries(id INTEGER PRIMARY KEY,t INTEGER,bid REAL,ask REAL,mid REAL);
    CREATE TABLE IF NOT EXISTS outcomes(id INTEGER PRIMARY KEY,status TEXT,t INTEGER,mid_ret REAL,net_long REAL);
    CREATE TABLE IF NOT EXISTS predictions(id INTEGER PRIMARY KEY,model_id TEXT,issued INTEGER,price_pred REAL,fusion_pred REAL);""")
    return c
def safe(v):
    try:return float(v) if math.isfinite(float(v)) else None
    except (ValueError,TypeError):return None
def capture(t):
    cur=(t//HOUR-1)*HOUR
    d=dataset();d=d[(d.t==cur)&d.complete&d.symbol.isin(U)]
    intel=read(ROOT/"market_intel/status.json",{});book=read(ROOT/"microstructure/status.json",{});macro=read(ROOT/"macro/status.json",{});news=read(ROOT/"official_news/status.json",{})
    im={r["symbol"]:r for r in intel.get("rows",[])} if fresh(intel,t,8*MIN) and intel.get("health")=="OK" else {}
    bm={r["symbol"]:r for r in book.get("rows",[]) if r.get("category")=="spot" and "error" not in r and fresh(r,t,4*MIN,"received_ms")}
    # Data are read from the prospectively frozen flow database.
    flows={}
    with sqlite3.connect(ROOT/"flow_research/forward.sqlite",timeout=10) as c:
        c.execute("PRAGMA query_only=ON")
        for s in U:
            x=c.execute("SELECT id,issued_ms,flow,liq_ratio FROM features WHERE symbol=? AND category='spot' AND issued_ms<=? AND issued_ms>=? ORDER BY issued_ms DESC LIMIT 1",(s,t,t-6*MIN)).fetchone()
            if x:flows[s]=x
    macrovals={};macrometa={}
    for k in EXTRA[7:-1]:
        v=macro.get("series",{}).get(k,{})
        if v.get("health")=="OK" and fresh(v,t,2*HOUR,"observed_ms"):
            macrovals[k]=safe(v.get("latest"));macrometa[k]={"seen":v.get("observed_ms"),"observation":v.get("last"),"sha256":v.get("sha256")}
    news24=None
    # Feed health separated from inaccessible calendar.
    if fresh(news,t,12*MIN,"finished") and len(news.get("feeds",{}))==5 and all(v.get("health")=="OK" for v in news["feeds"].values()):
        with sqlite3.connect(ROOT/"official_news/events.sqlite",timeout=10) as c:
            c.execute("PRAGMA query_only=ON")
            news24=c.execute("SELECT count(*) FROM events WHERE seen_ms<=? AND published_ms BETWEEN ? AND ? AND category!='SEC_OTHER' AND seen_ms-published_ms BETWEEN 0 AND 900000",(t,t-24*HOUR,t)).fetchone()[0]
    out=[]
    for row in d.itertuples():
        s=row.symbol;i=im.get(s,{});b=bm.get(s,{});fl=flows.get(s)
        vals={k:safe(getattr(row,k)) for k in PRICE}
        oi=safe(i.get("open_interest_usdt"))
        vals.update(funding=safe(i.get("funding_rate")),basis=safe(i.get("basis_bps")),log_oi=math.log1p(oi) if oi is not None and oi>=0 else None,book_imb=safe(b.get("imbalance_10bps")),spread=safe(b.get("spread_bps")),flow=safe(fl[2]) if fl else None,liq_ratio=safe(fl[3]) if fl else None,news24=news24)
        # use linear flow for liquidation exposure; spot has no liquidation stream
        with sqlite3.connect(ROOT/"flow_research/forward.sqlite",timeout=10) as c:
            x=c.execute("SELECT id,issued_ms,liq_ratio FROM features WHERE symbol=? AND category='linear' AND issued_ms<=? AND issued_ms>=? ORDER BY issued_ms DESC LIMIT 1",(s,t,t-6*MIN)).fetchone()
        vals["liq_ratio"]=safe(x[2]) if x else None
        vals.update({k:macrovals.get(k) for k in EXTRA[7:-1]})
        provenance={"candle_close_ms":cur+HOUR,"intel_at":intel.get("at") if i else None,"book_received":b.get("received_ms"),"spot_flow_id":fl[0] if fl else None,"linear_flow_id":x[0] if x else None,"macro":macrometa,"news_at":news.get("finished") if news24 is not None else None}
        out.append((s,cur,vals,provenance))
    return out
def fit(x,y):
    mu=x.mean(0);sd=np.maximum(x.std(0),1e-8);z=np.clip((x-mu)/sd,-6,6);a=float(y.mean());w=np.linalg.solve(z.T@z+100*np.eye(x.shape[1]),z.T@(y-a))
    return {"mu":mu.tolist(),"sd":sd.tolist(),"w":w.tolist(),"a":a}
def pred(x,m):return np.clip((x-np.asarray(m["mu"]))/np.asarray(m["sd"]),-6,6)@m["w"]+m["a"]
def training(c,t):
    rows=c.execute("SELECT f.issued,f.values_json,o.t,o.mid_ret FROM features f JOIN outcomes o ON f.id=o.id WHERE f.complete=1 AND o.status='OBSERVED' AND o.t<? ORDER BY f.issued",(t,)).fetchall()
    days=len({r[0]//(24*HOUR) for r in rows})
    info={"labelled_complete":len(rows),"distinct_days":days,"gate":"WAITING_FOR_DATA","min_days":60,"min_rows":600}
    if days<60 or len(rows)<600:return info,None
    x=np.array([[json.loads(r[1])[k] for k in F] for r in rows]);y=np.array([r[3] for r in rows]);times=np.array([r[0] for r in rows]);ends=np.array([r[2] for r in rows]);cut=t-30*24*HOUR
    tr=ends<cut;te=times>=cut
    if tr.sum()<300 or te.sum()<200 or len(set(times[tr]//(24*HOUR)))<30 or len(set(times[te]//(24*HOUR)))<20:return info,None
    a=fit(x[tr,:len(PRICE)],y[tr]);b=fit(x[tr],y[tr]);pa=pred(x[te,:len(PRICE)],a);pb=pred(x[te],b)
    info.update(gate="EXPLORATORY_EVALUATED",train_rows=int(tr.sum()),test_rows=int(te.sum()),price_mae=float(np.abs(pa-y[te]).mean()),fusion_mae=float(np.abs(pb-y[te]).mean()),zero_mae=float(np.abs(y[te]).mean()))
    # Fit final challenger on matured labels only, not a trading approval.
    pack={"trained_ms":t,"last_label_ms":int(ends.max()),"features":F,"price":fit(x[:,:len(PRICE)],y),"fusion":fit(x,y),"source_hash":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    pack["id"]=hashlib.sha256(json.dumps(pack,sort_keys=True).encode()).hexdigest()[:20]
    atomic(P/("model_"+pack["id"]+".json"),pack);atomic(P/"model.json",pack)
    return info,pack
def settle(c,qt,t):
    rows=c.execute("SELECT f.id,f.symbol,f.issued,e.t,e.ask,e.mid FROM features f LEFT JOIN entries e ON f.id=e.id LEFT JOIN outcomes o ON f.id=o.id WHERE o.id IS NULL").fetchall()
    for id,s,issued,entry,ask,mid in rows:
        q=qt.get(s)
        ok=q and 0<=t-q["at"]<=30000
        if entry is None:
            if t-issued>8*MIN:c.execute("INSERT INTO outcomes VALUES(?,?,?,?,?)",(id,"MISSED_ENTRY",t,None,None))
            elif ok and issued<=q["at"]:c.execute("INSERT INTO entries VALUES(?,?,?,?,?)",(id,q["at"],q["bid"],q["ask"],(q["bid"]+q["ask"])/2))
        elif t>=entry+4*HOUR:
            due=entry+4*HOUR
            if t-due>8*MIN:c.execute("INSERT INTO outcomes VALUES(?,?,?,?,?)",(id,"MISSED_EXIT",t,None,None))
            elif ok and q["at"]>=due:c.execute("INSERT INTO outcomes VALUES(?,?,?,?,?)",(id,"OBSERVED",q["at"],((q["bid"]+q["ask"])/2)/mid-1,q["bid"]*(1-COST)/(ask*(1+COST))-1))
def main():
    status={"at":iso(now()),"mode":"OBSERVATION_ONLY","real_orders":False}
    try:
        with dbopen() as c:
            t=now();cur=(t//HOUR-1)*HOUR
            pack=read(P/"model.json",None);traininfo=read(P/"training.json",{})
            if not traininfo or t-traininfo.get("checked_ms",0)>=24*HOUR:
                traininfo,pack=training(c,t);traininfo["checked_ms"]=t;atomic(P/"training.json",traininfo)
            if t-cur-HOUR<=10*MIN:
                rows=capture(t);issued=now()
                for s,bar,v,prov in rows:
                    complete=int(all(v.get(k) is not None for k in F))
                    r=c.execute("INSERT OR IGNORE INTO features(symbol,bar,issued,values_json,provenance_json,complete) VALUES(?,?,?,?,?,?)",(s,int(bar),issued,json.dumps(v,allow_nan=False),json.dumps(prov,allow_nan=False),complete))
                    if r.rowcount and complete and pack and pack["last_label_ms"]<issued and pack["source_hash"]==hashlib.sha256(Path(__file__).read_bytes()).hexdigest() and issued-pack["trained_ms"]<48*HOUR:
                        x=np.array([[v[k] for k in F]]);a=float(pred(x[:,:len(PRICE)],pack["price"])[0]);b=float(pred(x,pack["fusion"])[0])
                        c.execute("INSERT INTO predictions VALUES(?,?,?,?,?)",(r.lastrowid,pack["id"],issued,a,b))
                c.commit()
            pending=c.execute("SELECT count(*) FROM features f LEFT JOIN outcomes o ON f.id=o.id WHERE o.id IS NULL").fetchone()[0]
            if pending:
                try:qt=quotes()
                except Exception as e:qt={};status["quote_error"]=str(e)[:250]
                settle(c,qt,now())
            scored=c.execute("SELECT p.price_pred,p.fusion_pred,o.mid_ret FROM predictions p JOIN outcomes o ON p.id=o.id WHERE o.status='OBSERVED'").fetchall()
            if scored:
                a=np.asarray(scored);status["prospective_scores"]={"n":len(a),"price_mae":float(np.abs(a[:,0]-a[:,2]).mean()),"fusion_mae":float(np.abs(a[:,1]-a[:,2]).mean()),"zero_mae":float(np.abs(a[:,2]).mean())}
            status.update(health="DEGRADED" if "quote_error" in status else "OK",features=c.execute("SELECT count(*) FROM features").fetchone()[0],complete=c.execute("SELECT count(*) FROM features WHERE complete=1").fetchone()[0],outcomes=dict(c.execute("SELECT status,count(*) FROM outcomes GROUP BY status").fetchall()),training=traininfo,predictions=c.execute("SELECT count(*) FROM predictions").fetchone()[0])
            latest=c.execute("SELECT symbol,values_json FROM features ORDER BY issued DESC LIMIT 3").fetchall()
            status["latest_missing"]={s:[k for k,v in json.loads(x).items() if v is None] for s,x in latest}
        status["note"]="Prospective collection only; 24 features, hourly snapshots. No historical macro backfill as known-at-time. Train gate 60 distinct days, purged chronological comparison to price-only and zero. No real orders."
    except Exception as e:status.update(health="DEGRADED",error=str(e),trace=traceback.format_exc()[-2000:])
    atomic(P/"status.json",status);print(json.dumps(status))
if __name__=="__main__":main()
