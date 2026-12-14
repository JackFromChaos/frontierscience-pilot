"""Прогон одного кандидата на локальном движке ScreamingFace, с параметрами модели, без кэша и с захватом.
usage: run2.py <out.json> <route> <limit|all|id,id,...> [param=value ...] [--fresh] [--capture]
  param=value — параметры модели (max_tokens=64000 reasoning.effort=low seed=3); --fresh — use_cache=False; --capture — capture=True.
"""
import json, os, re, sys
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf
out, route, limit = sys.argv[1:4]
flags = [a for a in sys.argv[4:] if a.startswith("--")]
params = dict(a.split("=", 1) for a in sys.argv[4:] if not a.startswith("--"))
params = {k: (int(v) if v.isdigit() else v) for k, v in params.items()}
params.setdefault("max_tokens", 64000)
sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
try: sf.connect("openrouter", api_key=key)
except Exception as e: print("connect:", type(e).__name__)
kw = {}
if limit != "all": kw = {"cases": [int(x) for x in limit.split(",")]} if "," in limit else {"limit": int(limit)}
if "--fresh" in flags: kw["use_cache"] = False
if "--capture" in flags: kw["capture"] = True
report = sf.evaluate(sf.Model(route, params=params), benchmark="inspect-frontierscience", **kw)
c = report.candidates.only
res = {"route": route, "params": params, "flags": flags, "limit": limit, "score": c.score, "coverage": getattr(c, "coverage", None),
       "cost": str(report.usage.cost_usd), "usage": str(report.usage), "cases": str(c.cases), "url4": str(getattr(c, "url4", ""))[:6000],
       "extra": {a: str(getattr(c, a))[:300] for a in dir(c) if any(s in a for s in ("pinned", "capture", "seed", "frozen")) and not a.startswith("_")},
       "report_extra": {a: str(getattr(report, a))[:300] for a in dir(report) if any(s in a for s in ("pinned", "capture", "frozen", "run_id")) and not a.startswith("_")}}
json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: res[k] for k in ("route", "params", "flags", "score", "coverage", "cost", "extra", "report_extra")}, ensure_ascii=False))
