"""Приёмщик как классификатор: Qwen4 судит готовые ответы Ember (олимпиадные, прогон 32k), ключи известны.
usage: acceptor.py <out.json>   Плечи: answer (условие + решение), trace (+ сводка рассуждений и число токенов рассуждения).
Идёт мимо движка ScreamingFace, прямо в OpenRouter (тот же маршрут, что будет в рецепте).
"""
import json, os, re, sys, sqlite3, urllib.request, concurrent.futures as cf
ROOT = os.path.expanduser("~/frontierscience-pilot")
KEY = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
MODEL = "qwen/qwen4-35b-a3b"
BASE = ("You are an acceptance checker. Another model, which we are testing, solved the problem below. On problems of this kind "
        "it is right about 4 times out of 5. You do not have the reference answer. Decide whether its FINAL ANSWER is correct.\n"
        "Work: (1) re-derive or spot-check the decisive step yourself, do not just reread theirs; (2) check the final answer "
        "against the statement: what exactly is asked, units, limiting cases, signs, numeric factors.\n")
TRACE = ("You are also given the solver's own reasoning summary and how many reasoning tokens it spent "
         "(typical for this solver: about 6,000; it is cut off at 32,000).\n")
OUT = ('Finish with ONE JSON object on the last line, nothing after it:\n'
       '{"verdict":"correct"|"wrong","confidence":0-100,"first_wrong_step":"short, or empty","difficulty":1-5,'
       '"hypotheses":<int>,"mode":"direct"|"searched"|"chose_among_several","retry_success_chance":0-100}\n'
       "difficulty: how hard the problem was for the solver, judged from its work. hypotheses: how many distinct candidate "
       "approaches or candidate answers the solver considered. mode: direct = one route, no hesitation; searched = it struggled "
       "to find any route; chose_among_several = it had several candidate routes or answers and picked one. "
       "retry_success_chance: chance that the same solver gets it right on an independent new attempt.")

def call(prompt):
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}], "max_tokens": 24000}).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=body,
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    for _ in range(3):
        try:
            j = json.load(urllib.request.urlopen(req, timeout=300)); ch = j["choices"][0]
            return (ch["message"].get("content") or ""), ch.get("finish_reason"), (j.get("usage") or {})
        except Exception as e: err = str(e)[:200]
    return "", "error:" + err, {}

def parse(t):
    m = re.findall(r"\{[^{}]*\"verdict\"[^{}]*\}", t, flags=re.S)
    try: return json.loads(m[-1]) if m else None
    except Exception: return None

db = sqlite3.connect(ROOT + "/data/aigateway.sqlite3")
cache = {}
for (rj,) in db.execute("select response_json from request_cache_entries where model='openrouter/meta/muse-ember' and created_at<'2026-12-14 00:40'"):
    j = json.loads(rj); m = j["choices"][0]["message"]; u = j.get("usage") or {}
    cache[(m.get("content") or "")[:200]] = (m.get("reasoning_content") or "", ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0)
T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
items = []
for x in json.load(open(ROOT + "/out-ember-fs-all.json"))["cases"]:
    meta = json.load(open(f"{T}{x['case_id']}.json"))["metadata"]
    if x["status"] != "scored" or meta["format"] != "olympic": continue
    rs, rt = cache.get((x["output"] or "")[:200], ("", 0))
    items.append({"id": int(x["case_id"]), "subj": meta["subject"], "truth": x["grade"]["score"], "q": x["input"], "a": x["output"], "rs": rs, "rt": rt})

NEUTRAL = BASE.replace(" On problems of this kind it is right about 4 times out of 5.", "")
SUSPECT = NEUTRAL.replace("Decide whether its FINAL ANSWER is correct.", "We suspect its FINAL ANSWER is wrong. Find the error; if after an honest recomputation there is none, say so.")
HEAD = {"answer": BASE, "trace": BASE, "neutral": NEUTRAL, "suspect": SUSPECT}
ARMS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["answer", "trace"]
def job(it, arm):
    p = HEAD[arm] + (TRACE if arm == "trace" else "") + OUT + "\n\n=== PROBLEM ===\n" + it["q"] + "\n\n=== SOLVER'S SOLUTION ===\n" + it["a"]
    if arm == "trace": p += f"\n\n=== SOLVER'S REASONING SUMMARY (reasoning tokens spent: {it['rt']}) ===\n" + (it["rs"] or "(not available)")
    txt, fr, u = call(p)
    return {"id": it["id"], "arm": arm, "subj": it["subj"], "truth": it["truth"], "rt": it["rt"], "finish": fr, "v": parse(txt),
            "cost": u.get("cost"), "out_tok": u.get("completion_tokens"), "tail": txt[-600:]}

res = []
with cf.ThreadPoolExecutor(8) as ex:
    for r in ex.map(lambda a: job(*a), [(it, arm) for it in items for arm in ARMS]): res.append(r)
json.dump(res, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
for arm in ARMS:
    rr = [r for r in res if r["arm"] == arm]; ok = [r for r in rr if r["v"]]
    bad = [r for r in ok if r["truth"] == 0]; good = [r for r in ok if r["truth"] == 1]
    print(arm, "ответов", len(rr), "разобрано", len(ok), "| неверных поймано", sum(r["v"]["verdict"] == "wrong" for r in bad), "из", len(bad),
          "| верных забраковано", sum(r["v"]["verdict"] == "wrong" for r in good), "из", len(good), "| $", round(sum((r["cost"] or 0) for r in rr), 3))
