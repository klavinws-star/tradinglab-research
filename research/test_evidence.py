import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import numpy as np
import pandas as pd
import microstructure as m
import regimes as r
import forecast_evidence as f
class Tests(unittest.TestCase):
    def test_sweep(self):
        self.assertAlmostEqual(m.sweep([(10,5),(20,10)],100),100/7.5)
        self.assertIsNone(m.sweep([(10,1)],100))
    def test_crossed(self):
        with self.assertRaises(ValueError):m.metrics([(101,10)],[(100,10)])
    def test_depth(self):
        v=m.metrics([(99.99,100)],[(100.01,50)])
        self.assertGreater(v["imbalance_10bps"],0)
        self.assertGreater(v["sweeps"]["100"]["roundtrip_bps"],0)
    def test_sqlite_labels(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(m,"P",Path(temp)):
            def row(t):
                return {"category":"spot","symbol":"BTCUSDT","exchange_ms":t,"received_ms":t,"mid":100,"bid":99.99,"ask":100.01,"spread_bps":2,"imbalance_10bps":0,"sweeps":{"1000":{"buy_vwap":100.01,"sell_vwap":99.99}}}
            c=m.dbopen()
            try:
                m.persist(c,[row(1000000)]);m.persist(c,[row(1300000)]);m.persist(c,[row(1300000)])
                self.assertEqual(m.summary(c)["snapshots"],2);self.assertEqual(m.summary(c)["labelled"],1)
                self.assertLess(m.summary(c)["groups"][0]["mean_net_long_pct"],0)
            finally:c.close()
    def test_regime_causal(self):
        c=pd.DataFrame({"close":100*np.exp(np.arange(100)*.001)},index=np.arange(100)*r.HOUR)
        a=r.classify(c);c.loc[81*r.HOUR:,"close"]*=.5;b=r.classify(c)
        self.assertEqual(a.loc[80*r.HOUR,"regime"],b.loc[80*r.HOUR,"regime"])
    def test_gap(self):
        c=pd.DataFrame({"close":np.arange(100)+100.},index=np.arange(100)*r.HOUR)
        c.loc[65*r.HOUR,"close"]=np.nan
        self.assertEqual(r.classify(c).loc[80*r.HOUR,"regime"],"UNKNOWN")
    def test_no_retroactive_quote(self):
        t=1800000000000;p={"a":{"issued":f.iso(t),"symbol":"BTCUSDT","model_ms":t-1000,"predicted_return":.01,"prob_positive":.6}}
        s={};f.step(s,p,{"BTCUSDT":{"bid":99,"ask":100,"at":t-1}},t)
        self.assertEqual(s["events"],{})
        f.step(s,p,{"BTCUSDT":{"bid":99,"ask":100,"at":t+1}},t+1)
        self.assertEqual(s["events"]["a"]["status"],"PENDING")
        due=t+1+f.H
        f.step(s,p,{"BTCUSDT":{"bid":101,"ask":102,"at":due}},due)
        self.assertEqual(s["events"]["a"]["status"],"OBSERVED")
        self.assertGreater(s["events"]["a"]["net_long"],0)
    def test_missed_entry(self):
        t=1800000000000;p={"a":{"issued":f.iso(t),"symbol":"BTCUSDT"}}
        s={};f.step(s,p,{},t+8*60000)
        self.assertEqual(s["events"]["a"]["status"],"MISSED_ENTRY")
if __name__=="__main__":unittest.main()
