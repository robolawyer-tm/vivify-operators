#!/usr/bin/env python3
"""Focused test: family_map records circles before and after, moves in order, derives the main move, and passes the gate.

- people keep their role in the text's words; moved_out marks a circle further from the child
- a person present by office (institution before or after) is never counted as moving out
- out-of-set circles and move values are kept and named in _off_vocabulary, never dropped
- moves sort by the family's chronology; main_move is the earliest
- the gate accepts a well-formed draw and rejects a paragraph smuggled into a string
- run() leaves a text-less inference untouched and makes no call; with text it calls once

No real LLM calls — call_and_validate is stubbed. Made-up text only.

Run standalone: python3 tests/test_family_map.py  (exit 0 = pass)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

import family_map_operator as fm
from vivify_core import validate_coordinates, CoordinateValidationError

CONFIG = str(ROOT / "config")
failures = []


def check(label, condition, detail=""):
    if condition:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}  {detail}")
        failures.append(label)


def draw():
    return {
        "focal_child": "daughter aged 10",
        "people": [
            {"role": "mother", "before": "intimate", "after": "intimate", "words": "lived with her mother"},
            {"role": "father", "before": "intimate", "after": "sympathy_group", "words": "sees him at holidays"},
            {"role": "paternal grandmother", "before": "sympathy_group", "after": "gone", "words": "no longer visits"},
            {"role": "child's lawyer", "before": "unstated", "after": "institution", "words": "her lawyer"},
            {"role": "stepfather", "before": "nearby", "after": "intimate", "words": "the new partner"},
        ],
        "moves": [
            {"order": 2, "who": "mother", "with_child": True, "from_to": "Town A to City B", "distance": "four hours",
             "made_by": "institution", "outcome": "allowed", "child_view": "mixed", "words": "permitted to relocate"},
            {"order": 1, "who": "father", "with_child": False, "from_to": "unstated", "distance": "unstated",
             "made_by": "one_member", "outcome": "not_before_institution", "child_view": "unstated", "words": "he left"},
            {"order": 3, "who": "mother", "with_child": "yes", "from_to": "unstated", "distance": "unstated",
             "made_by": "landlord", "outcome": "unstated", "child_view": "unstated", "words": "evicted"},
        ],
        "voice": {"narrator": "the court", "child_heard": "reported", "child_words": "none"},
        "rationale": "The father and the paternal side moved out of the child's daily life.",
        "confidence": 0.7,
    }


print("people")
out = fm.parse(draw())
roles = {p["role"]: p for p in out["people"]}
check("roles kept in the text's words", "paternal grandmother" in roles)
check("father intimate -> sympathy_group is moved_out", roles["father"]["moved_out"] is True)
check("grandmother sympathy_group -> gone is moved_out", roles["paternal grandmother"]["moved_out"] is True)
check("mother unchanged is not moved_out", roles["mother"]["moved_out"] is False)
check("lawyer arriving as institution is not moved_out", roles["child's lawyer"]["moved_out"] is False)
gone_prof = fm.people([{"role": "contact supervisor", "before": "institution", "after": "gone"}])[0]
check("professional leaving (institution -> gone) is not moved_out", gone_prof["moved_out"] is False)
check("out-of-set circle kept and named", roles["stepfather"].get("_off_vocabulary") == ["before"]
      and roles["stepfather"]["before"] == "nearby")
check("moved_out list", out["moved_out"] == ["father", "paternal grandmother"], out["moved_out"])

print("moves")
check("sorted by the family's chronology", [m["order"] for m in out["moves"]] == [1, 2, 3])
check("main_move is the earliest", out["main_move"]["who"] == "father" and out["main_move"]["made_by"] == "one_member")
bad = out["moves"][2]
check("out-of-set made_by and non-bool with_child kept and named",
      set(bad.get("_off_vocabulary", [])) == {"made_by", "with_child"} and bad["made_by"] == "landlord",
      bad.get("_off_vocabulary"))
check("no moves -> main_move None", fm.parse({"people": [], "moves": []})["main_move"] is None)
check("operator provenance", out["_operator"] == "family_map_operator.py")

print("voice")
check("voice kept", out["voice"] == {"narrator": "the court", "child_heard": "reported", "child_words": "none"}, out["voice"])
v = fm.voice({"narrator": "a parent", "child_heard": "indirect", "child_words": "none"})
check("out-of-set child_heard kept and named", v["child_heard"] == "indirect" and v.get("_off_vocabulary") == ["child_heard"])
check("missing voice -> None", fm.parse({"people": [], "moves": []})["voice"] is None)
check("prompt: proposed move made_by is the proposer", "who proposed\n                it" in fm.PROMPT)

print("gate")
try:
    validate_coordinates(draw(), "family_map", CONFIG)
    check("well-formed draw passes", True)
except CoordinateValidationError as e:
    check("well-formed draw passes", False, str(e))
try:
    d = draw()
    d["rationale"] = "x" * 5000
    validate_coordinates(d, "family_map", CONFIG)
    check("oversized string rejected", False)
except CoordinateValidationError:
    check("oversized string rejected", True)
try:
    d = draw()
    d["confidence"] = 3
    validate_coordinates(d, "family_map", CONFIG)
    check("confidence out of range rejected", False)
except CoordinateValidationError:
    check("confidence out of range rejected", True)

print("run")
calls = []


def stub(prompt, operator, capability="default", sensitive=False, **kw):
    calls.append((operator, capability, sensitive, "Text:\nA made-up account." in prompt))
    return dict(draw(), _model="stub")


fm.call_and_validate = stub
rec = {"id": "x"}
check("text-less inference untouched, no call", fm.run(rec) == {"id": "x"} and not calls)
tagged = fm.run({"id": "y", "raw_text": "A made-up account."})
check("one call, family_map operator, sensitive, text in prompt",
      calls == [("family_map", "family_map_operator", True, True)], calls)
check("family_map attached with _model", tagged["family_map"]["_model"] == "stub")
check("prompt names no harm or purpose", not any(w in fm.PROMPT.lower() for w in ("harm", "alienat", "damage", "best interest")))

print()
if failures:
    print(f"FAILED: {len(failures)}")
    sys.exit(1)
print("all passed")

# llm: claude-opus-5-5 | 2026-12-06 | vivify-operators/tests/test_family_map.py | created: tests for family_map_operator on made-up data
# llm: claude-opus-5-5 | 2026-12-08 | vivify-operators/tests/test_family_map.py | professional leaving is not moved_out
# llm: claude-opus-5-5 | 2026-12-08 | vivify-operators/tests/test_family_map.py | voice block and proposed-move wording
