#!/usr/bin/env python3
"""test_claim_check_privacy.py: claim_check's adjudication call must go through the privacy gate.

- claim_call_is_sensitive follows vivify's rule: sensitive unless Claude-origin text goes to claude
- adjudicate_once hands that flag to llm_call_model instead of a hard-coded False
- run() decides the flag from the inference's source and records it in the report
Run standalone: python3 tests/test_claim_check_privacy.py  (exit 0 = pass)
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

import claim_check

CLAIM = {"value": "38", "unit": "wounds", "quote": "thirty-eight stab wounds"}


def test_field_source_is_sensitive():
    assert claim_check.claim_call_is_sensitive("field", "claude-opus-5-5") is True


def test_claude_session_to_claude_is_exempt():
    assert claim_check.claim_call_is_sensitive("claude_session", "claude-opus-5-5") is False


def test_claude_session_to_other_backend_is_sensitive():
    assert claim_check.claim_call_is_sensitive("claude_session", "ollama:llama3:8b") is True


def test_flag_reaches_the_model_call():
    seen = []
    saved = claim_check.llm_call_model
    claim_check.llm_call_model = lambda prompt, model, params, sensitive: (
        seen.append(sensitive) or '{"verdict": "unverifiable", "evidence": "", "reason": "x"}')
    try:
        claim_check.adjudicate_once("t", CLAIM, "baseline", "m")
        claim_check.adjudicate_once("t", CLAIM, "baseline", "m", False)
    finally:
        claim_check.llm_call_model = saved
    assert seen == [True, False], seen


def test_run_records_the_flag():
    seen = []
    saved = (claim_check.llm_call_model, claim_check.resolve_model)
    claim_check.llm_call_model = lambda prompt, model, params, sensitive: (
        seen.append(sensitive) or '{"verdict": "unverifiable", "evidence": "", "reason": "x"}')
    claim_check.resolve_model = lambda cap: "claude-opus-5-5"
    try:
        with tempfile.TemporaryDirectory() as d:
            inf = Path(d) / "inf.json"
            inf.write_text(json.dumps({"id": "inf_x", "source": "field",
                                       "right_facts": {"wounds": CLAIM}}))
            base = Path(d) / "base.txt"
            base.write_text("a baseline")
            report = claim_check.run(inf, [base], votes=1)
    finally:
        claim_check.llm_call_model, claim_check.resolve_model = saved
    assert report["_sensitive"] is True and seen == [True], (report.get("_sensitive"), seen)


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print(f"  ok   {name}")
            except AssertionError as e:
                fails += 1; print(f"  FAIL {name}: {e}")
    sys.exit(1 if fails else 0)
# llm: claude-opus-5-5 | 2026-12-22 | vivify-operators/tests/test_claim_check_privacy.py | created: claim_check's adjudication call goes through the privacy gate (restart exception on John's word)
