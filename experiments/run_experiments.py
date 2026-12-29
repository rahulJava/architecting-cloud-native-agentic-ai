"""Reproducible synthetic experiments for Architecting Cloud-Native Agentic AI.
No production data, no live LLM. Deterministic seeds. See README.md."""
import json, math, random, re, statistics, time
from collections import Counter, defaultdict

# ---------- Experiment A: lexical vs vector(TF-IDF) vs hybrid RRF ----------
TOPICS = {
 "kafka": "kafka consumer lag partition offset rebalance backpressure ordering".split(),
 "retrieval": "embedding vector hybrid rerank chunk index recall precision".split(),
 "incident": "incident rollback deployment latency timeout queue alert runbook".split(),
 "auth": "authorization tenant permission policy token acl classification".split(),
 "cost": "token budget routing model latency cost cache provider".split(),
}
FILLER = "service system data team production request result state process".split()
rng = random.Random(42)
docs=[]
for i in range(300):
    topic = list(TOPICS)[i % len(TOPICS)]
    words = rng.choices(TOPICS[topic], k=8) + rng.choices(FILLER, k=14)
    # 20% cross-topic noise
    if rng.random()<0.45:
        other=rng.choice([t for t in TOPICS if t!=topic]); words += rng.choices(TOPICS[other], k=7)
    rng.shuffle(words)
    docs.append({"id":i,"topic":topic,"text":" ".join(words)})
queries=[]
for i in range(100):
    topic=list(TOPICS)[i%len(TOPICS)]
    q=" ".join(rng.sample(TOPICS[topic],3))
    queries.append({"q":q,"topic":topic})
N=len(docs); df=Counter()
doc_tokens=[d["text"].split() for d in docs]
for toks in doc_tokens:
    for t in set(toks): df[t]+=1
idf={t:math.log((N+1)/(c+1))+1 for t,c in df.items()}
def tfidf(toks):
    c=Counter(toks); v={t:(1+math.log(n))*idf.get(t,1) for t,n in c.items()}
    norm=math.sqrt(sum(x*x for x in v.values())) or 1
    return {t:x/norm for t,x in v.items()}
doc_vecs=[tfidf(t) for t in doc_tokens]
avgdl=statistics.mean(len(t) for t in doc_tokens)
def bm25(q):
    scores=[]
    for toks in doc_tokens:
        c=Counter(toks); s=0
        for t in q.split():
            if t in c:
                tf=c[t]; s+=idf.get(t,0)*tf*2.2/(tf+1.2*(0.25+0.75*len(toks)/avgdl))
        scores.append(s)
    return scores
def vec(q):
    qv=tfidf(q.split())
    return [sum(qv.get(t,0)*dv.get(t,0) for t in qv) for dv in doc_vecs]
def rank(scores,k=20): return sorted(range(N),key=lambda i:-scores[i])[:k]
def metrics(rankings):
    rec=[];prec=[]
    for r,query in zip(rankings,queries):
        rel={d["id"] for d in docs if d["topic"]==query["topic"]}
        top=r[:5]; hits=sum(1 for i in top if i in rel)
        rec.append(hits/min(5,len(rel))); prec.append(hits/5)
    return round(statistics.mean(rec),4),round(statistics.mean(prec),4)
results={}
for name,fn in [("bm25",bm25),("tfidf_vector",vec)]:
    t0=time.perf_counter(); rankings=[rank(fn(q["q"])) for q in queries]; dt=(time.perf_counter()-t0)/len(queries)*1000
    r,p=metrics(rankings); results[name]={"recall_at_5_normalized":r,"precision_at_5":p,"mean_ms_per_query_local":round(dt,3)}
# hybrid RRF
t0=time.perf_counter(); hybrid=[]
for q in queries:
    fused=defaultdict(float)
    for ranking in [rank(bm25(q["q"])),rank(vec(q["q"]))]:
        for pos,doc in enumerate(ranking): fused[doc]+=1/(60+pos+1)
    hybrid.append(sorted(fused,key=lambda i:-fused[i])[:20])
