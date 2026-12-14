"""Сбор пунктов с пула на исследовательских задачах (идея Дениса «сбор с пула → сводка»), 14.12.
usage: merge.py <out.json>   60 исследовательских задач FrontierScience. Плечи:
  merge4     — Ember, DeepSeek, Qwen4, Luna отвечают вслепую (как в пуле, те же параметры — ответы должны прийти из кэша шлюза);
               Ember low сводит в один ответ, покрывая все части вопроса. quorum=2: оборвавшаяся ветка задачу не роняет.
  self-merge — контроль: один Ember отвечает, Ember low переписывает его ответ тем же промптом (что даёт сам промпт без пула).
  cover-solo — Ember в лоб с промптом «разбери вопрос на части и ответь на каждую» (промпт под формат, без второго вызова).
База: Ember 64k в лоб на этих 60 — 0,476; потолок выбора из четырёх — 0,528; селектор — 0,436.
Промпты написаны без взгляда в рубрики задач.
"""
import json, os, re, sys, glob
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf
ROOT = os.path.expanduser("~/frontierscience-pilot")
P64 = {"max_tokens": 64000}
EMBER = "openrouter/meta/muse-ember"
MERGE = ("The outputs contain answers to the research question above, written independently by models that we are testing. "
         "Write the single best answer to the question.\n"
         "1. Split the question into its parts: every sub-question, every item it asks to explain, predict, compute or justify.\n"
         "2. For each part state the specific conclusion, the data or quantities behind it, and the mechanism or derivation. "
         "Take from the given answers every correct and specific point, also the points that only one answer makes.\n"
         "3. Where the answers contradict each other, decide by your own reasoning and keep one position. Drop claims you judge "
         "wrong or unsupported. Vague statements are replaced by specific ones or dropped.\n"
         "Do not mention the models or that there were several answers. Follow every formatting instruction of the question.")
COVER = ("Answer the research question accurately and completely. First split it into its parts: every sub-question, every item "
         "it asks to explain, predict, compute or justify. Then answer each part in turn: the specific conclusion, the data or "
         "quantities behind it, and the mechanism or derivation. Be specific; no generic statements. Follow every instruction "
         "and formatting constraint in the request.")
def m(route, name, **kw): return sf.Model(route, name=name, params=P64, **kw)
def ms(seed): return sf.Model(EMBER, name=f"ember-s{seed}", params={"max_tokens": 64000, "seed": seed}, optional=True)
def low(name, prompt): return sf.Model(EMBER, name=name, prompt=prompt, params={"max_tokens": 64000, "reasoning.effort": "low"})
arms = {
    "merge4": lambda: sf.Fanout([m(EMBER, "ember"), m("openrouter/deepseek/deepseek-v4.1-flash", "deepseek"),
                                 m("openrouter/qwen/qwen4-35b-a3b", "qwen"), m("openrouter/openai/gpt-6-luna", "luna")],
                                quorum=2, name="pool4") >> sf.Synthesize(low("ember-low-merge", MERGE)),
    # merge4 14.12 10:04 потерял 19 задач: quorum=2 не спас, обрыв ветки ронял задачу. Ветки кроме Ember — optional.
    "merge4-opt": lambda: sf.Fanout([m(EMBER, "ember"), m("openrouter/deepseek/deepseek-v4.1-flash", "deepseek", optional=True),
                                     m("openrouter/qwen/qwen4-35b-a3b", "qwen", optional=True), m("openrouter/openai/gpt-6-luna", "luna", optional=True)],
                                    quorum=1, name="pool4") >> sf.Synthesize(low("ember-low-merge", MERGE)),
    # контроль ревьюеров: четыре выборки одного Ember (первая — из кэша пула, три с разным seed) и та же сборка
    "ember4-merge": lambda: sf.Fanout([m(EMBER, "ember"), ms(1), ms(2), ms(3)], quorum=1, name="ember4") >> sf.Synthesize(low("ember-low-merge", MERGE)),
    "self-merge": lambda: sf.Fanout([m(EMBER, "ember")], name="pool1") >> sf.Synthesize(low("ember-low-rewrite", MERGE)),
    "cover-solo": lambda: sf.Model(EMBER, name="ember-cover", prompt=COVER, params=P64),
}
T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
ids = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(T + "*.json") if json.load(open(f))["metadata"]["format"] == "research")
out = sys.argv[1]
only = sys.argv[2].split(",") if len(sys.argv) > 2 else list(arms)
sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
try: sf.connect("openrouter", api_key=key)
except Exception as e: print("connect:", type(e).__name__)
res = json.load(open(out)) if os.path.exists(out) else {}
for k in only:
    if k in res and "error" not in res[k]: continue
    try:
        rep = sf.evaluate(arms[k](), benchmark="inspect-frontierscience", cases=ids); c = rep.candidates.only
        res[k] = {"score": c.score, "cost": str(rep.usage.cost_usd), "usage": str(rep.usage),
                  "cases": {str(x.case_id): {"status": x.status, "score": (x.grade.score if x.status == "scored" else None),
                                             "fail": [getattr(f, "code", str(f)) for f in (getattr(x, "failures", None) or [])]} for x in c.cases}}
    except Exception as e:
        res[k] = {"error": f"{type(e).__name__}: {str(e)[:400]}"}
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    print(k, res[k].get("score"), res[k].get("cost"), res[k].get("usage", "")[:150], res[k].get("error", ""), flush=True)
