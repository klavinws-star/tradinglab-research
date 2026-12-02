from pathlib import Path
import os, json, time, math, traceback, html, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import requests

ROOT=Path(__file__).resolve().parent
OLD=ROOT/"legacy_disabled"
DATA=ROOT/"data"; DATA.mkdir(exist_ok=True)
SYMS=("BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","LINKUSDT","DOGEUSDT","SUIUSDT","AVAXUSDT")
HOUR=3600000
COST=.0015  # assumed fee + slippage per side; stress doubles
HORIZON=4
FEATURES=["r1","r4","r24","rel4","rel24","vol24","dist24","volume_z","btc24"]
BASE="https://api.bybit.com"
def now(): return int(time.time()*1000)
def iso(t): return pd.Timestamp(t,unit="ms",tz="UTC").isoformat()
def read(p,default):
    try:return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError,ValueError):return default
def atomic(p,o):
    tmp=p.with_suffix(p.suffix+".tmp"); tmp.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8"); os.replace(tmp,p)
def log(event,**kw):
    with (ROOT/"journal.ndjson").open("a",encoding="utf-8") as f:f.write(json.dumps({"at":iso(now()),"event":event,**kw},ensure_ascii=False,allow_nan=False)+"\n")
def public(endpoint,**params):
    r=requests.get(BASE+endpoint,params=params,timeout=(4,7));r.raise_for_status()
    x=r.json()
    if x.get("retCode")!=0:raise ValueError("Bybit retCode "+str(x.get("retCode"))+" "+str(x.get("retMsg")))
    return x
def candles(sym,pages):
    p=DATA/(sym+".json"); old=read(p,[])
    rows={int(x[0]):x for x in old}
    end=now()
    for _ in range(pages):
        a=public("/v5/market/kline",category="spot",symbol=sym,interval="60",limit=1000,end=end)["result"]["list"]
        if not a:break
        for r in a:
            z=[int(r[0]),*[float(v) for v in r[1:6]]]
            if z[0]+HOUR<=now() and min(z[1:5])>0 and z[2]>=max(z[1],z[4],z[3]) and z[3]<=min(z[1],z[4]) and z[5]>=0:rows[z[0]]=z
        end=min(int(x[0]) for x in a)-1
        time.sleep(.15)
    out=sorted(rows.values())
    if not out:raise ValueError("empty")
    atomic(p,out)
    return sym,len(out),iso(out[-1][0])
def fetch_all(pages):
    out={}
    def one(s):
        try:return s,{"ok":True,"rows":candles(s,pages)[1]}
        except Exception as e:return s,{"ok":False,"error":str(e)[:250]}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for s,v in ex.map(one,SYMS):out[s]=v
    return out
def frame(rows):
    a=pd.DataFrame(rows,columns=["t","open","high","low","close","volume"])
    a=a.drop_duplicates("t").sort_values("t").set_index("t")
    # Explicit gaps stay NaN, no forward fill across missing candles.
    a=a.reindex(range(int(a.index.min()),int(a.index.max())+HOUR,HOUR))
    return a
def features(a,btc):
    c=a.close; v=np.log1p(a.volume)
    f=pd.DataFrame(index=a.index)
    for k in (1,4,24):f["r"+str(k)]=np.log(c/c.shift(k))
    f["btc24"]=btc
    f["rel4"]=f.r4-btc.attrs["r4"]
    f["rel24"]=f.r24-btc
    f["vol24"]=f.r1.rolling(24).std()
    f["dist24"]=np.log(c/c.rolling(24).max())
    f["volume_z"]=(v-v.rolling(24).mean())/(v.rolling(24).std()+1e-8)
    # Signal at candle close, enter next open, exit four hours later.
    f["target"]=a.open.shift(-5)/a.open.shift(-1)-1
    f["entry"]=a.open.shift(-1)
    f["exit"]=a.open.shift(-5)
    f["label_end"]=f.index+5*HOUR
    f["complete"]=a.close.rolling(25,min_periods=25).count()==25
    return f.replace([np.inf,-np.inf],np.nan)