dt=(time.perf_counter()-t0)/len(queries)*1000
r,p=metrics(hybrid); results["hybrid_rrf"]={"recall_at_5_normalized":r,"precision_at_5":p,"mean_ms_per_query_local":round(dt,3)}
expA={"corpus_docs":300,"queries":100,"seed":42,"note":"Synthetic topic corpus; TF-IDF cosine is a transparent vector baseline, not a neural embedding.","results":results}

# ---------- Experiment B: naive retry vs claim-first ----------
def trial(strategy,rng):
    # side effect applied, confirmation lost with p=.3, worker dies after dispatch p=.2
    applied=1; duplicates=0; unresolved=0; steps=1
    confirmation_lost=rng.random()<0.3
    if confirmation_lost:
        if strategy=="naive_retry":
            duplicates=1; applied+=1; steps+=1
        elif strategy=="claim_first_reconcile":
            steps+=2  # ledger check + downstream verify, no re-apply
        elif strategy=="claim_first_no_downstream_check":
            unresolved=1; steps+=1
    return duplicates,unresolved,steps
expB={}
for strat in ["naive_retry","claim_first_reconcile","claim_first_no_downstream_check"]:
    rng=random.Random(7); out=[trial(strat,rng) for _ in range(1000)]
    expB[strat]={"trials":1000,"duplicate_actions":sum(x[0] for x in out),"unresolved":sum(x[1] for x in out),"mean_steps":round(statistics.mean(x[2] for x in out),3)}
expB["assumptions"]="Confirmation lost in 30% of trials (seed 7); claim-first reconcile can query downstream by operation ID."

# ---------- Experiment C: routing policy simulation ----------
# Synthetic tasks: easy 70% / hard 30%. Assumed success/latency/cost per route, stated openly.
rng=random.Random(11); tasks=[("hard" if rng.random()<0.3 else "easy") for _ in range(1000)]
ROUTES={ # success, latency_s, cost_usd
 ("small","easy"):(0.96,2,0.01),("small","hard"):(0.55,3,0.015),
 ("large","easy"):(0.98,8,0.08),("large","hard"):(0.90,12,0.12)}
def simulate(policy):
    rng=random.Random(99); succ=0;lat=0;cost=0
    for t in tasks:
        route=policy(t,rng)
        p,l,c=ROUTES[(route,t)]
        ok=rng.random()<p
        # router escalation: small failure on hard escalates to large once
        if route=="small" and not ok and policy.__name__=="routed_with_escalation":
            p2,l2,c2=ROUTES[("large",t)]; ok=rng.random()<p2; l+=l2;c+=c2
        succ+=ok;lat+=l;cost+=c
    return {"tasks":1000,"success_rate":round(succ/1000,3),"mean_latency_s":round(lat/1000,2),"cost_per_success_usd":round(cost/max(succ,1),4),"total_cost_usd":round(cost,2)}
def always_large(t,rng): return "large"
def always_small(t,rng): return "small"
def routed_with_escalation(t,rng):
    # imperfect difficulty classifier: 85% correct
    predicted=t if rng.random()<0.85 else ("easy" if t=="hard" else "hard")
    return "large" if predicted=="hard" else "small"
expC={name:simulate(fn) for name,fn in [("always_large",always_large),("always_small",always_small),("routed_with_escalation",routed_with_escalation)]}
expC["assumptions"]="Simulation only: 70/30 easy/hard, classifier 85% correct, success/latency/cost table in script. Not a live-model benchmark."

out={"experiment_a_retrieval":expA,"experiment_b_recovery":expB,"experiment_c_routing":expC}
print(json.dumps(out,indent=2))
with open(__file__.replace("run_experiments.py","results.json"),"w") as f: json.dump(out,f,indent=2)

# ---------- Experiment D: Sentinel vs deterministic workflow ----------
# Identical synthetic incidents. This is a decision-model simulation with
# assumed parameters, not a live-model or production benchmark.
categories=(["known_pattern"]*500+["novel_combination"]*250+
            ["missing_evidence"]*150+["misleading_signal"]*100)
