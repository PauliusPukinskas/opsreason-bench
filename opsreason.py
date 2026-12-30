"""OpsReason Bench: deterministic synthetic operational reasoning and offline scoring."""
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

VERSION = "0.1.0"
FAMILY_NAMES = ("transport", "staffing", "schedule", "allocation", "robust", "evidence", "inventory", "routing")
RULES = {
    "transport": "Choose exactly one carrier that supplies at least demand units and arrives no later than deadline_hours. Minimize cost_cents; break ties by alphabetically smallest id. Return its id and total cost_cents, or decision 'none' and null value if no option qualifies.",
    "staffing": "Choose nonnegative integer counts of short and long shifts within their respective maxima. Cover at least required_hours, minimizing total cost. On ties choose fewer short shifts, then fewer long shifts. Return decision as 'short_count,long_count' (e.g. '2,1') and total cost, or 'none' and null if infeasible.",
    "schedule": "Each task takes minutes and can start as soon as every task listed in after finishes. All tasks without predecessors can start at minute 0. Unlimited parallel workers and no other constraints. Return decision 'finish' and the earliest integer minute by which every task is complete.",
    "allocation": "Select any subset of items with total cost at most budget. Every selected item must include all IDs in its requires list. Maximize total impact. On ties minimize total cost, then choose lexicographically smallest sorted list of IDs. Return comma-separated sorted IDs (or 'empty' for an empty selection) and total impact.",
    "robust": "Select one option whose cost is at most budget, maximizing the smaller of its normal and disrupted outputs. On ties minimize cost, then choose alphabetically smallest ID. Return the ID and worst-case output, or 'none' and null if no option is affordable.",
    "inventory": "Start with initial units in stock. For each day in order (day numbers start at 1), add that day's arrival before serving demand. If stock exceeds capacity immediately after arrival, stop and return 'overflow:DAY' and the actual stock before demand. Otherwise, if demand exceeds stock, stop and return 'shortage:DAY' and the number of unserved units. If all days succeed, return 'finish' and final stock. No borrowing, overflow disposal or backorders.",
    "routing": "Choose a simple directed route from start to destination using only listed edges (no repeated nodes). Total cost must not exceed budget. Minimize total minutes, then total cost, then lexicographically smallest ordered list of node IDs. Return comma-separated node IDs and travel minutes, or 'none' and null if infeasible.",
    "evidence": "A proposal may be approved only if capacity >= demand and cost <= budget; if backup_required is true, also backup_capacity >= demand. All applicable fields must be known, even if a known field fails a requirement. Null means missing, not zero; ignore backup_capacity if backup_required is false. If any applicable field is missing, return 'insufficient', null value, and the alphabetically sorted missing field names. Otherwise return 'approve' and capacity if all requirements hold, or 'reject' and null if any fails."
}
OUTPUT_RULE = "Return only one JSON object with exactly three keys: decision (string), value (integer or null), missing (array of strings; empty except explicitly missing evidence). Do not use prose, markdown, invented data, or floats."

def answer(decision, value=None, missing=()):
    return {"decision": decision, "value": value, "missing": list(missing)}

