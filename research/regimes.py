from lab import *
P=ROOT/"regimes";P.mkdir(exist_ok=True)
def classify(b):
    c=b.close;daily=np.log(c/c.shift(24));trend=np.log(c/c.rolling(72).mean());vol=np.log(c/c.shift()).rolling(24).std()*np.sqrt(24)
    valid=(c.rolling(73).count()==73)&daily.notna()&trend.notna()&vol.notna()
    # Fixed, interpretable thresholds; not optimized on the test sample.
    r=pd.Series("SIDEWAYS",index=b.index)
    r[(trend>.015)&(daily>.005)]="UP"
    r[(trend<-.015)&(daily<-.005)]="DOWN"
    r[vol>.045]="HIGH_VOL"
    r[~valid]="UNKNOWN"
    return pd.DataFrame({"regime":r,"btc_return_24h":daily,"btc_trend_72h":trend,"btc_vol_24h":vol,"t":b.index})
def report():
    d=dataset();b=frame(read(DATA/"BTCUSDT.json",[]));r=classify(b).reset_index(drop=True);d=d.merge(r[["t","regime"]],on="t",how="left",validate="many_to_one")
    q=d[d.complete].dropna(subset=FEATURES+["target"]).copy();ts=np.sort(q.t.unique());q=q[q.t>=ts[len(ts)//2]]
    q=q[q.regime!="UNKNOWN"]
    q["net_long"]=(1+q.target)*(1-COST)/(1+COST)-1
    # Conditional outcomes of candidate events, not sequential portfolio performance.
    q["relative"]=(q.rel4>.02)&(q.r1>0)
    q["rebound"]=(q.r24<-.06)&(q.r1>.006)
    q["trend_pullback"]=(q.r24>.025)&(q.r4<-.005)&(q.r1>0)
    result=[]
    for rule in ("relative","rebound","trend_pullback"):
        for reg,z in q[q[rule]].groupby("regime"):
            x=z.net_long;days=z.t.map(lambda t:pd.Timestamp(t,unit="ms",tz="UTC").floor("D")).nunique()
            result.append({"rule":rule,"regime":reg,"observations":len(z),"days":int(days),"mean_net_pct":round(float(x.mean()*100),4),"positive_pct":round(float((x>0).mean()*100),2),"sample":"SMALL" if days<20 or len(z)<100 else "DESCRIPTIVE"})
    row=r.iloc[-1];stamp=int(row.t)
    current={"bar_start":iso(stamp),"regime":row.regime,"btc_return_24h_pct":float(row.btc_return_24h*100) if pd.notna(row.btc_return_24h) else None,"btc_trend_72h_pct":float(row.btc_trend_72h*100) if pd.notna(row.btc_trend_72h) else None,"btc_vol_24h_pct":float(row.btc_vol_24h*100) if pd.notna(row.btc_vol_24h) else None}
    health="OK" if stamp==(now()//HOUR-1)*HOUR and current["regime"]!="UNKNOWN" else "DEGRADED"
    out={"at":iso(now()),"mode":"OBSERVATION_ONLY","health":health,"current":current,"historical":result,"evaluation_from":iso(int(q.t.min())),"evaluation_to":iso(int(q.t.max())),"note":"Regime thresholds fixed; overlapping conditional events, not portfolio PnL. Historical association not evidence of predictive profitability."}
    atomic(P/"status.json",out);return out
def prediction_audit():
    state=read(ROOT/"advanced/forward.json",{});p=list(state.get("predictions",{}).values());x=[r for r in p if "actual_return" in r]
    out={"issued":len(p),"labelled":len(x),"status":"INSUFFICIENT_SAMPLE","note":"Legacy predictions target next-bar open, which may precede actual issue time. Scores describe model target only, not executable return."}
    if x:
        y=np.array([r["actual_return"] for r in x]);pred=np.array([r["predicted_return"] for r in x]);pr=np.array([r["prob_positive"] for r in x]);actual=y>.003
        out.update({"mae_pct":float(np.abs(y-pred).mean()*100),"zero_baseline_mae_pct":float(np.abs(y).mean()*100),"direction_accuracy_pct":float(((y>0)==(pred>0)).mean()*100),"brier":float(((pr-actual)**2).mean()),"positive_rate":float(actual.mean()),"distinct_hours":len({r["t"] for r in x})})
        out["calibration"]=[{"low":i/5,"high":(i+1)/5,"n":int(mask.sum()),"mean_probability":float(pr[mask].mean()),"observed_frequency":float(actual[mask].mean())} for i in range(5) if (mask:=((pr>=i/5)&((pr<(i+1)/5) if i<4 else (pr<=1)))).any()]
    atomic(P/"prediction_audit.json",out);return out
if __name__=="__main__":
    try:
        r=report();a=prediction_audit();print(json.dumps({"health":r["health"],"regime":r["current"],"audit":a}))
    except Exception as e:
        atomic(P/"status.json",{"at":iso(now()),"health":"DEGRADED","error":str(e)});raise
