"""Схема Дениса 14.12: Qwen план → Ember ревью плана → Qwen и Ember решают по плану → Ember сводит.
3 вызова Ember, 2 вызова Qwen на задачу. usage: plan_review_solve.py <out.json> <case_id,...|olympic-physics>
Пример в промпте — классическая задача (бусина на вращающемся обруче), решение написано в чате 14.12, в тесте её нет.
"""
import json, os, re, sys, glob
os.environ.setdefault("DO_NOT_TRACK", "1")
import screamingface as sf

ROOT = os.path.expanduser("~/frontierscience-pilot")
QWEN, EMBER = "openrouter/qwen/qwen4-35b-a3b", "openrouter/meta/muse-ember"
PQ, PE = {"max_tokens": 60000}, {"max_tokens": 64000}

EXAMPLE = r"""WORKED EXAMPLE (a different problem, shown only for the shape of the work)
Problem: A bead of mass m slides without friction on a hoop of radius R rotating about its vertical diameter at constant angular velocity w, with w^2 > g/R. Find the frequency of small oscillations about the stable equilibrium.
Plan:
1. Frame and coordinate: rotating frame, angle th from the lowest point; one degree of freedom.
2. Governing principle: effective potential U(th) = -m g R cos(th) - (1/2) m w^2 R^2 sin^2(th); kinetic term (1/2) m R^2 th'^2.
3. Steps: U'(th)=0 gives equilibria; pick the one with U''>0; frequency^2 = U''(th0)/(m R^2).
4. Where sign or factor errors hide: sign of the centrifugal term; the factor from d/dth of sin^2; evaluating U'' at th0, not at 0.
5. Checks the answer must pass: units of 1/s; frequency -> 0 at w^2 = g/R (bifurcation); frequency -> w as w -> infinity.
Solution following the plan: U' = m g R sin(th) - m w^2 R^2 sin(th) cos(th) = 0 gives cos(th0) = g/(w^2 R). U''(th0) = m w^2 R^2 sin^2(th0) > 0. Frequency^2 = w^2 sin^2(th0) = w^2 (1 - g^2/(w^4 R^2)). Checks: zero at w^2 = g/R, tends to w for large w, units 1/s.
FINAL ANSWER: sqrt(w^4 R^2 - g^2) / (w R)
END OF EXAMPLE"""

PLAN = ("Do NOT solve the problem. Write a solution plan for it, in the five numbered parts shown in the example: "
        "frame and variables; governing principles; ordered steps; where sign or factor errors hide in THIS problem; "
        "checks the final answer must pass (units, limiting cases, symmetry). Name the exact form the final answer must take. "
        "Be specific to this problem, no generic advice.\n\n" + EXAMPLE)
PLAN_REVIEW = ("The outputs contain a solution plan written by another model that we are testing; we are not sure it is "
               "capable enough for problems of this level. Check the plan against the problem statement: wrong or missing "
               "principles, wrong frame, missed conditions of the statement, missing checks. Then output the corrected plan in "
               "full, in the same five numbered parts, ready to be followed. Do NOT solve the problem; output only the plan.\n\n" + EXAMPLE)
SOLVE = ("The outputs contain a reviewed solution plan for the problem. Solve the problem following the plan step by step. "
         "If a step of the plan is wrong, say so in one line and do it correctly. Before the final line, run every check the "
         "plan lists and state the result of each. Follow every formatting instruction of the problem statement; finish with "
         "the final answer line exactly in the form the statement asks for.\n\n" + EXAMPLE)
FINAL = ("The outputs contain two solutions of the problem written by two different models that we are testing. Compare them "
         "step by step. Where they disagree, recompute the disputed step yourself from first principles and say which is right. "
         "Where they agree, still verify the final expression: signs, numeric factors, units, limiting cases. Then write the "
         "final solution. Follow every formatting instruction of the problem statement and finish with the final answer line "
         "exactly in the form the statement asks for (one answer only).")

plan = sf.Model(QWEN, name="qwen-plan", prompt=PLAN, params=PQ)
plan_rev = sf.Fanout([plan], name="plan-reviewed") >> sf.Synthesize(sf.Model(EMBER, name="ember-planrev", prompt=PLAN_REVIEW, params=PE))
sol_q = sf.Fanout([plan_rev], name="qwen-solution") >> sf.Synthesize(sf.Model(QWEN, name="qwen-solve", prompt=SOLVE, params=PQ))
sol_e = sf.Fanout([plan_rev], name="ember-solution") >> sf.Synthesize(sf.Model(EMBER, name="ember-solve", prompt=SOLVE, params=PE))
final = sf.Fanout([sol_q, sol_e], name="prs-v1") >> sf.Synthesize(sf.Model(EMBER, name="ember-final", prompt=FINAL, params=PE))

if __name__ == "__main__":
    out, sel = sys.argv[1], sys.argv[2]
    T = ROOT + "/data/benchmark-assets/inspect-frontierscience/targets/"
    if sel == "olympic-physics":
        ids = sorted(int(os.path.basename(f)[:-5]) for f in glob.glob(T + "*.json")
                     if (m := json.load(open(f))["metadata"])["format"] == "olympic" and m["subject"] == "physics")
    else:
        ids = [int(x) for x in sel.split(",")]
    sf.configure(engine_url="http://127.0.0.1:9108", scoreboard_url="http://127.0.0.1:9106")
    key = re.search(r"^\$openrouter_api_key:\s*(\S+)", open(os.path.expanduser("~/.runz/config.md")).read(), re.M).group(1)
    try: sf.connect("openrouter", api_key=key)
    except Exception as e: print("connect:", type(e).__name__)
    rep = sf.evaluate(final, benchmark="inspect-frontierscience", cases=ids)
    c = rep.candidates.only
    def dump(o, d=0):
        import dataclasses
        if d > 7: return str(o)[:200]
        if dataclasses.is_dataclass(o) and not isinstance(o, type): return {f.name: dump(getattr(o, f.name), d + 1) for f in dataclasses.fields(o)}
        if isinstance(o, (list, tuple)): return [dump(x, d + 1) for x in o]
        if isinstance(o, dict): return {str(k): dump(v, d + 1) for k, v in o.items()}
        return o if isinstance(o, (str, int, float, bool)) or o is None else str(o)
    json.dump({"recipe": "prs-v1", "ids": ids, "score": c.score, "cost": str(rep.usage.cost_usd), "usage": str(rep.usage),
               "url4": str(c.url4), "cases": [dump(x) for x in c.cases]}, open(out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"n": len(ids), "score": c.score, "cost": str(rep.usage.cost_usd), "usage": str(rep.usage)}))
