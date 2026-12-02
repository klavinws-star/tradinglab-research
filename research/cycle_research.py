from long_history import *
import numpy as np
from collections import defaultdict
RISK=.10
C=.0015
RULES=("trend_200","relative_90","rebound_30","cash","btc_hold")
PERIODS=[("2017_2018","2017-01-01","2019-01-01"),("2019_2020","2019-01-01","2021-01-01"),("2021_2022","2021-01-01","2023-01-01"),("2023_2024","2023-01-01","2025-01-01"),("2025_2026","2025-01-01","2026-11-29")]
def stamp(x):return int(pd.Timestamp(x,tz="UTC").timestamp()*1000)
def signals(frames):
    b=frames["BTC"].close;out={}
    bm=b.rolling(200,min_periods=200).mean();br=b/b.shift(90)-1
    for s,a in frames.items():
        c=a.close;v=c.pct_change(fill_method=None).rolling(30,min_periods=30).std()
        m=c.rolling(200,min_periods=200).mean()
        r90=c/c.shift(90)-1;dd=c/c.rolling(30,min_periods=30).max()-1;r3=c/c.shift(3)-1
        z=pd.DataFrame(index=a.index)
        z["valid"]=c.rolling(201,min_periods=201).count()==201
        z["trend_200"]=(c/m-1).where(z.valid&(c>m)&(b.reindex(a.index)>bm.reindex(a.index)))
        z["relative_90"]=((r90-br.reindex(a.index))/(v+1e-8)).where(z.valid&(r90>0)&(r90>br.reindex(a.index))&(b.reindex(a.index)>bm.reindex(a.index)))
        z["rebound_30"]=(-dd).where(z.valid&(dd<-.15)&(r3>.03)&(b.reindex(a.index)>bm.reindex(a.index)*.9))
        out[s]=z.replace([np.inf,-np.inf],np.nan)
    return out
def metric(wealth,curve,returns,attempted,missing,days):
    a=np.asarray(returns,float);eq=np.asarray(curve,float);loss=-a[a<0].sum()
    return {"trades":len(a),"attempted":attempted,"missing_paths":missing,"days":days,"return_pct":round((wealth-1)*100,4),"drawdown_est_pct":round(float((1-eq/np.maximum.accumulate(eq)).max()*100),4),"profit_factor":round(float(a[a>0].sum()/loss),3) if loss else None,"win_rate_pct":round(float((a>0).mean()*100),2) if len(a) else None}
def simulate(frames,sg,rule,start,end,cost):
    cash=1.;curve=[cash];ret=[];attempted=missing=0
    # Fixed weekly UTC decisions, same selection under cost stress. Prior-day signal.
    if rule=="cash":return metric(cash,curve,ret,0,0,(end-start)//DAY)
    if rule=="btc_hold":
        a=frames["BTC"].reindex(range(start,end+DAY,DAY))
        if a[["open","low","close"]].isna().any().any():return metric(cash,curve,ret,1,1,(end-start)//DAY)
        qty=RISK/(float(a.open.iloc[0])*(1+cost));free=1-RISK
        for r in a.iloc[:-1].itertuples():curve.extend([free+qty*r.low*(1-cost),free+qty*r.close*(1-cost)])
        cash=free+qty*float(a.open.iloc[-1])*(1-cost);curve.append(cash);ret.append((cash-1)/RISK)
        return metric(cash,curve,ret,1,0,(end-start)//DAY)
    for t in range(start,end-7*DAY+1,7*DAY):
        opts=[]
        for s,z in sg.items():
            prev=t-DAY
            if prev in z.index:
                score=z.at[prev,rule]
                if pd.notna(score):opts.append((float(score),s))
        if not opts:curve.append(cash);continue
        # Asset picked before checking any future price. No fallback on missing path.
        s=sorted(opts,key=lambda x:(-x[0],x[1]))[0][1];attempted+=1
        a=frames[s].reindex(range(t,t+8*DAY,DAY))
        if a[["open","low","close"]].isna().any().any():
            missing+=1;curve.append(cash);continue
        entry=float(a.open.iloc[0]);exit=float(a.open.iloc[-1]);stake=cash*RISK
        qty=stake/(entry*(1+cost));free=cash-stake
        for r in a.iloc[:-1].itertuples():curve.extend([free+qty*r.low*(1-cost),free+qty*r.close*(1-cost)])
        final=free+qty*exit*(1-cost);ret.append((final-cash)/stake);cash=final;curve.append(cash)
    return metric(cash,curve,ret,attempted,missing,(end-start)//DAY)
def main():
    status={"at":iso(now()),"mode":"HISTORICAL_ONLY","real_orders":False}
    try:
        frames={s:daily(s) for s in U};sg=signals(frames);last=int(frames["BTC"].index.max())
        report={"at":iso(now()),"mode":"EXPLORATORY_FIXED_RULES","source_hash":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"data_hashes":{s:hashlib.sha256((P/(s+"_USD_1d.json")).read_bytes()).hexdigest() for s in U},"venue":"COINBASE_USD","rules":list(RULES),"periods":{},"note":"Current survivors BTC ETH SOL only. 10% allocation; weekly decisions, next daily open entry, 7d hold, no leverage. Drawdown estimated from daily lows/closes. Missing paths counted but not modeled; not an untouched holdout. Fixed assumed fees/slippage."}
        for name,lo,hi in PERIODS:
            start=max(stamp(lo),int(frames["BTC"].index.min())+201*DAY);end=min(stamp(hi),last)
            if end-start<7*DAY:continue
            report["periods"][name]={"from":iso(start),"to":iso(end),"results":{k:{"base":simulate(frames,sg,k,start,end,C),"stress":simulate(frames,sg,k,start,end,2*C)} for k in RULES}}
        atomic(P/"cycle_report.json",report);status["health"]="OK";status["periods"]=len(report["periods"])
    except Exception as e:status["health"]="DEGRADED";status["error"]=str(e);status["trace"]=traceback.format_exc()[-2000:]
    atomic(P/"cycle_status.json",status);print(json.dumps(status))
if __name__=="__main__":main()
