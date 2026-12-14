"""Повтор чужой записи доски из её закреплённого кэша ($0, без записи на доску). usage: replay.py <pinned_cache> <out.json>"""
import json, os, re, sys
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf
sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url=os.environ.get("SB","http://127.0.0.1:9106"))
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
try: sf.connect("openrouter", api_key=key)
except Exception as e: print("connect:", type(e).__name__)
try:
    rep = sf.evaluate(pinned_cache=sys.argv[1], record_reproduction=False)
    print(type(rep).__name__, [a for a in dir(rep) if not a.startswith("_")][:30])
    c = getattr(getattr(rep, "candidates", None), "only", None)
    res = {"pinned_cache": sys.argv[1], "repr": str(rep)[:3000], "score": getattr(c, "score", None), "cases": str(getattr(c, "cases", ""))}
except Exception as e:
    res = {"pinned_cache": sys.argv[1], "error": f"{type(e).__name__}: {str(e)[:1500]}"}
json.dump(res, open(sys.argv[2], "w"), ensure_ascii=False, indent=1); print(json.dumps(res, ensure_ascii=False)[:2500])
