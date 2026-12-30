import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from opsreason import generate, release, _read_jsonl
from audit_gold import audit

class ReleaseTests(unittest.TestCase):
    def test_independent_gold_crosscheck(self):
        for split,seed,pairs in (("dev",123,10),("eval",456,40)):
            cases,gold=generate(split,seed,pairs)
            self.assertEqual(audit(cases,gold),len(cases))

    def test_audit_catches_wrong_gold(self):
        cases,gold=generate("dev",123,1)
        gold[0]["answer"]["decision"]="not-an-answer"
        with self.assertRaises(ValueError): audit(cases,gold)

    def test_cli_roundtrip_release_hashes_and_strict_bad_json(self):
        main=Path(__file__).resolve().parents[1]/"opsreason.py"
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            one,two=root/"one",root/"two"
            self.assertEqual(release(one),release(two))
            self.assertTrue(all((two/p.name).read_bytes()==p.read_bytes() for p in one.iterdir()))
            pred=root/"pred.jsonl"
            out=subprocess.run([sys.executable,str(main),"baseline","--cases",str(one/"eval.prompts.jsonl"),
                 "--kind","oracle","--out",str(pred)],capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(out.stdout)["predictions"],640)
            scored=subprocess.run([sys.executable,str(main),"score","--cases",str(one/"eval.prompts.jsonl"),
                "--gold",str(one/"eval.gold.jsonl"),"--predictions",str(pred)],
                capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(scored.stdout)["exact_accuracy"],1.0)
            pred.write_text('{"id":"x","id":"y","answer":{}}\n')
            with self.assertRaises(ValueError): _read_jsonl(pred)
            pred.write_text('{"id":"x","answer":{"value":NaN}}\n')
            with self.assertRaises(ValueError): _read_jsonl(pred)

if __name__=="__main__": unittest.main()
