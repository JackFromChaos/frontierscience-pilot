"""Замена сильной модели в схеме prs-v1 и решение в лоб на тех же задачах.
usage: swap.py <out.json> <case_id,...> <route>...   (route без префикса openrouter/)
Для каждой модели M: pipe = Qwen план → M ревью плана → Qwen и M решают → M сводит; solo = M из коробки.
"""
import json, os, re, sys
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan_review_solve as P

def pipe(route):
    n = route.split("/")[-1]; R = "openrouter/" + route; pr = {"max_tokens": 60000}
    plan_rev = sf.Fanout([P.plan], name=f"planrev-{n}") >> sf.Synthesize(sf.Model(R, name=f"{n}-planrev", prompt=P.PLAN_REVIEW, params=pr))
    sq = sf.Fanout([plan_rev], name=f"qsol-{n}") >> sf.Synthesize(sf.Model(P.QWEN, name=f"qwen-solve-{n}", prompt=P.SOLVE, params=P.PQ))
    sm = sf.Fanout([plan_rev], name=f"msol-{n}") >> sf.Synthesize(sf.Model(R, name=f"{n}-solve", prompt=P.SOLVE, params=pr))
    return sf.Fanout([sq, sm], name=f"prs-{n}") >> sf.Synthesize(sf.Model(R, name=f"{n}-final", prompt=P.FINAL, params=pr))

out, ids = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
try: sf.connect("openrouter", api_key=key)
except Exception as e: print("connect:", type(e).__name__)
res = json.load(open(out)) if os.path.exists(out) else {}
for route in sys.argv[3:]:
    for kind in ("solo", "pipe"):
        k = f"{route}|{kind}"
        if k in res and "error" not in res[k]: continue
        cand = sf.Model("openrouter/" + route, params={"max_tokens": 64000}) if kind == "solo" else pipe(route)
        try:
            rep = sf.evaluate(cand, benchmark="inspect-frontierscience", cases=ids); c = rep.candidates.only
            res[k] = {"score": c.score, "cost": str(rep.usage.cost_usd),
                      "cases": {str(x.case_id): {"status": x.status, "score": (x.grade.score if x.status == "scored" else None),
                                                 "final": (x.output or "")[-400:]} for x in c.cases}}
        except Exception as e:
            res[k] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
        json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
        r = res[k]; print(k, r.get("score"), r.get("cost"), r.get("error", ""), flush=True)
