from lab import *
import sqlite3
P=ROOT/"movement_study";P.mkdir(exist_ok=True)
def load():
    with sqlite3.connect(ROOT/"flow_research/forward.sqlite",timeout=10) as c:
        c.execute("PRAGMA query_only=ON")
        return pd.read_sql_query("""SELECT f.id,f.category,f.symbol,f.issued_ms,f.entry_ms,f.flow,f.liq_ratio,f.long_liq,f.short_liq,f.imb,f.spread,o.status,o.mid_ret,o.net_long,o.net_short FROM features f LEFT JOIN outcomes o ON f.id=o.id AND o.h=60 ORDER BY f.issued_ms,f.id""",c)
def select(d):
    # First issued observation per symbol and UTC hour, selected before seeing label.
    q=d.copy();q["hour"]=q.issued_ms//HOUR
    q=q.sort_values(["issued_ms","id"]).drop_duplicates(["category","symbol","hour"])
    return q
def summarize(d):
    q=select(d);o=q[q.status=="OBSERVED"].copy()
    o["up"]=(o.mid_ret>=.01).astype(int);o["down"]=(o.mid_ret<=-.01).astype(int)
    o["day"]=o.issued_ms//(24*HOUR)
    result=[]
    tests={"BUY_FLOW":o.flow>=.2,"SELL_FLOW":o.flow<=-.2,"BID_HEAVY":o.imb>=.25,"ASK_HEAVY":o.imb<=-.25,"LONG_LIQ":(o.long_liq>o.short_liq)&(o.liq_ratio>=.005)&(o.category=="linear"),"SHORT_LIQ":(o.short_liq>o.long_liq)&(o.liq_ratio>=.005)&(o.category=="linear")}
    for name,mask in tests.items():
        valid=o.category=="linear" if name.endswith("_LIQ") else o.flow.notna() if name.endswith("_FLOW") else o.imb.notna()
        for cat,g in o[valid].groupby("category"):
            a=g[mask.loc[g.index]];b=g[~mask.loc[g.index]]
            if a.empty or b.empty:continue
            # Reweight controls to the same asset mix. No same-period causality claim.
            means=[]
            for s,z in a.groupby("symbol"):
                control=b[b.symbol==s]
                if not control.empty:means.append((len(z),control.up.mean(),control.down.mean(),z.up.mean(),z.down.mean()))
            n=sum(x[0] for x in means)
            result.append({"feature":name,"category":cat,"n":len(a),"controls":len(b),"matched_asset_n":n,"days":int(a.day.nunique()),"up_pct":float(a.up.mean()*100),"down_pct":float(a.down.mean()*100),"matched_up_delta_pp":float(100*sum(x[0]*(x[3]-x[1]) for x in means)/n) if n else None,"matched_down_delta_pp":float(100*sum(x[0]*(x[4]-x[2]) for x in means)/n) if n else None,"mean_net_long_pct":float(a.net_long.mean()*100) if a.net_long.notna().any() else None,"mean_net_short_pct":float(a.net_short.mean()*100) if a.net_short.notna().any() else None})
    return {"selected":len(q),"observed":len(o),"unlabelled_or_missed":len(q)-len(o),"days":int(o.day.nunique()),"up_events":int(o.up.sum()),"down_events":int(o.down.sum()),"groups":result,"note":"First issued observation per asset/category/hour, not chosen by future outcome. Horizons can still overlap from delayed entries; assets correlated. Matched asset controls, not matched market regime. >=1% move over 60 min, descriptive, no predictive significance or trades."}
def main():
    status={"at":iso(now()),"mode":"OBSERVATION_ONLY","real_orders":False}
    try:
        r=summarize(load());r["at"]=iso(now());atomic(P/"report.json",r);status.update(health="OK",selected=r["selected"],observed=r["observed"],days=r["days"])
    except Exception as e:status.update(health="DEGRADED",error=str(e),trace=traceback.format_exc()[-2000:])
    atomic(P/"status.json",status);print(json.dumps(status))
if __name__=="__main__":main()
