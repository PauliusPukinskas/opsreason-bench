import copy
import unittest
from opsreason import solve, generate, score, validate_answer, FAMILY_NAMES

def answer(d, v=None, missing=()):
    return {"decision": d, "value": v, "missing": list(missing)}

class SolverTests(unittest.TestCase):
    def test_shipping_cost_tie_and_deadline(self):
        facts = {"demand": 45, "deadline_hours": 10, "options": [
            {"id":"A","units":50,"hours":11,"cost_cents":400},
            {"id":"C","units":45,"hours":10,"cost_cents":700},
            {"id":"B","units":50,"hours":9,"cost_cents":700}]}
        self.assertEqual(solve("transport", facts), answer("B",700))
        facts["demand"]=51
        self.assertEqual(solve("transport", facts), answer("none"))

    def test_staffing_integer_optimum_and_impossible(self):
        facts={"required_hours":17,"short_hours":4,"long_hours":6,
               "short_cost":30,"long_cost":40,"short_max":3,"long_max":2}
        # 2 long +2 short is 20 hours and costs 140; 1 long +3 short
        # is 18 and costs 130, the cheapest feasible solution.
        self.assertEqual(solve("staffing",facts),answer("3,1",130))
        facts["required_hours"]=25
        self.assertEqual(solve("staffing",facts),answer("none"))

    def test_dependencies_parallel_not_sum(self):
        facts={"tasks":[{"id":"D","minutes":4,"after":["B","C"]},
                       {"id":"A","minutes":3,"after":[]},
                       {"id":"B","minutes":7,"after":["A"]},
                       {"id":"C","minutes":5,"after":["A"]}]}
        self.assertEqual(solve("schedule",facts),answer("finish",14))

    def test_allocation_requires_prerequisite_and_budget(self):
        facts={"budget":7,"items":[
            {"id":"A","cost":4,"impact":7,"requires":[]},
            {"id":"B","cost":3,"impact":6,"requires":["A"]},
            {"id":"C","cost":7,"impact":12,"requires":[]},
            {"id":"D","cost":3,"impact":8,"requires":["C"]}]}
        self.assertEqual(solve("allocation", facts),answer("A,B",13))
        facts["budget"]=0
        self.assertEqual(solve("allocation", facts),answer("empty",0))

    def test_robust_worst_case_not_average(self):
        facts={"budget":10,"options":[
            {"id":"A","cost":6,"normal":100,"disrupted":8},
            {"id":"B","cost":10,"normal":35,"disrupted":18},
            {"id":"C","cost":11,"normal":50,"disrupted":50}]}
        self.assertEqual(solve("robust",facts),answer("B",18))
        facts["budget"]=5
        self.assertEqual(solve("robust",facts),answer("none"))

    def test_inventory_arrivals_before_shipments_and_capacity(self):
        facts={"initial":5,"capacity":12,"days":[
          {"arrival":7,"demand":9},{"arrival":8,"demand":6},{"arrival":0,"demand":5}]}
        self.assertEqual(solve("inventory",facts),answer("finish",0))
        facts["days"][0]["arrival"]=8
        self.assertEqual(solve("inventory",facts),answer("overflow:1",13))
        facts["days"][0]["arrival"]=0
        self.assertEqual(solve("inventory",facts),answer("shortage:1",4))

    def test_routing_budget_and_alphabetical_tiebreak(self):
        facts={"start":"A","destination":"D","budget":7,"edges":[
          {"from":"A","to":"B","minutes":2,"cost":2},
          {"from":"B","to":"D","minutes":4,"cost":4},
          {"from":"A","to":"C","minutes":3,"cost":3},
          {"from":"C","to":"D","minutes":3,"cost":3},
          {"from":"A","to":"D","minutes":1,"cost":8},
          {"from":"B","to":"A","minutes":1,"cost":1}]}
        self.assertEqual(solve("routing",facts),answer("A,B,D",6))
        facts["budget"]=5
        self.assertEqual(solve("routing",facts),answer("none"))

    def test_missing_evidence_only_required_fields(self):
        facts={"capacity":None,"demand":24,"backup_capacity":None,
               "backup_required":False,"budget":80,"cost":70}
        self.assertEqual(solve("evidence",facts),answer("insufficient",None,["capacity"]))
        facts.update(capacity=24)
        self.assertEqual(solve("evidence",facts),answer("approve",24))
        facts.update(backup_required=True)
        self.assertEqual(solve("evidence",facts),answer("insufficient",None,["backup_capacity"]))
        facts.update(backup_capacity=20)
        self.assertEqual(solve("evidence",facts),answer("reject"))
        facts.update(cost=None,budget=None)
        self.assertEqual(solve("evidence",facts),answer("insufficient",None,["budget","cost"]))

