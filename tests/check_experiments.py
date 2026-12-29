import json, pathlib, sys
root=pathlib.Path(__file__).resolve().parents[1]
expected=json.loads((root/"results/results.json").read_text())
fresh=json.loads((root/"experiments/results.json").read_text())
def strip(x):
    if isinstance(x,dict): return {k:strip(v) for k,v in x.items() if "mean_ms" not in k.lower()}
    if isinstance(x,list): return [strip(v) for v in x]
    return x
if strip(expected)!=strip(fresh):
    print("deterministic experiment results differ"); sys.exit(1)
print("deterministic experiment results match published results")
