"""Прогон одного кандидата на локальном движке ScreamingFace.
usage: run.py <benchmark> <limit|all> <out.json> <route> [max_tokens]
Полные данные по кейсам (ответ, вердикт судьи, цена) SDK кладёт в result.sqlite3 — путь в out.json.
"""
import json, os, re, sys

os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf

bench, limit, out, route = sys.argv[1:5]
max_tokens = int(sys.argv[5]) if len(sys.argv) > 5 else 64000

sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
cfg = open(os.path.expanduser("~/.runz/config.md")).read()
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", cfg, re.M).group(1)
try:
    sf.connect("openrouter", api_key=key)
except Exception as e:
    print("connect:", type(e).__name__, str(e)[:200])

cand = sf.Model(route, params={"max_tokens": max_tokens})
kw = {} if limit == "all" else {"limit": int(limit)}
report = sf.evaluate(cand, benchmark=bench, **kw)
c = report.candidates.only
res = {"route": route, "max_tokens": max_tokens, "limit": limit, "score": c.score,
       "coverage": getattr(c, "coverage", None), "cost": str(report.usage.cost_usd),
       "usage": str(report.usage), "failures": len(getattr(c, "failures", ()) or ()),
       "cases": str(c.cases), "url4": str(getattr(c, "url4", ""))[:4000]}
json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: res[k] for k in ("route", "limit", "score", "coverage", "cost", "failures")}))