def dataset():
    raw={s:read(DATA/(s+".json"),[]) for s in SYMS}
    if len(raw["BTCUSDT"])<200:raise ValueError("BTC data insufficient")
    fs={s:frame(r) for s,r in raw.items() if len(r)>=200}
    b=fs["BTCUSDT"].close; btc=np.log(b/b.shift(24));btc.attrs["r4"]=np.log(b/b.shift(4))
    return pd.concat([features(a,btc).assign(symbol=s,t=lambda x:x.index) for s,a in fs.items()],ignore_index=True)
def fit(d):
    x=d[FEATURES].to_numpy(float);y=d.target.to_numpy(float)
    mu=x.mean(0);sd=np.maximum(x.std(0),1e-8);z=np.clip((x-mu)/sd,-6,6)
    intercept=y.mean();w=np.linalg.solve(z.T@z+100*np.eye(len(FEATURES)),z.T@(y-intercept))
    return {"mu":mu.tolist(),"sd":sd.tolist(),"weights":w.tolist(),"intercept":float(intercept),"rows":len(d)}
def predict(d,m):
    return np.clip((d[FEATURES].to_numpy(float)-m["mu"])/m["sd"],-6,6)@m["weights"]+m["intercept"]
def returns(d,method,cost):
    a=d.sort_values(["t","symbol"]); next_t=-1; r=[]; trades=[]
    for t,g in a.groupby("t"):
        if t<next_t:continue
        if method=="cash":continue
        score=g["prediction"] if method=="ridge" else g["rel24"]
        i=score.idxmax();row=g.loc[i]
        if method=="ridge" and score.loc[i]<=2*COST:continue
        if method=="momentum" and score.loc[i]<=.02:continue
        if method=="btc":
            g=g[g.symbol=="BTCUSDT"]
            if g.empty:continue
            row=g.iloc[0]
        net=float((1+row.target)*(1-cost)/(1+cost)-1)
        # 10% virtual equity per position, no leverage, one position.
        r.append(net*.10); trades.append(net); next_t=t+HORIZON*HOUR
    eq=np.r_[1.,np.cumprod(1+np.asarray(r))]
    dd=1-eq/np.maximum.accumulate(eq)
    gross=sum(x for x in trades if x>0); loss=-sum(x for x in trades if x<0)
    return {"trades":len(r),"return_pct":round(float((eq[-1]-1)*100),4),"max_drawdown_pct":round(float(dd.max()*100),4),"win_rate_pct":round(100*sum(x>0 for x in trades)/len(r),2) if r else None,"mean_trade_net_pct":round(100*float(np.mean(trades)),4) if r else None,"profit_factor":round(gross/loss,3) if loss else None}
def train(d):
    q=d[d.complete].dropna(subset=FEATURES+["target"]).copy()
    ts=np.sort(q.t.unique())
    if len(ts)<1000:raise ValueError("need >=1000 valid unique hours, got "+str(len(ts)))
    # Fixed chronological blocks, label purge before each test, no random split.
    splits=[.50,.65,.80]; folds=[]; test_all=[]
    for k,start in enumerate(splits):
        i=int(start*len(ts));j=int((splits[k+1] if k+1<len(splits) else 1)*len(ts))
        cut=ts[i]; tr=q[q.label_end<cut]; te=q[(q.t>=cut)&(q.t<=ts[j-1])].copy()
        if len(tr)<300 or te.empty:continue
        m=fit(tr); te["prediction"]=predict(te,m)
        folds.append({"from":iso(int(cut)),"to":iso(int(ts[j-1])),"train_rows":len(tr),"ridge":returns(te,"ridge",COST),"stress":returns(te,"ridge",2*COST),"momentum":returns(te,"momentum",COST),"btc":returns(te,"btc",COST)})
        test_all.append(te)
    if len(test_all)!=3:raise ValueError("not enough folds")
    test=pd.concat(test_all,ignore_index=True); m=fit(q)
    m.update({"trained_at":iso(now()),"trained_ms":now(),"label_last":iso(int(q.label_end.max())),"venue":"BYBIT_SPOT","features":FEATURES,"real_orders":False})
    report={"at":iso(now()),"venue":"BYBIT_SPOT","mode":"HISTORICAL_WALK_FORWARD_EXPLORATORY","symbols":sorted(q.symbol.unique().tolist()),"rows":len(q),"hours":len(ts),"from":iso(int(ts[0])),"to":iso(int(ts[-1])),"folds":folds,"combined":{"ridge":returns(test,"ridge",COST),"stress":returns(test,"ridge",2*COST),"momentum":returns(test,"momentum",COST),"btc":returns(test,"btc",COST)},"note":"Historical exploratory only; no untouched live validation; costs assumed; no funding on spot."}
    atomic(ROOT/"model.json",m);atomic(ROOT/"backtest.json",report); hist=ROOT/"history"; hist.mkdir(exist_ok=True); atomic(hist/(str(m["trained_ms"])+"_model.json"),m); atomic(hist/(str(m["trained_ms"])+"_backtest.json"),report); return report
