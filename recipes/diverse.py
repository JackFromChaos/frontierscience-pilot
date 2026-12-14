"""Два непохожих решения и сводка (идея Дениса 14.12 02:17).
usage: diverse.py <out.json> <case_id,...>
alt-same: Ember решает; Ember же получает это решение как чужое и обязан решить другим путём; Ember сводит.
duo-<X>:  Ember и X решают вслепую, независимо; Ember сводит.
"""
import json, os, re, sys
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan_review_solve as P

ALT = ("The outputs contain a solution of the problem written by another model that we are testing. Do NOT check it, repair it "
       "or follow it. Solve the problem yourself by a different route: another governing principle, another frame or set of "
       "variables, or another order of derivation. First state in one line how your route differs from theirs. Do not look at "
       "their final answer while you work; if your result ends up different, keep yours. Follow every formatting instruction of "
       "the problem statement and finish with the final answer line exactly in the form the statement asks for.")
E_ = {"max_tokens": 64000}
ember = sf.Model(P.EMBER, name="ember-a", params=E_)
alt = sf.Fanout([ember], name="ember-alt") >> sf.Synthesize(sf.Model(P.EMBER, name="ember-other-route", prompt=ALT, params=E_))
fin = lambda tag: sf.Synthesize(sf.Model(P.EMBER, name=f"ember-final-{tag}", prompt=P.FINAL, params=E_))
arms = {"alt-same": sf.Fanout([ember, alt], name="alt-same") >> fin("alt")}
for r in ("deepseek/deepseek-v4.1-flash", "openai/gpt-6-luna", "qwen/qwen4-35b-a3b", "z-ai/glm-5.3-flash"):
    n = r.split("/")[-1]
    arms[f"duo-{n}"] = sf.Fanout([ember, sf.Model("openrouter/" + r, name=f"{n}-b", params={"max_tokens": 60000})], name=f"duo-{n}") >> fin(n)

out, ids = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
try: sf.connect("openrouter", api_key=key)
except Exception as e: print("connect:", type(e).__name__)
res = json.load(open(out)) if os.path.exists(out) else {}
for k, cand in arms.items():
    if k in res and "error" not in res[k]: continue
    try:
        rep = sf.evaluate(cand, benchmark="inspect-frontierscience", cases=ids); c = rep.candidates.only
        res[k] = {"score": c.score, "cost": str(rep.usage.cost_usd),
                  "cases": {str(x.case_id): {"status": x.status, "score": (x.grade.score if x.status == "scored" else None),
                                             "final": (x.output or "")[-500:]} for x in c.cases}}
    except Exception as e:
        res[k] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    print(k, res[k].get("score"), res[k].get("cost"), res[k].get("error", ""), flush=True)
