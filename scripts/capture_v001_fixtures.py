"""Record how the graded v0.0.1 code behaves, so later versions can be checked against it.

Runs the original ``src/candidate_screener.py`` exactly as tagged ``v0.0.1``
(read straight from git) against a fake model and the synthetic test data,
then writes the prompts, extracted text, console output, summary and CSV to
``tests/fixtures/v0_0_1/``.

Usage (from the repo root):
    python scripts/capture_v001_fixtures.py
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.docgen import RESUMES, build_dataset  # noqa: E402
from tests.fakes import FakeLLM  # noqa: E402

OUT = ROOT / "tests" / "fixtures" / "v0_0_1"


def load_v001_module() -> types.ModuleType:
    source = subprocess.run(
        ["git", "show", "v0.0.1:src/candidate_screener.py"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout
    os.environ["LLM_PROVIDER"] = "openai"
    os.environ["OPENAI_API_KEY"] = "sk-fixture-capture"
    module = types.ModuleType("candidate_screener_v001")
    module.__file__ = str(ROOT / "src" / "candidate_screener.py")
    sys.modules[module.__name__] = module  # lets Pydantic resolve type hints
    exec(compile(source, "candidate_screener_v001.py", "exec"), module.__dict__)
    return module


def main() -> None:
    v1 = load_v001_module()
    OUT.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        job_pdf, resume_dir = build_dataset(tmp_path)
        old_cwd = Path.cwd()
        os.chdir(tmp_path)
        try:
            # 1. Prompts for each step, in a fixed order
            fake = FakeLLM()
            screener = v1.CandidateScreener(model="gpt-4o-mini", temperature=0)
            screener.llm = fake
            requirements = screener.extract_job_requirements("job_description.pdf")
            rows = {}
            for name in sorted(RESUMES):
                rows[name] = screener.evaluate_candidate(Path("resumes") / name, requirements)
            calls = [{"schema": s, "system": sy, "user": u} for s, sy, u in fake.calls]

            # 2. The retry prompt after one failed attempt
            attempts = {"n": 0}

            def flaky(schema, messages):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise ValueError("simulated schema failure")
                return fake.responder(schema, messages)

            retry_fake = FakeLLM(flaky)
            screener.llm = retry_fake
            screener.extract_job_requirements("job_description.pdf")
            retry_calls = [{"schema": s, "system": sy, "user": u} for s, sy, u in retry_fake.calls]

            # 3. Text extraction
            texts = {name: screener.load_resume(Path("resumes") / name) for name in sorted(RESUMES)}

            # 4. Full run: console output, summary and CSV (mirrors main())
            screener.llm = FakeLLM()
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                df, _ = screener.screen_candidates("job_description.pdf", "resumes")
                print("\n" + "=" * 80)
                print("TOP CANDIDATES")
                print("=" * 80)
                summary = v1.generate_selection_summary(df)
                print(summary)
                v1.export_results(df, "candidate_rankings.csv")
            csv_text = Path("candidate_rankings.csv").read_text()
        finally:
            os.chdir(old_cwd)

    (OUT / "calls.json").write_text(json.dumps(calls, indent=2) + "\n")
    (OUT / "retry_calls.json").write_text(json.dumps(retry_calls, indent=2) + "\n")
    (OUT / "resume_texts.json").write_text(json.dumps(texts, indent=2) + "\n")
    (OUT / "evaluation_rows.json").write_text(json.dumps(rows, indent=2) + "\n")
    (OUT / "requirements.json").write_text(requirements.model_dump_json(indent=2) + "\n")
    (OUT / "console.txt").write_text(buf.getvalue())
    (OUT / "summary.md").write_text(summary)
    (OUT / "candidate_rankings.csv").write_text(csv_text)
    print(f"Wrote fixtures to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