random.Random(2027).shuffle(categories)
PARAMS={
 "deterministic_workflow":{
  "known_pattern":(.96,4,.02,.03),"novel_combination":(.35,12,.03,.35),
  "missing_evidence":(.45,15,.03,.50),"misleading_signal":(.55,10,.03,.30)},
 "sentinel_agent":{
  "known_pattern":(.94,6,.18,.06),"novel_combination":(.78,9,.28,.18),
  "missing_evidence":(.72,11,.24,.25),"misleading_signal":(.68,9,.26,.22)}}
expD={}
for system,table in PARAMS.items():
    rng=random.Random(2028); succ=corr=dup=0; minutes=cost=0.0; by={}
    for cat in categories:
        p,t,c,pc=table[cat]; ok=rng.random()<p; corrected=rng.random()<pc
        succ+=ok; corr+=corrected; minutes+=t; cost+=c
        # Both use claim-first idempotency, so duplicate writes are zero by design.
        d=by.setdefault(cat,{"n":0,"success":0,"corrections":0})
        d["n"]+=1; d["success"]+=ok; d["corrections"]+=corrected
    expD[system]={"incidents":1000,"verified_useful_evidence_rate":round(succ/1000,3),
      "mean_minutes_to_useful_evidence":round(minutes/1000,2),
      "total_cost_usd":round(cost,2),"cost_per_success_usd":round(cost/succ,4),
      "human_corrections":corr,"duplicate_actions":dup,
      "by_category":{k:{"n":v["n"],"success_rate":round(v["success"]/v["n"],3),
                        "corrections":v["corrections"]} for k,v in by.items()}}
expD["assumptions"]=("Synthetic identical incidents: 500 known, 250 novel, 150 missing-evidence, "
 "100 misleading; success/time/cost/correction parameters are assumptions in the script; "
 "both systems use claim-first idempotency. Not a live-model benchmark.")
out["experiment_d_sentinel_vs_deterministic"]=expD
print(json.dumps({"experiment_d_sentinel_vs_deterministic":expD},indent=2))
with open(__file__.replace("run_experiments.py","results.json"),"w") as f: json.dump(out,f,indent=2)

# ---------- Experiment E: hybrid routing (the strategy Experiment D recommends) ----------
# A triage classifier sends predicted-known incidents to the deterministic
# workflow and everything else to Sentinel. Classifier accuracy is assumed:
# known-pattern incidents are recognized 90% of the time; novel, missing-
# evidence, and misleading incidents are recognized as not-known 85% of the
# time. Misrouted incidents keep the receiving system's parameters, so the
# cost of classifier error is inside the result, not assumed away.
ROUTE_ACCURACY={"known_pattern":0.90,"novel_combination":0.85,
                "missing_evidence":0.85,"misleading_signal":0.85}
rng=random.Random(2029); succ=corr=misrouted=0; minutes=cost=0.0; routed={"deterministic_workflow":0,"sentinel_agent":0}
for cat in categories:
    correct=rng.random()<ROUTE_ACCURACY[cat]
    if cat=="known_pattern":
        system="deterministic_workflow" if correct else "sentinel_agent"
    else:
        system="sentinel_agent" if correct else "deterministic_workflow"
    misrouted+=not correct; routed[system]+=1
    p,t,c,pc=PARAMS[system][cat]
    succ+=rng.random()<p; corr+=rng.random()<pc; minutes+=t; cost+=c
expE={"incidents":1000,"verified_useful_evidence_rate":round(succ/1000,3),
  "mean_minutes_to_useful_evidence":round(minutes/1000,2),
  "total_cost_usd":round(cost,2),"cost_per_success_usd":round(cost/succ,4),
  "human_corrections":corr,"duplicate_actions":0,
  "routed_to":routed,"misrouted":misrouted,
  "assumptions":("Hybrid routing on the identical Experiment D incidents and parameters; "
   "triage classifier recognizes known patterns 90% and not-known categories 85%; "
   "misrouted incidents keep the receiving system's parameters. Simulation only.")}
out["experiment_e_hybrid_routing"]=expE
print(json.dumps({"experiment_e_hybrid_routing":expE},indent=2))
with open(__file__.replace("run_experiments.py","results.json"),"w") as f: json.dump(out,f,indent=2)
