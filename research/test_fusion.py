import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import numpy as np
import fusion_lab as f
class Tests(unittest.TestCase):
    def test_feature_schema(self):
        self.assertEqual(len(f.F),24);self.assertEqual(len(set(f.F)),24)
    def test_freshness(self):
        self.assertFalse(f.fresh({"at":1001},1000,100))
        self.assertFalse(f.fresh({"at":899},1000,100))
        self.assertTrue(f.fresh({"at":900},1000,100))
    def test_nonfinite(self):
        self.assertIsNone(f.safe(float("nan")));self.assertIsNone(f.safe(float("inf")))
    def test_gate(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(f,"P",Path(tmp)):
            c=f.dbopen()
            try:
                info,pack=f.training(c,1800000000000)
                self.assertEqual(info["gate"],"WAITING_FOR_DATA");self.assertIsNone(pack)
            finally:c.close()
    def test_causal_entries_and_labels(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(f,"P",Path(tmp)):
            c=f.dbopen();t=1800000000000
            try:
                c.execute("INSERT INTO features VALUES(1,'BTCUSDT',?,?,?, ?,1)",(t-f.HOUR,t,"{}","{}"))
                f.settle(c,{"BTCUSDT":{"bid":99,"ask":100,"at":t-1}},t)
                self.assertEqual(c.execute("SELECT count(*) FROM entries").fetchone()[0],0)
                f.settle(c,{"BTCUSDT":{"bid":99,"ask":100,"at":t+1}},t+1)
                self.assertEqual(c.execute("SELECT t FROM entries").fetchone()[0],t+1)
                due=t+1+4*f.HOUR
                f.settle(c,{"BTCUSDT":{"bid":105,"ask":106,"at":due-1}},due)
                self.assertEqual(c.execute("SELECT count(*) FROM outcomes").fetchone()[0],0)
                f.settle(c,{"BTCUSDT":{"bid":105,"ask":106,"at":due}},due)
                self.assertEqual(c.execute("SELECT status FROM outcomes").fetchone()[0],"OBSERVED")
            finally:c.close()
    def test_missed_entry_not_recovered(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(f,"P",Path(tmp)):
            c=f.dbopen();t=1800000000000
            try:
                c.execute("INSERT INTO features VALUES(1,'BTCUSDT',?,?,?, ?,1)",(t-f.HOUR,t,"{}","{}"))
                f.settle(c,{},t+9*f.MIN)
                f.settle(c,{"BTCUSDT":{"bid":99,"ask":100,"at":t+10*f.MIN}},t+10*f.MIN)
                self.assertEqual(c.execute("SELECT status FROM outcomes").fetchone()[0],"MISSED_ENTRY")
                self.assertEqual(c.execute("SELECT count(*) FROM entries").fetchone()[0],0)
            finally:c.close()
    def test_ridge(self):
        x=np.arange(100,dtype=float).reshape(-1,1);y=x[:,0]*.001
        m=f.fit(x,y);p=f.pred(x,m)
        self.assertLess(float(np.abs(y-p).mean()),float(np.abs(y-y.mean()).mean()))
if __name__=="__main__":unittest.main()