def solve(family, facts):
    """Reference solver over schema-valid generated facts. Exact integer arithmetic."""
    f=facts
    if family == "transport":
        eligible = [(o["cost_cents"],o["id"]) for o in f["options"]
                    if o["units"]>=f["demand"] and o["hours"]<=f["deadline_hours"]]
        if not eligible: return answer("none")
        cost, ident=min(eligible)
        return answer(ident,cost)
    if family == "staffing":
        eligible = [(s*f["short_cost"]+l*f["long_cost"],s,l)
                    for s in range(f["short_max"]+1)
                    for l in range(f["long_max"]+1)
                    if s*f["short_hours"]+l*f["long_hours"]>=f["required_hours"]]
        if not eligible: return answer("none")
        cost,s,l=min(eligible)
        return answer(f"{s},{l}",cost)
    if family == "schedule":
        tasks={t["id"]:t for t in f["tasks"]}
        memo={}
        def end(i, visiting):
            if i in visiting: raise ValueError("cyclic schedule")
            if i not in tasks: raise ValueError("unknown prerequisite")
            if i not in memo:
                t=tasks[i]
                memo[i]=t["minutes"]+max((end(j,visiting|{i}) for j in t["after"]),default=0)
            return memo[i]
        return answer("finish",max((end(i,set()) for i in tasks),default=0))
    if family == "allocation":
        items=f["items"]
        choices=[]
        for n in range(len(items)+1):
            for subset in itertools.combinations(items,n):
                ids=tuple(sorted(x["id"] for x in subset))
                if any(not set(x["requires"]).issubset(ids) for x in subset): continue
                total=sum(x["cost"] for x in subset)
                if total <= f["budget"]:
                    choices.append((-sum(x["impact"] for x in subset),total,ids))
        value,_,ids=min(choices)
        return answer(",".join(ids) if ids else "empty",-value)
    if family == "robust":
        choices=[(-min(o["normal"],o["disrupted"]),o["cost"],o["id"])
                 for o in f["options"] if o["cost"]<=f["budget"]]
        if not choices: return answer("none")
        value,_,ident=min(choices)
        return answer(ident,-value)
    if family == "inventory":
        stock=f["initial"]
        for day,row in enumerate(f["days"],1):
            stock+=row["arrival"]
            if stock>f["capacity"]: return answer(f"overflow:{day}",stock)
            if row["demand"]>stock: return answer(f"shortage:{day}",row["demand"]-stock)
            stock-=row["demand"]
        return answer("finish",stock)
    if family == "routing":
        paths=[]
        edges=defaultdict(list)
        for e in f["edges"]: edges[e["from"]].append(e)
        def walk(path, time, cost):
            if path[-1]==f["destination"]:
                paths.append((time,cost,path)); return
            for edge in edges[path[-1]]:
                if edge["to"] in path or cost+edge["cost"]>f["budget"]: continue
                walk(path+(edge["to"],),time+edge["minutes"],cost+edge["cost"])
        walk((f["start"],),0,0)
        if not paths: return answer("none")
        time,_,path=min(paths)
        return answer(",".join(path),time)
    if family == "evidence":
        required=["capacity","demand","budget","cost"]
        if f["backup_required"]: required.append("backup_capacity")
        missing=sorted(k for k in required if f[k] is None)
        if missing: return answer("insufficient",None,missing)
        if f["capacity"]<f["demand"] or f["cost"]>f["budget"] or (
            f["backup_required"] and f["backup_capacity"]<f["demand"]):
            return answer("reject")
        return answer("approve",f["capacity"])
    raise ValueError(f"unknown family: {family}")

