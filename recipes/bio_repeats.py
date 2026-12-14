"""Шум прогонов на 10 олимпиадных задачах биологии (запрос внешнего ревьюера 14.12): Ember, Qwen4, DeepSeek в лоб, по 5 повторов (seed 11..15).
usage: bio_repeats.py <out.json>
"""
import json, os, re, sys, glob
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf
ROOT = os.path.expanduser("~/frontierscience-pilot")
T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
ids = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(T + "*.json") if (m := json.load(open(f))["metadata"])["format"] == "olympic" and m["subject"] == "biology")
out = sys.argv[1]
sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
try: sf.connect("openrouter", api_key=key)
except Exception as e: print("connect:", type(e).__name__)
res = json.load(open(out)) if os.path.exists(out) else {}
for route in ("meta/muse-ember", "qwen/qwen4-35b-a3b", "deepseek/deepseek-v4.1-flash"):
    for seed in (11, 12, 13, 14, 15):
        k = f"{route.split('/')[-1]}|{seed}"
        if k in res and "error" not in res[k]: continue
        try:
            rep = sf.evaluate(sf.Model("openrouter/" + route, params={"max_tokens": 64000, "seed": seed}), benchmark="inspect-frontierscience", cases=ids); c = rep.candidates.only
            res[k] = {"score": c.score, "cost": str(rep.usage.cost_usd), "cases": {str(x.case_id): (x.grade.score if x.status == "scored" else None) for x in c.cases}}
        except Exception as e:
            res[k] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
        json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
        print(k, res[k].get("score"), res[k].get("cost"), res[k].get("cases", ""), res[k].get("error", ""), flush=True)
