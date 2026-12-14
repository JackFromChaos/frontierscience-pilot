"""Перенос сигнала приёмщика (запрос внешних ревьюеров 14.12): тот же промпт suspect без изменений на готовых олимпиадных
ответах Ember 64k; приёмщики — Qwen4 и DeepSeek (зеркальная гипотеза). Пороги 70 и 85 зафиксированы заранее.
Плюс сверка: совпадают ли итоговые ответы пар моделей (судит Luna по хвостам ответов) — нужен ли приёмщик вообще.
usage: acceptor3.py <out.json>
"""
import json, os, re, sys, glob, sqlite3, urllib.request, concurrent.futures as cf
ROOT = os.path.expanduser("~/frontierscience-pilot")
exec(open(ROOT + "/scripts/acceptor.py").read().split("def call")[0])  # KEY, BASE, OUT — те же константы
NEUTRAL = BASE.replace(" On problems of this kind it is right about 4 times out of 5.", "")
SUSPECT = NEUTRAL.replace("Decide whether its FINAL ANSWER is correct.", "We suspect its FINAL ANSWER is wrong. Find the error; if after an honest recomputation there is none, say so.")
def call(model, prompt, max_tokens):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens}).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=body, headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    err = ""
    for _ in range(3):
        try:
            j = json.load(urllib.request.urlopen(req, timeout=600)); ch = j["choices"][0]
            return (ch["message"].get("content") or ""), ch.get("finish_reason"), (j.get("usage") or {})
        except Exception as e: err = str(e)[:200]
    return "", "error:" + err, {}
T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
meta = {int(os.path.basename(f)[:-5]): json.load(open(f))["metadata"] for f in glob.glob(T + "*.json")}
def pool(p):
    d = json.load(open(ROOT + "/" + p)); c = sqlite3.connect(re.search(r"path='([^']+)'", d["cases"]).group(1)); r = {}
    for _, cid, body in c.execute("select position,id,body from cases"):
        b = json.loads(body); r[int(b.get("case_id", cid))] = b
    return r
P = {"ember64k": pool("pool-meta_muse-ember.json"), "deepseek": pool("pool-deepseek_deepseek-v4.1-flash.json"), "qwen": pool("pool-qwen_qwen4-35b-a3b.json")}
P["ember32k"] = {int(x["case_id"]): x for x in json.load(open(ROOT + "/out-ember-fs-all.json"))["cases"]}
ol = sorted(i for i in meta if meta[i]["format"] == "olympic")
ok = lambda n, i: P[n].get(i) and P[n][i].get("status") == "scored" and P[n][i].get("output")
ACC = {"qwen": "qwen/qwen4-35b-a3b", "deepseek": "deepseek/deepseek-v4.1-flash"}
def acc(a):
    i, n = a; b = P["ember64k"][i]
    txt, fr, u = call(ACC[n], SUSPECT + OUT + "\n\n=== PROBLEM ===\n" + b["input"] + "\n\n=== SOLVER'S SOLUTION ===\n" + b["output"], 24000)
    m = re.findall(r"\{[^{}]*\"verdict\"[^{}]*\}", txt, flags=re.S); v = None
    try: v = json.loads(m[-1]) if m else None
    except Exception: pass
    return {"kind": "acceptor", "id": i, "subj": meta[i]["subject"], "acceptor": n, "truth": b["grade"]["score"], "v": v, "finish": fr, "cost": u.get("cost"), "out_tok": u.get("completion_tokens")}
EQ = ("Two models solved the same problem. Below are the problem and the END of each solution. Compare only their FINAL ANSWERS. "
      "They are the same if they are equal or equivalent (equivalent algebraic form, same number within rounding, same compound or name). "
      'Reply with ONE JSON object: {"same": true|false, "a": "final answer of A, short", "b": "final answer of B, short"}\n\n')
def eq(a):
    i, x, y = a
    txt, fr, u = call("openai/gpt-6-luna", EQ + "=== PROBLEM ===\n" + P[x][i]["input"] + "\n\n=== END OF SOLUTION A ===\n" + P[x][i]["output"][-1500:] + "\n\n=== END OF SOLUTION B ===\n" + P[y][i]["output"][-1500:], 4000)
    m = re.search(r"\{.*\}", txt, re.S); v = None
    try: v = json.loads(m.group(0)) if m else None
    except Exception: pass
    return {"kind": "equiv", "id": i, "subj": meta[i]["subject"], "a": x, "b": y, "sa": P[x][i]["grade"]["score"], "sb": P[y][i]["grade"]["score"], "same": (v or {}).get("same"), "v": v, "cost": u.get("cost")}
jobs = [(acc, (i, n)) for n in ACC for i in ol if ok("ember64k", i)]
jobs += [(eq, (i, x, y)) for x, y in (("ember32k", "qwen"), ("ember64k", "qwen"), ("ember64k", "deepseek"), ("ember32k", "ember64k")) for i in ol if ok(x, i) and ok(y, i)]
with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(lambda j: j[0](j[1]), jobs))
json.dump(res, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
for n in ACC:
    R = [r for r in res if r["kind"] == "acceptor" and r["acceptor"] == n]; g = [r for r in R if r["v"] and isinstance(r["v"].get("confidence"), (int, float))]
    line = [n, "ответов", len(R), "разобрано", len(g), "$", round(sum(r["cost"] or 0 for r in R), 3)]
    for th in (70, 85):
        f = [r for r in g if r["v"]["confidence"] < th]; line += [f"<{th}: помечено", len(f), "неверных", sum(r["truth"] == 0 for r in f), "из", sum(r["truth"] == 0 for r in g)]
    print(*line)
for x, y in (("ember32k", "qwen"), ("ember64k", "qwen"), ("ember64k", "deepseek"), ("ember32k", "ember64k")):
    R = [r for r in res if r["kind"] == "equiv" and r["a"] == x and r["b"] == y and r["same"] is not None]
    d = [r for r in R if not r["same"]]
    print(x, "vs", y, "пар", len(R), "ответы разные", len(d), "| при разных: прав A", sum(r["sa"] == 1 and r["sb"] != 1 for r in d), "прав B", sum(r["sb"] == 1 and r["sa"] != 1 for r in d),
          "оба неверны", sum(r["sa"] != 1 and r["sb"] != 1 for r in d), "оба верны по судье", sum(r["sa"] == 1 and r["sb"] == 1 for r in d),
          "| при одинаковых: оба верны", sum(r["sa"] == 1 and r["sb"] == 1 for r in R if r["same"]), "оба неверны", sum(r["sa"] != 1 and r["sb"] != 1 for r in R if r["same"]), "судья разошёлся", sum(r["sa"] != r["sb"] for r in R if r["same"]))