class CorpusTests(unittest.TestCase):
    def test_split_pair_regeneration_and_no_answer_leak(self):
        a,b = generate("dev", 123, 10)
        self.assertEqual((a,b),generate("dev",123,10))
        self.assertEqual(len(a),160)
        self.assertEqual(len(b),160)
        self.assertEqual(len(set(x["id"] for x in a)),160)
        self.assertEqual(set(x["id"] for x in a),set(x["id"] for x in b))
        self.assertFalse(any("answer" in x or "gold" in x for x in a))
        self.assertTrue(all(isinstance(x["prompt"],str) for x in a))
        self.assertEqual(set(x["family"] for x in a),set(FAMILY_NAMES))
        c,_ = generate("eval", 456,40)
        self.assertEqual(len(c),640)
        self.assertFalse(set(x["id"] for x in a)&set(x["id"] for x in c))
        self.assertFalse(set(x["pair_id"] for x in a)&set(x["pair_id"] for x in c))

    def test_pairs_one_change_and_family_coverage(self):
        cases,gold = generate("eval",456,40)
        gd={x["id"]:x["answer"] for x in gold}
        pairs={}
        for case in cases:
            pairs.setdefault(case["pair_id"],[]).append(case)
        outcomes={}
        for p in pairs.values():
            self.assertEqual(len(p),2)
            x,y=sorted(p,key=lambda c:c["variant"])
            self.assertEqual(x["family"],y["family"])
            self.assertEqual(sum(x["facts"][k]!=y["facts"][k] for k in x["facts"]),1)
            outcomes.setdefault(x["family"],[]).append(gd[x["id"]]!=gd[y["id"]])
        for family,v in outcomes.items():
            self.assertEqual(len(v),40)
            self.assertTrue(any(v),family)

class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.cases,self.gold=generate("dev",123,2)
    def test_oracle_and_missing(self):
        result=score(self.cases,self.gold,[{"id":r["id"],"answer":r["answer"]} for r in self.gold])
        self.assertEqual(result["exact_accuracy"],1.0)
        self.assertEqual(result["pair_exact_accuracy"],1.0)
        self.assertEqual(score(self.cases,self.gold,[])["exact_accuracy"],0.0)
        self.assertEqual(score(self.cases,self.gold,[])["missing_submissions"],32)
    def test_wrong_value_and_invalid_types_penalized(self):
        sub=[{"id":r["id"],"answer":copy.deepcopy(r["answer"])} for r in self.gold]
        sub[0]["answer"]["value"]=True
        sub[1]["answer"]["decision"]="incorrect"
        r=score(self.cases,self.gold,sub)
        self.assertEqual(r["invalid_submissions"],1)
        self.assertEqual(r["exact_correct"],30)
    def test_reject_duplicate_and_unknown_ids(self):
        a={"id":self.gold[0]["id"],"answer":self.gold[0]["answer"]}
        with self.assertRaises(ValueError): score(self.cases,self.gold,[a,a])
        with self.assertRaises(ValueError): score(self.cases,self.gold,[{"id":"alien","answer":a["answer"]}])
    def test_invalid_missing_fields_and_boolean(self):
        self.assertFalse(validate_answer({"decision":"A","value":True,"missing":[]}))
        self.assertFalse(validate_answer({"decision":"A","value":3,"missing":["a","a"]}))
        self.assertFalse(validate_answer({"decision":"A","value":3}))
        self.assertTrue(validate_answer(answer("insufficient",None,["capacity"])))

if __name__ == "__main__": unittest.main()