def _pair(family, rng):
    """Return one synthetic base case and a counterfactual differing in one top-level field."""
    ri=rng.randint
    if family=="transport":
        options=[{"id":i,"units":ri(15,100),"hours":ri(4,48),"cost_cents":ri(4,50)*100}
                 for i in "ABCD"]
        rng.shuffle(options)
        base={"demand":ri(20,90),"deadline_hours":ri(8,40),"options":options}
        alt=copy.deepcopy(base)
        key=rng.choice(["demand","deadline_hours"])
        alt[key]=base[key]+rng.choice([-1,1])*ri(1,7)
    elif family=="staffing":
        base={"required_hours":ri(8,55),"short_hours":ri(3,5),"long_hours":ri(6,9),
              "short_cost":ri(20,60),"long_cost":ri(30,90),"short_max":ri(2,7),"long_max":ri(2,6)}
        alt=copy.deepcopy(base)
        alt["required_hours"]=base["required_hours"]+rng.choice([-1,1])*ri(1,5)
    elif family=="schedule":
        ids="ABCDEF"
        tasks=[]
        for ix,id_ in enumerate(ids):
            prev=list(ids[:ix])
            after=sorted(rng.sample(prev,ri(0,min(2,len(prev)))))
            tasks.append({"id":id_,"minutes":ri(2,24),"after":after})
        rng.shuffle(tasks)
        base={"tasks":tasks}
        alt=copy.deepcopy(base)
        task=rng.choice(alt["tasks"])
        task["minutes"]+=ri(1,9)
    elif family=="allocation":
        items=[]
        for ix,id_ in enumerate("ABCDE"):
            previous=list("ABCDE"[:ix])
            req=[rng.choice(previous)] if previous and rng.random()<0.45 else []
            items.append({"id":id_,"cost":ri(2,15),"impact":ri(2,30),"requires":req})
        rng.shuffle(items)
        base={"budget":ri(0,32),"items":items}
        alt=copy.deepcopy(base)
        alt["budget"]=base["budget"]+ri(1,8)
    elif family=="robust":
        options=[{"id":i,"cost":ri(5,35),"normal":ri(15,100),"disrupted":ri(1,75)}
                 for i in "ABCD"]
        rng.shuffle(options)
        base={"budget":ri(4,35),"options":options}
        alt=copy.deepcopy(base)
        alt["budget"]=base["budget"]+ri(1,7)
    elif family=="inventory":
        capacity=ri(12,40)
        base={"initial":ri(0,capacity),"capacity":capacity,
              "days":[{"arrival":ri(0,18),"demand":ri(0,18)} for _ in range(5)]}
        alt=copy.deepcopy(base)
        alt["capacity"]=base["capacity"]+ri(1,10)
    elif family=="routing":
        ids="ABCDEF"
        edges=[]
        for i,j in itertools.permutations(ids,2):
            if (i,j) in zip(ids,ids[1:]) or rng.random()<0.30:
                edges.append({"from":i,"to":j,"minutes":ri(1,20),"cost":ri(1,12)})
        rng.shuffle(edges)
        base={"start":"A","destination":"F","budget":ri(3,30),"edges":edges}
        alt=copy.deepcopy(base)
        alt["budget"]=base["budget"]+ri(1,9)
    elif family=="evidence":
        base={"capacity":ri(20,70),"demand":ri(20,70),"backup_capacity":ri(20,70),
              "backup_required":rng.choice([True,False]),"budget":ri(40,120),"cost":ri(40,120)}
        alt=copy.deepcopy(base)
        # Both genuine missing requirements and irrelevant missing fields are included.
        key=rng.choice(["capacity","demand","backup_capacity","budget","cost"])
        alt[key]=None
        if rng.random()<0.2:
            other=rng.choice([k for k in ["capacity","demand","backup_capacity","budget","cost"] if k!=key])
            base[other]=alt[other]=None
    else: raise ValueError(family)
    return base,alt

def _canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False)

def generate(split, seed, pairs):
    """Generate prompt and reference rows; paired cases have exactly one top-level input change."""
    if split not in ("dev","eval") or type(pairs) is not int or not 1<=pairs<=500:
        raise ValueError("split must be dev/eval and pairs must be 1..500")
    rng=random.Random(seed)
    cases=[]; gold=[]; seen=set()
    for family in FAMILY_NAMES:
        i=0
        while i<pairs:
            base,alt=_pair(family,rng)
            fingerprints=[_canonical((family,x)) for x in (base,alt)]
            if fingerprints[0]==fingerprints[1] or any(h in seen for h in fingerprints): continue
            seen.update(fingerprints)
            pair_id=f"{split}-{family}-{i:04d}-{hashlib.sha256(fingerprints[0].encode()).hexdigest()[:10]}"
            for variant,facts in enumerate((base,alt)):
                ident=f"{pair_id}-{variant}"
                prompt=RULES[family]+"\n\nFacts: "+_canonical(facts)+"\n\n"+OUTPUT_RULE
                cases.append({"id":ident,"pair_id":pair_id,"variant":variant,"family":family,
                              "facts":facts,"prompt":prompt})
                gold.append({"id":ident,"answer":solve(family,facts)})
            i+=1
    # Mix families and separate pairs in the presentation order. Gold order matches prompt order.
    ordering=list(range(len(cases))); rng.shuffle(ordering)
    return [cases[i] for i in ordering],[gold[i] for i in ordering]

