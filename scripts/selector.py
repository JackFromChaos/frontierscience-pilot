"""Выбор из готовых ответов пула: селектор видит условие и ответы 4 моделей (Ember 64k, DeepSeek, Qwen4, Luna) без имён,
в случайном порядке, и выбирает один. Счёт = уже выставленная судьёй доски оценка выбранного ответа (судью не гоняем).
usage: selector.py <out.json> [плечи через запятую: ember-low,deepseek]
Вызов только на задачах, где оценки ответов расходятся (иначе выбор не влияет на счёт). Мимо движка, прямо в OpenRouter.
"""
import json, os, re, sys, glob, random, sqlite3, urllib.request, concurrent.futures as cf
ROOT = os.path.expanduser("~/frontierscience-pilot")
KEY = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
POOL = {"ember": "pool-meta_muse-ember.json", "deepseek": "pool-deepseek_deepseek-v4.1-flash.json",
        "qwen": "pool-qwen_qwen4-35b-a3b.json", "luna": "pool-openai_gpt-6-luna.json"}
ARMS = {"ember-low": {"model": "meta/muse-ember", "reasoning": {"effort": "low"}},
        "deepseek": {"model": "deepseek/deepseek-v4.1-flash"}}
HEAD = {"olympic": ("Several models that we are testing solved the same problem independently. Their solutions are below, unlabeled. "
                    "Some of them are wrong; possibly all. You do not have the reference answer.\n"
                    "Pick the ONE solution whose FINAL ANSWER is most likely correct. Do not go by majority or by how confident "
                    "a solution sounds: where the final answers differ, re-derive the decisive step yourself and check what exactly "
                    "the statement asks, units, signs, numeric factors, limiting cases.\n"),
        "research": ("Several models that we are testing answered the same research question independently. Their answers are "
                     "below, unlabeled. You do not have the reference.\n"
                     "Pick the ONE answer that a domain expert would grade highest: it covers every part of the question, states "
                     "the specific conclusions, data and mechanisms asked for, and does not contain wrong claims. Length alone is "
                     "not a merit.\n")}
OUT = 'Finish with ONE JSON object on the last line, nothing after it: {"pick":"<letter>","confidence":0-100,"why":"one short sentence"}'

def call(arm, prompt):
    body = dict(ARMS[arm], messages=[{"role": "user", "content": prompt}], max_tokens=32000)
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    err = ""
    for _ in range(3):
        try:
            j = json.load(urllib.request.urlopen(req, timeout=600)); ch = j["choices"][0]
            return (ch["message"].get("content") or ""), ch.get("finish_reason"), (j.get("usage") or {})
        except Exception as e: err = str(e)[:200]
    return "", "error:" + err, {}

T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
meta = {int(os.path.basename(f)[:-5]): json.load(open(f))["metadata"] for f in glob.glob(T + "*.json")}
ans = {}; q = {}
for name, p in POOL.items():
    d = json.load(open(f"{ROOT}/{p}")); c = sqlite3.connect(re.search(r"path='([^']+)'", d["cases"]).group(1))
    for _, cid, body in c.execute("select position,id,body from cases"):
        b = json.loads(body); i = int(b.get("case_id", cid)); q[i] = b["input"]
        if b.get("status") == "scored" and b.get("output"): ans.setdefault(i, {})[name] = (b["output"], b["grade"]["score"])
rnd = random.Random(20261214)
items = []
for i in sorted(meta):
    opts = list(ans.get(i, {}).items()); rnd.shuffle(opts)
    items.append({"id": i, "fmt": meta[i]["format"], "subj": meta[i]["subject"], "opts": [(n, s) for n, (_, s) in opts],
                  "texts": [t for _, (t, _) in opts], "need": len({s for _, (_, s) in opts}) > 1})

def job(it, arm):
    L = "ABCDEFGH"
    p = HEAD[it["fmt"]] + OUT + "\n\n=== PROBLEM ===\n" + q[it["id"]]
    for k, t in enumerate(it["texts"]): p += f"\n\n=== SOLUTION {L[k]} ===\n{t}"
    txt, fr, u = call(arm, p)
    m = re.findall(r"\{[^{}]*\"pick\"[^{}]*\}", txt, flags=re.S); v = None
    try: v = json.loads(m[-1]) if m else None
    except Exception: pass
    k = L.find(str((v or {}).get("pick", "")).strip()[:1].upper()) if v else -1
    pick = it["opts"][k] if 0 <= k < len(it["opts"]) else None
    return {"id": it["id"], "arm": arm, "fmt": it["fmt"], "subj": it["subj"], "opts": it["opts"], "pick": pick, "v": v, "finish": fr,
            "cost": u.get("cost"), "out_tok": u.get("completion_tokens"), "in_tok": u.get("prompt_tokens"), "tail": txt[-400:]}

arms = sys.argv[2].split(",") if len(sys.argv) > 2 else list(ARMS)
res = []
with cf.ThreadPoolExecutor(8) as ex:
    for r in ex.map(lambda a: job(*a), [(it, arm) for it in items if it["need"] for arm in arms]): res.append(r)
json.dump({"items": [{k: v for k, v in it.items() if k != "texts"} for it in items], "calls": res}, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
sc = lambda it, n: dict(it["opts"]).get(n, 0.0)
for arm in arms:
    by = {r["id"]: r for r in res if r["arm"] == arm}; tot = {"all": [], "olympic": [], "research": []}; fb = 0
    for it in items:
        if not it["opts"]: s = 0.0
        elif not it["need"]: s = it["opts"][0][1]
        else:
            r = by[it["id"]]
            if r["pick"]: s = r["pick"][1]
            else: s = sc(it, "ember"); fb += 1
        tot["all"].append(s); tot[it["fmt"]].append(s)
    picks = [r["pick"][0] for r in by.values() if r["pick"]]
    print(arm, {k: round(sum(v) / len(v), 4) for k, v in tot.items()}, "| вызовов", len(by), "без выбора (взят Ember)", fb,
          "| $", round(sum((r["cost"] or 0) for r in by.values()), 3), "| кого выбирал", {n: picks.count(n) for n in POOL})
for label, f in (("ember", lambda it: sc(it, "ember")), ("oracle", lambda it: max([s for _, s in it["opts"]] or [0.0])),
                 ("random", lambda it: sum(s for _, s in it["opts"]) / max(1, len(it["opts"])))):
    print(label, {k: round(sum(f(it) for it in items if k == "all" or it["fmt"] == k) / sum(1 for it in items if k == "all" or it["fmt"] == k), 4) for k in ("all", "olympic", "research")})
