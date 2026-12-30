"""Independent algorithmic cross-check of the generated gold answers.

This is internal verification, not an external expert review. It purposely
does not call opsreason.solve or its helpers.
"""
import argparse
import itertools
import json
import math
from pathlib import Path

def check(family,f):
    d="none"; v=None; m=[]
    if family=="transport":
        for o in sorted(f["options"],key=lambda x:(x["cost_cents"],x["id"])):
            if (o["units"]-f["demand"]>=0 and f["deadline_hours"]-o["hours"]>=0):
                d,v=o["id"],o["cost_cents"];break
    elif family=="staffing":
        # For a fixed number of short shifts, the minimum long count is optimal.
        candidates=[]
        for s in range(f["short_max"]+1):
            l=max(0,math.ceil((f["required_hours"]-s*f["short_hours"])/f["long_hours"]))
            if l<=f["long_max"]:candidates.append((s*f["short_cost"]+l*f["long_cost"],s,l))
        if candidates:
            v,s,l=min(candidates);d=f"{s},{l}"
    elif family=="schedule":
        remaining=list(f["tasks"]);ends={}
        while remaining:
            ready=[t for t in remaining if all(i in ends for i in t["after"])]
            if not ready: raise ValueError("unresolvable graph")
            for t in ready:
                ends[t["id"]]=t["minutes"]+max([0]+[ends[i] for i in t["after"]])
                remaining.remove(t)
        d,v="finish",max([0]+list(ends.values()))
    elif family=="allocation":
        items=sorted(f["items"],key=lambda x:x["id"])
        # Bitmask prerequisite closure instead of tuple combinations.
        index={x["id"]:i for i,x in enumerate(items)}
        required=[sum(1<<index[r] for r in x["requires"]) for x in items]
        best=(0,0,())
        for mask in range(1<<len(items)):
            chosen=[i for i in range(len(items)) if mask&(1<<i)]
            if any(required[i]&mask!=required[i] for i in chosen):continue
            cost=sum(items[i]["cost"] for i in chosen)
            if cost>f["budget"]:continue
            result=(-sum(items[i]["impact"] for i in chosen),cost,tuple(items[i]["id"] for i in chosen))
            if result<best:best=result
        d=",".join(best[2]) or "empty";v=-best[0]
    elif family=="robust":
        affordable=[o for o in f["options"] if o["cost"]<=f["budget"]]
        for target in sorted({min(o["normal"],o["disrupted"]) for o in affordable},reverse=True):
            qualifying=[o for o in affordable if o["normal"]>=target and o["disrupted"]>=target]
            if qualifying:
                d=min(qualifying,key=lambda o:(o["cost"],o["id"]))["id"];v=target;break
    elif family=="evidence":
        fields={k for k in f if k not in ("backup_required","backup_capacity")}
        if f["backup_required"]:fields.add("backup_capacity")
        m=sorted(k for k in fields if f[k] is None)
        if m:d="insufficient"
        else:
            capacities=[f["capacity"]]+([f["backup_capacity"]] if f["backup_required"] else [])
            feasible=min(capacities)>=f["demand"] and f["budget"]>=f["cost"]
            d="approve" if feasible else "reject"
            v=f["capacity"] if feasible else None
    elif family=="inventory":
        # Compute pre- and post-demand balances via cumulative sums.
        n=len(f["days"])
        pre=[f["initial"]+sum(x["arrival"] for x in f["days"][:i+1])-
                         sum(x["demand"] for x in f["days"][:i]) for i in range(n)]
        post=[x-row["demand"] for x,row in zip(pre,f["days"])]
        violations=[(i,"overflow",pre[i]) if pre[i]>f["capacity"] else (i,"shortage",-post[i])
                    for i in range(n) if pre[i]>f["capacity"] or post[i]<0]
        if violations:
            i,which,v=violations[0];d=f"{which}:{i+1}"
        else:d,v="finish",post[-1] if post else f["initial"]
    elif family=="routing":
        # Enumerate intermediate-node permutations rather than traversing edges.
        edge={(x["from"],x["to"]):(x["minutes"],x["cost"]) for x in f["edges"]}
        nodes=sorted(({v for pair in edge for v in pair}|{f["start"],f["destination"]})-
                     {f["start"],f["destination"]})
        candidates=[]
        for n in range(len(nodes)+1):
            for middle in itertools.permutations(nodes,n):
                route=(f["start"],)+middle+(f["destination"],)
                links=list(zip(route,route[1:]))
                if not all(link in edge for link in links):continue
                total_cost=sum(edge[link][1] for link in links)
                if total_cost<=f["budget"]:
                    candidates.append((sum(edge[link][0] for link in links),total_cost,route))
        if candidates:
            v,_,route=min(candidates);d=",".join(route)
    else: raise ValueError(family)
    return {"decision":d,"value":v,"missing":m}

def audit(cases,gold):
    idx={x["id"]:x["answer"] for x in gold}
    if len(idx)!=len(gold) or len(cases)!=len(gold) or set(idx)!={c["id"] for c in cases}:
        raise ValueError("mismatched IDs")
    for c in cases:
        got=check(c["family"],c["facts"])
        if got!=idx[c["id"]]:
            raise ValueError(f"gold mismatch {c['id']}: {got} != {idx[c['id']]}")
    return len(cases)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path,default=Path("data"))
    args=cli.parse_args()
    def read(path):
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    stats={split:audit(read(args.data/f"{split}.prompts.jsonl"),read(args.data/f"{split}.gold.jsonl"))
           for split in ("dev","eval")}
    print(json.dumps({"crosschecked_cases":sum(stats.values()),"splits":stats},indent=2))