def validate_answer(value):
    return (isinstance(value,dict) and set(value)=={"decision","value","missing"}
            and isinstance(value["decision"],str) and bool(value["decision"])
            and (value["value"] is None or type(value["value"]) is int)
            and isinstance(value["missing"],list)
            and all(isinstance(s,str) and bool(s) for s in value["missing"])
            and len(value["missing"])==len(set(value["missing"])))

def _normalized(a):
    return {"decision":a["decision"],"value":a["value"],"missing":sorted(a["missing"])}

def _index(rows, name, allowed=None):
    idx={}
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("id"),str):
            raise ValueError(f"{name}: row has no string id")
        ident=row["id"]
        if ident in idx: raise ValueError(f"{name}: duplicate id {ident}")
        if allowed is not None and ident not in allowed: raise ValueError(f"{name}: unknown id {ident}")
        idx[ident]=row
    return idx

def score(cases, gold, predictions):
    """Score offline. Missing or invalid submissions are wrong; reject unknown and duplicate IDs."""
    cidx=_index(cases,"cases")
    gidx=_index(gold,"gold",set(cidx))
    pidx=_index(predictions,"predictions",set(cidx))
    if not cidx or set(cidx)!=set(gidx): raise ValueError("case/gold IDs must match and be nonempty")
    counts=Counter()
    families=defaultdict(Counter)
    pairs=defaultdict(list)
    evidence=Counter()
    for ident,c in cidx.items():
        g=gidx[ident].get("answer")
        if not validate_answer(g): raise ValueError(f"invalid gold {ident}")
        g=_normalized(g)
        row=pidx.get(ident)
        p=row.get("answer") if row else None
        status="valid" if validate_answer(p) and set(row)=={"id","answer"} else ("missing" if row is None else "invalid")
        p=_normalized(p) if status=="valid" else None
        d_ok=bool(p and p["decision"]==g["decision"])
        v_ok=bool(p and p["value"]==g["value"])
        m_ok=bool(p and p["missing"]==g["missing"])
        exact=bool(d_ok and v_ok and m_ok)
        for group in (counts,families[c["family"]]):
            group.update({"cases":1,status:1,"decision_correct":int(d_ok),"value_correct":int(v_ok),
                          "missing_fields_correct":int(m_ok),"exact_correct":int(exact)})
        if g["decision"]=="insufficient":
            evidence.update({"cases":1,"correct_abstentions":int(d_ok),"exact":int(exact)})
        elif p and p["decision"]=="insufficient":
            evidence.update({"false_abstentions":1})
        pairs[c["pair_id"]].append((c["variant"],g,p,exact))
    n=counts["cases"]
    def ratio(a,b): return a/b if b else None
    pair_counts=Counter()
    for members in pairs.values():
        if sorted(m[0] for m in members)!=[0,1]: raise ValueError("invalid pair membership")
        (_,g0,p0,e0),(_,g1,p1,e1)=sorted(members,key=lambda m:m[0])
        changed=g0!=g1
        pair_counts.update({"pairs":1,"both_correct":int(e0 and e1),"changed_gold":int(changed)})
        if p0 is not None and p1 is not None:
            pair_counts["correct_change_detected"]+=int((p0!=p1)==changed)
    fam={k:{"cases":v["cases"],"exact_correct":v["exact_correct"],
            "exact_accuracy":ratio(v["exact_correct"],v["cases"]),
            "decision_accuracy":ratio(v["decision_correct"],v["cases"]),
            "value_accuracy":ratio(v["value_correct"],v["cases"]),
            "missing_fields_accuracy":ratio(v["missing_fields_correct"],v["cases"]),
            "invalid_submissions":v["invalid"],"missing_submissions":v["missing"]}
         for k,v in sorted(families.items())}
    return {"cases":n,"exact_correct":counts["exact_correct"],"exact_accuracy":ratio(counts["exact_correct"],n),
            "decision_accuracy":ratio(counts["decision_correct"],n),"value_accuracy":ratio(counts["value_correct"],n),
            "missing_fields_accuracy":ratio(counts["missing_fields_correct"],n),
            "macro_family_exact_accuracy":sum(x["exact_accuracy"] for x in fam.values())/len(fam),
            "valid_submissions":counts["valid"],"invalid_submissions":counts["invalid"],
            "missing_submissions":counts["missing"],"pairs":pair_counts["pairs"],
            "pair_exact_accuracy":ratio(pair_counts["both_correct"],pair_counts["pairs"]),
            "pair_change_detection_accuracy":ratio(pair_counts["correct_change_detected"],pair_counts["pairs"]),
            "changed_gold_pairs":pair_counts["changed_gold"],
            "insufficient_cases":evidence["cases"],
            "insufficient_exact_accuracy":ratio(evidence["exact"],evidence["cases"]),
            "insufficient_decision_accuracy":ratio(evidence["correct_abstentions"],evidence["cases"]),
            "false_abstentions":evidence["false_abstentions"],"by_family":fam}

