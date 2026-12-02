from lab import *
P=ROOT/"forecast_evidence";P.mkdir(exist_ok=True)
H=4*HOUR
FEE=.0015
def step(state,predictions,qt,t):
    events=state.setdefault("events",{})
    for k,r in predictions.items():
        if k in events:continue
        issued=int(pd.Timestamp(r["issued"]).timestamp()*1000)
        if t<issued:continue
        if t-issued>7*60000:
            events[k]={"status":"MISSED_ENTRY","issued":r["issued"],"symbol":r["symbol"]};continue
        q=qt.get(r["symbol"])
        if not q or not issued<=q["at"]<=t or t-q["at"]>30000:continue
        bid=q["bid"];ask=q["ask"];mid=(bid+ask)/2
        events[k]={"status":"PENDING","issued":r["issued"],"symbol":r["symbol"],"model_ms":r["model_ms"],"predicted_return":r["predicted_return"],"prob_positive":r["prob_positive"],"entry_ms":q["at"],"entry_ask":ask,"entry_mid":mid,"due_ms":q["at"]+H}
    for r in events.values():
        if r["status"]!="PENDING" or t<r["due_ms"]:continue
        if t-r["due_ms"]>7*60000:r["status"]="MISSED_EXIT";continue
        q=qt.get(r["symbol"])
        if not q or not r["due_ms"]<=q["at"]<=t or t-q["at"]>30000:continue
        r.update({"status":"OBSERVED","exit_ms":q["at"],"exit_bid":q["bid"],"delay_ms":q["at"]-r["due_ms"],"mid_return":((q["bid"]+q["ask"])/2)/r["entry_mid"]-1,"net_long":q["bid"]*(1-FEE)/(r["entry_ask"]*(1+FEE))-1})
    return state
def metrics(state):
    rows=list(state.get("events",{}).values());o=[r for r in rows if r["status"]=="OBSERVED"]
    out={"status_counts":{k:sum(r["status"]==k for r in rows) for k in ("PENDING","OBSERVED","MISSED_ENTRY","MISSED_EXIT")},"mode":"OBSERVATION_ONLY","interpretation":"Observed quote proxy after prediction. Separate target from model training; delayed entry, not actual execution. No orders."}
    if o:
        y=np.array([r["mid_return"] for r in o]);p=np.array([r["predicted_return"] for r in o]);pr=np.array([r["prob_positive"] for r in o]);a=y>.003
        out.update({"mae_pct":float(np.abs(y-p).mean()*100),"zero_mae_pct":float(np.abs(y).mean()*100),"brier":float(((pr-a)**2).mean()),"direction_accuracy_pct":float(((y>0)==(p>0)).mean()*100),"mean_net_long_pct":float(np.mean([r["net_long"] for r in o])*100)})
    return out
def main():
    status={"at":iso(now()),"mode":"OBSERVATION_ONLY"}
    try:
        # quotes() validates exchange clock; fetch time must follow the model issue time.
        predictions=read(ROOT/"advanced/forward.json",{}).get("predictions",{})
        qt=quotes();t=now()
        if not qt:raise ValueError("no eligible quotes")
        state=read(P/"events.json",{"registered":iso(t),"events":{}})
        step(state,predictions,qt,t);atomic(P/"events.json",state);status["metrics"]=metrics(state);status["health"]="OK"
    except Exception as e:status["health"]="DEGRADED";status["error"]=str(e)
    atomic(P/"status.json",status);print(json.dumps(status))
if __name__=="__main__":main()