def quotes():
    x=public("/v5/market/tickers",category="spot")
    t=int(x.get("time",0))
    if abs(now()-t)>30000:raise ValueError("stale exchange clock")
    out={}
    for r in x["result"]["list"]:
        if r["symbol"] not in SYMS:continue
        try:
            bid=float(r["bid1Price"]);ask=float(r["ask1Price"]);bq=float(r["bid1Size"]);aq=float(r["ask1Size"])
            if bid>0 and ask>=bid and (ask-bid)/bid<=.002 and min(bid*bq,ask*aq)>=100:out[r["symbol"]]={"bid":bid,"ask":ask,"at":t}
        except (ValueError,KeyError):pass
    return out
def paper(d,m,qt):
    p=read(ROOT/"paper.json",{"mode":"PAPER_ONLY","venue":"BYBIT_SPOT","cash":1000.,"initial":1000.,"position":None,"closed":[],"last_signal_hour":0})
    t=now();pos=p["position"]
    if pos and t>=pos["due"] and pos["symbol"] in qt:
        q=qt[pos["symbol"]];gross=pos["qty"]*q["bid"]*(1-COST); pnl=gross-pos["cost"]
        p["cash"]+=gross;p["closed"].append({**pos,"exit_at":iso(t),"exit_bid":q["bid"],"net_pnl":round(pnl,6),"late_ms":t-pos["due"]});p["position"]=None;log("paper_exit",symbol=pos["symbol"],pnl=pnl)
    current=(t//HOUR-1)*HOUR
    latest=d[(d.t==current)&d.complete].dropna(subset=FEATURES).copy()
    if p["position"] is None and current>p["last_signal_hour"] and t-(current+HOUR)<=10*60000 and not latest.empty and t-m["trained_ms"]<48*HOUR:
        p["last_signal_hour"]=int(current)
        latest["prediction"]=predict(latest,m)
        latest=latest[latest.symbol.isin(qt)]
        if not latest.empty:
            r=latest.sort_values("prediction",ascending=False).iloc[0]
            if r.prediction>2*COST:
                ask=qt[r.symbol]["ask"];stake=min(p["cash"],p["cash"]*.10)
                p["cash"]-=stake;p["position"]={"symbol":r.symbol,"entry_at":iso(t),"entry_ask":ask,"qty":stake/(ask*(1+COST)),"cost":stake,"prediction":float(r.prediction),"due":t+HORIZON*HOUR,"model_trained_at":m["trained_at"]}
                log("paper_entry",symbol=r.symbol,stake=stake,prediction=float(r.prediction))
    p["updated_at"]=iso(t);p["equity"]=p["cash"]+(p["position"]["qty"]*qt[p["position"]["symbol"]]["bid"]*(1-COST) if p["position"] and p["position"]["symbol"] in qt else 0) if not p["position"] or p["position"]["symbol"] in qt else None
    atomic(ROOT/"paper.json",p);return p
def news(qt):
    old={}
    p=read(ROOT/"news_forward.json",{"events":{},"mode":"OBSERVATION_ONLY"});t=now()
    for x in old.get("items",[]):
        try:
            first=int(pd.Timestamp(x["firstSeenAt"]).timestamp()*1000);pub=int(pd.Timestamp(x["publishedAt"]).timestamp()*1000)
        except Exception:continue
        if not 0<=t-first<=10*60000 or not 0<=first-pub<=30*60000 or x.get("suspicious"):continue
        for s in set(x.get("assets",[]))&set(qt):
            k=str(x["id"])+"|"+s
            if k not in p["events"]:p["events"][k]={"symbol":s,"source":x.get("source"),"topic":x.get("topic"),"title":x.get("title","")[:300],"published_at":x["publishedAt"],"first_seen":x["firstSeenAt"],"entry_at":t,"entry_ask":qt[s]["ask"],"windows":{}}
    for e in p["events"].values():
        for h in (1,4):
            k=str(h);due=e["entry_at"]+h*HOUR
            if k in e["windows"] or t<due:continue
            if t-due>10*60000:e["windows"][k]={"status":"MISSED"}
            elif e["symbol"] in qt:e["windows"][k]={"status":"OBSERVED","net_long":qt[e["symbol"]]["bid"]*(1-COST)/(e["entry_ask"]*(1+COST))-1,"observed_at":iso(t)}
    atomic(ROOT/"news_forward.json",p);return len(p["events"])
def dashboard(status):
    bt=read(ROOT/"backtest.json",{});p=read(ROOT/"paper.json",{});old={}
    esc=lambda x:html.escape(str(x))
    body="".join("<tr><td>"+esc(k)+"</td><td>"+esc(v.get("trades"))+"</td><td>"+esc(v.get("return_pct"))+"%</td><td>"+esc(v.get("max_drawdown_pct"))+"%</td></tr>" for k,v in bt.get("combined",{}).items())
    doc="""<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=60><title>TradingLab Next</title><style>body{background:#101820;color:#e8eef5;font:16px Segoe UI,sans-serif;max-width:980px;margin:50px auto;padding:24px}h1{font-size:38px}section{background:#1b2733;padding:24px;border-radius:16px;margin:16px 0}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:12px;border-bottom:1px solid #354555}small{color:#a7bacb}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>TradingLab Next</h1><p>PAPER ONLY · BYBIT SPOT · NO LIVE ORDERS</p>"""
    doc+="<section><h2>Состояние</h2><pre>"+esc(json.dumps(status,ensure_ascii=False,indent=2))+"</pre><small>Старое ядро: "+esc(old.get("status"))+"</small></section><section><h2>Walk-forward: историческая проверка</h2><small>"+esc(bt.get("from"))+" — "+esc(bt.get("to"))+"</small><table><tr><th>Стратегия</th><th>Сделок</th><th>Результат</th><th>Просадка</th></tr>"+body+"</table></section><section><h2>Виртуальный портфель ($)</h2><p>Капитал: "+esc(p.get("equity"))+" · Закрыто: "+esc(len(p.get("closed",[])))+"</p><pre>"+esc(json.dumps(p.get("position"),ensure_ascii=False,indent=2))+"</pre></section><p>Исторические результаты не доказывают прибыльность. Реальная торговля запрещена.</p>"
    tmp=ROOT/"dashboard.tmp";tmp.write_text(doc,encoding="utf-8");os.replace(tmp,ROOT/"dashboard.html")
def run():
    # A single scheduled run is bounded; scheduler prevents duplicate instances.
    boot=not (ROOT/"model.json").exists()
    status={"updated":iso(now()),"mode":"PAPER_ONLY","live_orders":False,"venue":"BYBIT_SPOT"}
    try:
        status["feeds"]=fetch_all(4 if boot else 1)
        d=dataset();m=read(ROOT/"model.json",{})
        if not m or now()-m.get("trained_ms",0)>24*HOUR:
            train(d);m=read(ROOT/"model.json",{})
        status["trained_at"]=m["trained_at"]
        qt=quotes();status["fresh_quotes"]=sorted(qt)
        if not qt:raise ValueError("no fresh eligible quotes")
        if not all(status["feeds"].get(s,{}).get("ok") for s in ("BTCUSDT","ETHUSDT","SOLUSDT")):raise ValueError("core candles failed")
        paper(d,m,qt);status["news_events"]=news(qt);from forward_rules import run_forward;status["challengers"]=run_forward(d,qt);from news_study import study;status["news_study"]=study();status["health"]="OK"
    except Exception as e:
        status["health"]="DEGRADED";status["error"]=str(e);log("error",error=str(e),trace=traceback.format_exc()[-2000:])
    status["finished"]=iso(now());atomic(ROOT/"status.json",status);from ui import render;render(status);print(json.dumps(status,ensure_ascii=True))
if __name__=="__main__":run()