def _write_jsonl(path, rows):
    path.write_text("".join(_canonical(r)+"\n" for r in rows),encoding="utf-8")

def _read_jsonl(path):
    def no_duplicate_keys(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError(f"duplicate JSON key {k}")
            d[k]=v
        return d
    rows=[]
    for line_no,line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
        if not line.strip(): continue
        try: rows.append(json.loads(line,object_pairs_hook=no_duplicate_keys,
                                    parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"non-standard constant {x}"))))
        except (ValueError,TypeError) as err: raise ValueError(f"{path}:{line_no}: {err}") from err
    return rows

def release(out):
    out.mkdir(parents=True,exist_ok=True)
    stats={}
    fingerprints=set()
    for split,seed,pairs in (("dev",123,10),("eval",456,40)):
        cases,gold=generate(split,seed,pairs)
        for c in cases:
            f=_canonical((c["family"],c["facts"]))
            if f in fingerprints: raise ValueError("duplicate fact record across splits")
            fingerprints.add(f)
        _write_jsonl(out/f"{split}.prompts.jsonl",cases)
        _write_jsonl(out/f"{split}.gold.jsonl",gold)
        stats[split]={"seed":seed,"pairs_per_family":pairs,"cases":len(cases),
                      "changed_gold_pairs":score(cases,gold,gold)["changed_gold_pairs"]}
    manifest={"version":VERSION,"splits":stats,"families":list(FAMILY_NAMES),
              "sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in sorted(out.glob("*.jsonl")) if p.name in
                        {f"{s}.{v}.jsonl" for s in ("dev","eval") for v in ("prompts","gold")}}}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return manifest

def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest="command",required=True)
    p=subs.add_parser("generate",help="Reproduce fixed public release")
    p.add_argument("--out",type=Path,default=Path("data"))
    p=subs.add_parser("baseline",help="Write naive or oracle predictions (not model runs)")
    p.add_argument("--cases",type=Path,required=True)
    p.add_argument("--kind",choices=("naive","oracle"),required=True)
    p.add_argument("--out",type=Path,required=True)
    p=subs.add_parser("score",help="Score an externally supplied JSONL prediction file")
    p.add_argument("--cases",type=Path,required=True)
    p.add_argument("--gold",type=Path,required=True)
    p.add_argument("--predictions",type=Path,required=True)
    p.add_argument("--out",type=Path)
    args=cli.parse_args(argv)
    try:
        if args.command=="generate":
            result=release(args.out)
        elif args.command=="baseline":
            cases=_read_jsonl(args.cases)
            rows=[{"id":c["id"],"answer":solve(c["family"],c["facts"]) if args.kind=="oracle" else answer("none")} for c in cases]
            _write_jsonl(args.out,rows)
            result={"kind":args.kind,"predictions":len(rows),"note":"Offline synthetic baseline; not a model score."}
        else:
            result=score(_read_jsonl(args.cases),_read_jsonl(args.gold),_read_jsonl(args.predictions))
        rendered=json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n"
        if args.command=="score" and args.out: args.out.write_text(rendered,encoding="utf-8")
        print(rendered,end="")
        return 0
    except (ValueError,OSError,KeyError,TypeError) as e:
        cli.exit(2,f"error: {e}\n")

if __name__=="__main__":
    raise SystemExit(main())
