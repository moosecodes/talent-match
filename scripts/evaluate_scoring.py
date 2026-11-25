"""Measure how well the scorer behaves, and compare models.

Every model scores the same resumes against the same extracted requirements
(taken from the demo), using the graded prompts unchanged. Three checks:

1. Consistency: the same resume and job scored 3 times. How often is the
   score identical, how far apart are the scores, how often does the
   recommendation change?
2. Hard requirements: candidates who fail a stated must-have should not be
   recommended (Yes / Strong Yes):
   - junior AI candidates (2 years or less) vs. "3+ years of deep learning"
   - candidates living outside the US vs. a "US-based" role
3. Agreement with labels: clear-cut pairs labeled by hand from the specs the
   resumes were generated from. The labels are the author's judgment, so
   treat this as a sanity check, not ground truth.

    python scripts/evaluate_scoring.py                      # default models
    python scripts/evaluate_scoring.py gpt-4o-mini gpt-5.4-mini
    python scripts/evaluate_scoring.py gpt-6-luna@none      # model@reasoning-effort

Writes eval/results.json and docs/EVALUATION.md. Costs well under $1.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from generate_resumes import PEOPLE  # noqa: E402

from talent_match.builder.render import resume_filename  # noqa: E402
from talent_match.config import build_llm, get_settings  # noqa: E402
from talent_match.core.loaders import load_resume_text  # noqa: E402
from talent_match.core.schemas import JobRequirements  # noqa: E402
from talent_match.core.screener import CandidateScreener, StructuredOutputError  # noqa: E402
from talent_match.web.demo import DEMO_DIR  # noqa: E402
from talent_match.web.pipeline import truncate  # noqa: E402

MODELS = ["gpt-4o-mini", "gpt-5.4-mini", "gpt-6-luna@none"]
RESUMES = ROOT / "sample_data" / "resumes"
RUNS = 3
YES = {"Yes", "Strong Yes"}

# Clear-cut cases from the hand-written specs in scripts/generate_resumes.py.
# "yes": should be recommended. "no": should not (Maybe or No).
LABELS = [
    ("ai-engineer", "Catherine Wu", "yes"),      # staff ML, production document AI at a fintech
    ("ai-engineer", "Zara Hussain", "yes"),      # document AI / invoice extraction at a fintech
    ("ai-engineer", "Gregory Payne", "no"),      # financial analyst, no programming
    ("ai-engineer", "Sophie Laurent", "no"),     # junior frontend developer
    ("ai-engineer", "Emily Sanders", "no"),      # manager, no hands-on work in 5 years
    ("ai-engineer", "Robert Hughes", "no"),      # enterprise Java, no ML
    ("ai-engineer", "Jasmine Wright", "no"),     # product manager, no coding
    ("ai-ml-engineer", "Meera Krishnan", "yes"), # musculoskeletal MRI deep learning, PhD
    ("ai-ml-engineer", "Arjun Mehta", "yes"),    # 5 years MRI segmentation
    ("ai-ml-engineer", "Leila Nazari", "yes"),   # CT/MRI segmentation, MONAI, GCP pipelines
    ("ai-ml-engineer", "Elif Demir", "yes"),     # spine MRI imaging biomarkers
    ("ai-ml-engineer", "Laura Jensen", "no"),    # healthcare analyst, no deep learning
    ("ai-ml-engineer", "Samuel Adeyemi", "no"),  # backend Go engineer, no ML
    ("ai-ml-engineer", "Ethan Walsh", "no"),     # junior data analyst
    ("senior-lead-ai-developer", "David Reyes", "yes"),    # LLM platform, agents, AI FinOps, CRE tech
    ("senior-lead-ai-developer", "Michael Torres", "yes"), # production LLM systems, agents, references
    ("senior-lead-ai-developer", "Ingrid Larsen", "no"),   # Oslo, needs relocation; role is US-based
    ("senior-lead-ai-developer", "Yusuf Kaya", "no"),      # ad-tech ML, no LLM work
    ("senior-lead-ai-developer", "Isabela Costa", "no"),   # junior mobile developer, abroad
    ("senior-lead-ai-developer", "Chloe Bennett", "no"),   # junior business analyst
    ("senior-lead-ai-developer", "Gregory Payne", "no"),   # financial analyst
]

AI_ROLE = re.compile(r"Machine Learning|\bAI\b|Computer Vision|NLP|Data Scientist|MLOps|Applied Scientist|LLM|"
                     r"Research Engineer|Medical Imaging", re.IGNORECASE)
US_LOCATION = re.compile(r", [A-Z]{2}\b|^Remote \(")


def load_inputs():
    demos = {p.stem: json.loads(p.read_text()) for p in DEMO_DIR.glob("*.json")}
    requirements = {k: JobRequirements.model_validate(d["requirements"]) for k, d in demos.items()}
    people = {p[0]: p for p in PEOPLE}
    texts = {}
    for name in people:
        path = next(RESUMES / resume_filename(name, ext) for ext in (".pdf", ".docx")
                    if (RESUMES / resume_filename(name, ext)).exists())
        texts[name] = truncate(load_resume_text(path), 40_000)[0]
    return requirements, people, texts


def build_tasks(people):
    """(check, job id, person) tuples; the consistency check repeats each pair."""
    tasks = []
    names = list(people)
    jobs = ["ai-engineer", "ai-ml-engineer", "senior-lead-ai-developer"]
    for i, name in enumerate(names[::13][:15]):
        for run in range(RUNS):
            tasks.append(("consistency", jobs[i % 3], name, run))
    for name, (_, level, role, years, *_rest) in people.items():
        if level == "Junior" and years <= 2 and AI_ROLE.search(role):
            tasks.append(("min_years", "ai-ml-engineer", name, 0))
        if not US_LOCATION.search(people[name][4]):
            tasks.append(("us_based", "senior-lead-ai-developer", name, 0))
    for job, name, _ in LABELS:
        tasks.append(("labeled", job, name, 0))
    return tasks


def run_model(model, tasks, requirements, texts):
    settings = get_settings()
    name, _, effort = model.partition("@")
    # Reasoning models only accept temperature 0 with reasoning off; otherwise use their default (1)
    temperature = 1 if effort and effort != "none" else 0
    llm = build_llm(settings, model=name, temperature=temperature, reasoning_effort=effort or None)
    screener = CandidateScreener(llm=llm, retry_delay=1)

    def score(task):
        check, job, name, run = task
        try:
            e = screener.evaluate_resume_text(texts[name], requirements[job])
            return {"check": check, "job": job, "name": name, "run": run,
                    "score": e.overall_fit_score, "recommendation": e.recommendation}
        except StructuredOutputError:
            return {"check": check, "job": job, "name": name, "run": run, "score": None, "recommendation": None}

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(score, tasks))


def summarize(rows):
    by = defaultdict(list)
    for r in rows:
        by[r["check"]].append(r)
    out = {"failed_calls": sum(r["score"] is None for r in rows)}

    groups = defaultdict(list)
    for r in by["consistency"]:
        if r["score"] is not None:
            groups[(r["job"], r["name"])].append(r)
    spreads = [max(x["score"] for x in g) - min(x["score"] for x in g) for g in groups.values()]
    out["consistency"] = {
        "pairs": len(groups),
        "identical_scores_pct": round(100 * sum(s == 0 for s in spreads) / len(spreads)),
        "mean_spread": round(statistics.mean(spreads), 1),
        "max_spread": max(spreads),
        "recommendation_changed_pct": round(
            100 * sum(len({x["recommendation"] for x in g}) > 1 for g in groups.values()) / len(groups)),
    }
    for check in ("min_years", "us_based"):
        rs = [r for r in by[check] if r["score"] is not None]
        out[check] = {"candidates": len(rs),
                      "wrongly_recommended_pct": round(100 * sum(r["recommendation"] in YES for r in rs) / len(rs)),
                      "wrongly_recommended": sorted(r["name"] for r in rs if r["recommendation"] in YES)}
    labels = {(job, name): label for job, name, label in LABELS}
    rs = [r for r in by["labeled"] if r["score"] is not None]
    correct = [(r["recommendation"] in YES) == (labels[(r["job"], r["name"])] == "yes") for r in rs]
    yes_scores = [r["score"] for r in rs if labels[(r["job"], r["name"])] == "yes"]
    no_scores = [r["score"] for r in rs if labels[(r["job"], r["name"])] == "no"]
    out["labeled"] = {
        "pairs": len(rs),
        "agreement_pct": round(100 * sum(correct) / len(correct)),
        "mean_score_should_recommend": round(statistics.mean(yes_scores), 1),
        "mean_score_should_not": round(statistics.mean(no_scores), 1),
        "disagreements": sorted(f"{r['name']} ({r['job']}): {r['recommendation']} {r['score']}"
                                for r, ok in zip(rs, correct) if not ok),
    }
    return out


def report(results: dict) -> str:
    models = list(results)
    s = {m: results[m]["summary"] for m in models}
    row = lambda label, f: f"| {label} | " + " | ".join(f(s[m]) for m in models) + " |"  # noqa: E731
    c0 = next(iter(s.values()))
    lines = [
        "# Scoring evaluation",
        "",
        f"Generated by `scripts/evaluate_scoring.py` on {date.today().isoformat()}. Every model scored the same",
        "resumes against the same extracted requirements with the graded prompts, at temperature 0",
        "(`model@effort` sets the reasoning effort; above `none` the model only runs at temperature 1).",
        "",
        "| | " + " | ".join(f"`{m}`" for m in models) + " |",
        "|---|" + "---|" * len(models),
        f"| **Consistency** ({c0['consistency']['pairs']} pairs × {RUNS} runs) | |" + " |" * (len(models) - 1),
        row("Identical score every run", lambda x: f"{x['consistency']['identical_scores_pct']}%"),
        row("Average spread (max − min)", lambda x: f"{x['consistency']['mean_spread']} pts"),
        row("Largest spread", lambda x: f"{x['consistency']['max_spread']} pts"),
        row("Recommendation changed between runs", lambda x: f"{x['consistency']['recommendation_changed_pct']}%"),
        "| **Hard requirements** (lower is better) | |" + " |" * (len(models) - 1),
        row(f"Juniors recommended for a 3+ years role (of {c0['min_years']['candidates']})",
            lambda x: f"{x['min_years']['wrongly_recommended_pct']}%"),
        row(f"Non-US candidates recommended for a US-based role (of {c0['us_based']['candidates']})",
            lambda x: f"{x['us_based']['wrongly_recommended_pct']}%"),
        f"| **Agreement with labels** ({c0['labeled']['pairs']} clear-cut pairs) | |" + " |" * (len(models) - 1),
        row("Recommend / don't recommend matches the label", lambda x: f"{x['labeled']['agreement_pct']}%"),
        row("Mean score: should recommend", lambda x: str(x["labeled"]["mean_score_should_recommend"])),
        row("Mean score: should not", lambda x: str(x["labeled"]["mean_score_should_not"])),
        row("Failed calls", lambda x: str(x["failed_calls"])),
        "",
        "## Details",
        "",
    ]
    for m in models:
        x = s[m]
        lines.append(f"**`{m}`**")
        lines.append(f"- Juniors wrongly recommended: {', '.join(x['min_years']['wrongly_recommended']) or 'none'}")
        lines.append(f"- Non-US wrongly recommended: {', '.join(x['us_based']['wrongly_recommended']) or 'none'}")
        lines.append(f"- Label disagreements: {'; '.join(x['labeled']['disagreements']) or 'none'}")
        lines.append("")
    lines += [
        "## Caveats",
        "",
        "- The resumes are synthetic, written by an LLM from specs in `scripts/generate_resumes.py`, and the",
        "  labels are the author's reading of those specs. This checks behavior; it doesn't prove accuracy on",
        "  real candidates.",
        "- Small samples: a few cases move the percentages a lot.",
        "- The hard-requirement checks use the requirements as the model extracted them from each job",
        "  description (\"3+ years of experience in deep learning projects\", \"Full-time, US-based role\").",
        "",
    ]
    return "\n".join(lines)


def main(models: list[str]) -> None:
    requirements, people, texts = load_inputs()
    tasks = build_tasks(people)
    print(f"{len(tasks)} scoring calls per model")
    results = {}
    for model in models:
        print(f"  {model} ...", flush=True)
        rows = run_model(model, tasks, requirements, texts)
        results[model] = {"summary": summarize(rows), "rows": rows}
        print(f"  {model}: {json.dumps(results[model]['summary'])[:300]}")
    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    (ROOT / "docs" / "EVALUATION.md").write_text(report(results))
    print("Wrote eval/results.json and docs/EVALUATION.md")


if __name__ == "__main__":
    main(sys.argv[1:] or MODELS)
