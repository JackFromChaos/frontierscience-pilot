"""Два зонда для внешнего разбора 14.12 (прямо в OpenRouter, мимо движка):
 judge  — повтор судьи на тех же ответах Ember 64k: тот же шаблон inspect_evals, gpt-5.4, max_tokens 4096, температура не задана; 2 повтора.
 losses — раскладка потерянных баллов Ember 64k на исследовательских по вердиктам судьи (классификатор gpt-6-luna читает рубрику и объяснение судьи).
usage: pack_probes.py judge|losses <out.json>
"""
import json, os, re, sys, glob, sqlite3, random, importlib.util, urllib.request, concurrent.futures as cf
ROOT = os.path.expanduser("~/frontierscience-pilot")
KEY = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
src = open(ROOT + "/src/apps/screamingface-engine/.venv/lib/python3.13/site-packages/inspect_evals/frontierscience/frontierscience.py").read()
OL = re.search(r'OLYMPIC_GRADING_TEMPLATE = """\n(.*?)\n""".strip\(\)', src, re.S).group(1)
RS = re.search(r'RESEARCH_GRADING_TEMPLATE = """\n(.*?)\n""".strip\(\)', src, re.S).group(1)
T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
tg = {int(os.path.basename(f)[:-5]): json.load(open(f)) for f in glob.glob(T + "*.json")}
d = json.load(open(ROOT + "/pool-meta_muse-ember.json")); c = sqlite3.connect(re.search(r"path='([^']+)'", d["cases"]).group(1))
cases = {}
for _, cid, body in c.execute("select position,id,body from cases"):
    b = json.loads(body)
    if b.get("status") == "scored":
        ev = b["grade"]["checks"][0]["evidence"][0]
        cases[int(b["case_id"])] = {"q": b["input"], "a": b["output"], "score": b["grade"]["score"], "expl": ev.get("explanation") or "",
                                    "jin": ((ev.get("accounting") or {}).get("usage") or {}).get("input_tokens")}
def call(model, prompt, max_tokens, **extra):
    body = dict({"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens}, **extra)
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    err = ""
    for _ in range(3):
        try:
            j = json.load(urllib.request.urlopen(req, timeout=300)); ch = j["choices"][0]
            return (ch["message"].get("content") or ""), ch.get("finish_reason"), (j.get("usage") or {})
        except Exception as e: err = str(e)[:200]
    return "", "error:" + err, {}
mode, out = sys.argv[1], sys.argv[2]
rnd = random.Random(1412)
if mode == "judge":
    ol = [i for i in cases if tg[i]["metadata"]["format"] == "olympic"]; rs = [i for i in cases if tg[i]["metadata"]["format"] == "research"]
    good = [i for i in ol if cases[i]["score"] == 1]; bad = [i for i in ol if cases[i]["score"] == 0]
    pick = rnd.sample(good, 16) + rnd.sample(bad, min(16, len(bad))) + rnd.sample(rs, 14)
    def job(a):
        i, rep = a; x = cases[i]; f = tg[i]["metadata"]["format"]
        if f == "olympic": p = OL.format(question=x["q"], criterion=tg[i]["target"], answer=x["a"])
        else: p = RS.format(problem=x["q"], rubric=tg[i]["target"], answer=x["a"])
        txt, fr, u = call("openai/gpt-5.4", p, 4096)
        if f == "olympic":
            m = re.findall(r"GRADE\s*:\s*([CI])", txt); s = None if not m else (1.0 if m[-1] == "C" else 0.0)
        else:
            m = re.findall(r"VERDICT:\s*\*{0,2}(\d+\.?\d*)", txt); s = None if not m else max(0.0, min(10.0, float(m[-1]))) / 10
        return {"id": i, "fmt": f, "rep": rep, "engine_score": x["score"], "score": s, "in_tok": u.get("prompt_tokens"), "engine_in_tok": x["jin"],
                "out_tok": u.get("completion_tokens"), "cost": u.get("cost"), "finish": fr}
    with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(job, [(i, r) for i in pick for r in (1, 2)]))
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    for f in ("olympic", "research"):
        R = [r for r in res if r["fmt"] == f and r["score"] is not None]; by = {}
        for r in R: by.setdefault(r["id"], []).append(r)
        pairs = [v for v in by.values() if len(v) == 2]
        print(f, "ответов", len(by), "пар", len(pairs), "| вход в токенах совпал с движком у", sum(r["in_tok"] == r["engine_in_tok"] for r in R), "из", len(R),
              "| повтор≠повтор:", sum(a["score"] != b["score"] for a, b in pairs), "| повтор≠движок (вызовов):", sum(abs(r["score"] - r["engine_score"]) > 1e-9 for r in R),
              "| средн |повтор1-повтор2|", round(sum(abs(a["score"] - b["score"]) for a, b in pairs) / max(1, len(pairs)), 4),
              "| средн |повтор-движок|", round(sum(abs(r["score"] - r["engine_score"]) for r in R) / max(1, len(R)), 4), "| $", round(sum(r["cost"] or 0 for r in R), 3))
else:
    PROMPT = ("Below are a grading rubric and a grader's item-by-item explanation of how an answer was graded against it. "
              "For every rubric line where the answer LOST points, output one record. Do not grade anything yourself; only read the grader's explanation.\n"
              "reason is exactly one of:\n"
              '  "not_mentioned" - the answer did not address this point at all, or addressed a different topic;\n'
              '  "wrong_claim" - the answer addressed it but stated something the grader calls incorrect, contradictory to the rubric, or a different value, mechanism, identity or premise;\n'
              '  "not_specific" - the answer addressed it in the right direction but too vaguely, partially, or without the specific quantity, name, data or justification the rubric demands;\n'
              '  "other" - anything else (format, arithmetic of the grader, unclear).\n'
              "Also report whether the grader took points away for EXTRA or irrelevant content (not required by the rubric).\n"
              'Output ONE JSON object, nothing else: {"lost":[{"item":"short label","max":<points>,"awarded":<points>,"reason":"..."}],'
              '"total_awarded":<points>,"penalty_for_extra":true|false,"penalty_note":"short or empty"}\n\n')
    rs = [i for i in cases if tg[i]["metadata"]["format"] == "research"]
    def job(i):
        x = cases[i]
        txt, fr, u = call("openai/gpt-6-luna", PROMPT + "=== RUBRIC ===\n" + tg[i]["target"] + "\n\n=== GRADER'S EXPLANATION ===\n" + x["expl"], 6000)
        m = re.search(r"\{.*\}", txt, re.S); v = None
        try: v = json.loads(m.group(0)) if m else None
        except Exception: pass
        return {"id": i, "subj": tg[i]["metadata"]["subject"], "score": x["score"], "v": v, "finish": fr, "cost": u.get("cost")}
    with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(job, rs))
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    ok = [r for r in res if r["v"]]; tot = {}
    for r in ok:
        for l in r["v"].get("lost") or []:
            try: tot[l.get("reason")] = tot.get(l.get("reason"), 0) + float(l.get("max") or 0) - float(l.get("awarded") or 0)
            except Exception: pass
    lost_true = sum(10 * (1 - r["score"]) for r in ok)
    print("разобрано", len(ok), "из", len(res), "| потеряно по судье", round(lost_true, 1), "| разложено", round(sum(tot.values()), 1), {k: round(v, 1) for k, v in tot.items()},
          "| штраф за лишнее у", sum(bool(r["v"].get("penalty_for_extra")) for r in ok), "| $", round(sum(r["cost"] or 0 for r in res), 3))
