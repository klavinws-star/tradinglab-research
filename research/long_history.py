from lab import *
import hashlib
P=ROOT/"long_history";P.mkdir(exist_ok=True)
DAY=86400000
U=("BTC","ETH","SOL")
START={"BTC":"2015-01-01","ETH":"2016-05-01","SOL":"2021-06-01"}
def download(s):
    end=now()//DAY*DAY;start=int(pd.Timestamp(START[s],tz="UTC").timestamp()*1000)
    rows={};errors=[]
    for lo in range(start,end,250*DAY):
        hi=min(lo+250*DAY,end)
        for attempt in range(3):
            try:
                r=requests.get("https://api.exchange.coinbase.com/products/"+s+"-USD/candles",params={"granularity":86400,"start":iso(lo),"end":iso(hi)},timeout=(4,9))
                r.raise_for_status()
                for t,l,h,o,c,v in r.json():
                    z=[int(t)*1000,float(o),float(h),float(l),float(c),float(v)]
                    if lo<=z[0]<hi and z[0]%DAY==0 and all(math.isfinite(a) for a in z) and min(z[1:5])>0 and z[2]>=max(z[1],z[4],z[3]) and z[3]<=min(z[1],z[4]) and z[5]>=0:rows[z[0]]=z
                break
            except Exception as e:
                if attempt==2:errors.append({"from":iso(lo),"to":iso(hi),"error":str(e)[:200]})
                else:time.sleep(2**attempt)
        time.sleep(.25)
    a=sorted(rows.values())
    if not a:raise ValueError("no history "+s)
    f=P/(s+"_USD_1d.json");atomic(f,a)
    missing=(a[-1][0]-a[0][0])//DAY+1-len(a)
    return {"symbol":s,"rows":len(a),"first":iso(a[0][0]),"last":iso(a[-1][0]),"internal_missing_days":missing,"failed_requests":errors,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
def daily(s):
    a=pd.DataFrame(read(P/(s+"_USD_1d.json"),[]),columns=["t","open","high","low","close","volume"])
    if a.empty:raise ValueError(s+" missing")
    a=a.drop_duplicates("t").sort_values("t").set_index("t")
    return a.reindex(range(int(a.index.min()),int(a.index.max())+DAY,DAY))
def main():
    status={"at":iso(now()),"venue":"COINBASE_USD","mode":"HISTORICAL_ONLY","real_orders":False}
    try:
        with ThreadPoolExecutor(max_workers=2) as ex:status["assets"]=list(ex.map(download,U))
        status["health"]="OK" if all(not x["failed_requests"] and x["internal_missing_days"]==0 for x in status["assets"]) else "DEGRADED"
        status["note"]="Actual exchange-listed history only; coverage before first available bar not assumed. No gap filling. Fixed current asset universe, not survivorship-free."
    except Exception as e:status["health"]="DEGRADED";status["error"]=str(e);status["trace"]=traceback.format_exc()[-2000:]
    atomic(P/"status.json",status);print(json.dumps(status))
if __name__=="__main__":main()
