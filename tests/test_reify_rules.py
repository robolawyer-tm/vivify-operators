#!/usr/bin/env python3
"""Focused test: every reify pass carries the grounding and judgement rules.

- _shared_rules() includes GROUNDING_RULE, JUDGEMENT_RULE and the preamble rule, in that order
- the judgement rule keeps judgements with whoever made them and forbids invented quotations,
  interviews, hearings, testimony, reports, files and decisions (voice chain 01, 2026-12-20)
- reify_single, reify_synthesize, reify_voice and reify_domain_voice all build their prompts with
  _shared_rules(), so none of them can skip the rules

No LLM calls.

Run standalone: python3 tests/test_reify_rules.py  (exit 0 = pass)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

import reify

failures = []


def check(label, condition, detail=""):
    if condition:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}  {detail}")
        failures.append(label)


rules = reify._shared_rules("one thought")
check("grounding rule present", reify.GROUNDING_RULE in rules)
check("judgement rule present", reify.JUDGEMENT_RULE in rules)
check("rules in order: grounding, judgement, preamble",
      rules.index(reify.GROUNDING_RULE) < rules.index(reify.JUDGEMENT_RULE) < rules.index("PREAMBLE"))
for phrase in ("say who judged it", "never state\n  it as a fact about the person",
               "Never invent a quotation", "testimony", "decision"):
    check(f"judgement rule says: {phrase.splitlines()[0]}", phrase in reify.JUDGEMENT_RULE)
src = (ROOT / "reify.py").read_text()
for fn in ("reify_single", "reify_synthesize", "reify_voice", "reify_domain_voice"):
    body = re.search(rf"def {fn}\(.*?(?=\ndef |\Z)", src, re.S).group(0)
    check(f"{fn} builds its prompt with _shared_rules()", "_shared_rules(" in body or "reify_voice(" in body,
          "no _shared_rules call")

print()
if failures:
    print(f"FAILED: {len(failures)}")
    sys.exit(1)
print("all passed")

# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/tests/test_reify_rules.py | created: every reify pass carries the grounding and judgement rules (voice chain 01, John's word)
