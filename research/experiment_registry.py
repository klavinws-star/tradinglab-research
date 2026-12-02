from pathlib import Path
import os,json,hashlib,shutil,datetime,sys,platform,tempfile
ROOT=Path(__file__).resolve().parent
REG=ROOT/"experiment_registry"
FILES=("long_history.py","cycle_research.py","lab.py","long_history/status.json","long_history/cycle_status.json","long_history/cycle_report.json","long_history/BTC_USD_1d.json","long_history/ETH_USD_1d.json","long_history/SOL_USD_1d.json")
def hashfile(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def verify(folder):
    m=json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    errors=[]
    for rel,meta in m["files"].items():
        p=folder/"snapshot"/rel
        if not p.is_file() or hashfile(p)!=meta["sha256"]:errors.append(rel)
    return errors
def register():
    REG.mkdir(exist_ok=True)
    m={"schema":1,"experiment":"coinbase_daily_cycle_v1","mode":"HISTORICAL_ONLY","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"python":sys.version,"platform":platform.platform(),"files":{},"parameters":{"allocation":.1,"weekly_hold_days":7,"cost_per_side":.0015,"stress_per_side":.003,"rules":["trend_200","relative_90","rebound_30","cash","btc_hold"]},"limitations":"Historical exploratory. Fixed current asset universe; no live approval."}
    with tempfile.TemporaryDirectory(dir=REG,prefix=".staging_") as tmp:
        d=Path(tmp);snap=d/"snapshot"
        for rel in FILES:
            source=ROOT/rel
            if not source.is_file():raise FileNotFoundError(rel)
            target=snap/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
            digest=hashfile(target)
            if hashfile(source)!=digest:raise ValueError("changed during copy: "+rel)
            m["files"][rel]={"sha256":digest,"bytes":target.stat().st_size}
        report=json.loads((snap/"long_history/cycle_report.json").read_text(encoding="utf-8"))
        if report["source_hash"]!=m["files"]["cycle_research.py"]["sha256"]:raise ValueError("code/report mismatch")
        for sym,digest in report["data_hashes"].items():
            if digest!=m["files"]["long_history/"+sym+"_USD_1d.json"]["sha256"]:raise ValueError("data/report mismatch "+sym)
        key=hashlib.sha256(json.dumps(m["files"],sort_keys=True).encode()).hexdigest()[:16]
        m["id"]="cycle_v1_"+key
        dest=REG/m["id"]
        if dest.exists():
            if verify(dest):raise ValueError("existing experiment snapshot corrupted")
            return m["id"],"ALREADY_REGISTERED"
        (d/"manifest.json").write_text(json.dumps(m,indent=2,ensure_ascii=False),encoding="utf-8")
        if verify(d):raise ValueError("snapshot verification failed")
        # Rename rather than modify existing registry entries.
        os.rename(d,dest)
        return m["id"],"REGISTERED"
if __name__=="__main__":
    try:
        id,state=register();print(json.dumps({"id":id,"result":state,"verified":not verify(REG/id)}))
    except Exception as e:print(json.dumps({"error":str(e)}));raise
