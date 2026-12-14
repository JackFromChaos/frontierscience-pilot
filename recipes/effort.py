"""Гипотеза Дениса 14.12 02:53: план дешёвой моделью + Ember с прикрученным рассуждением дешевле Ember в лоб.
usage: effort.py <out.json>   50 олимпиадных задач физики. Плечи:
  ember-min       — Ember в лоб, reasoning.effort=minimal
  ember-low       — Ember в лоб, reasoning.effort=low
  qplan>ember-min — Qwen4 пишет план (не решает), Ember minimal решает по плану
База: Ember в лоб на максимальном усилии — out-ember-fs-all.json (32k) и pool-meta_muse-ember.json (64k).
"""
import json, os, re, sys, glob
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan_review_solve as P
ROOT = os.path.expanduser("~/frontierscience-pilot")
SOLVE = P.SOLVE.replace("a reviewed solution plan", "a solution plan written by another model")
def ember(effort, **kw): return sf.Model(P.EMBER, params={"max_tokens": 64000, "reasoning.effort": effort}, **kw)
arms = {
    "ember-min": lambda: ember("minimal", name="ember-min"),
    "ember-low": lambda: ember("low", name="ember-low"),
    "qplan>ember-min": lambda: sf.Fanout([P.plan], name="qplan-ember-min") >> sf.Synthesize(ember("minimal", name="ember-min-solve", prompt=SOLVE)),
}
T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
ids = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(T + "*.json")
             if (m := json.load(open(f))["metadata"])["format"] == "olympic" and m["subject"] == "physics")
out = sys.argv[1]
sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
try: sf.connect("openrouter", api_key=key)
except Exception as e: print("connect:", type(e).__name__)
res = json.load(open(out)) if os.path.exists(out) else {}
for k, mk in arms.items():
    if k in res and "error" not in res[k]: continue
    try:
        rep = sf.evaluate(mk(), benchmark="inspect-frontierscience", cases=ids); c = rep.candidates.only
        res[k] = {"score": c.score, "cost": str(rep.usage.cost_usd), "usage": str(rep.usage),
                  "cases": {str(x.case_id): {"status": x.status, "score": (x.grade.score if x.status == "scored" else None)} for x in c.cases}}
    except Exception as e:
        res[k] = {"error": f"{type(e).__name__}: {str(e)[:400]}"}
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    print(k, res[k].get("score"), res[k].get("cost"), res[k].get("usage", "")[:140], res[k].get("error", ""), flush=True)
