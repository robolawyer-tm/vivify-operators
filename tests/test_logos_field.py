#!/usr/bin/env python3
"""Focused test: the LOGOS field (phase 1) — ids, exit reasons, the assembler, the schemas.

- person ids come from roles, are unique within an account, and are the same on every run
- a person gone at the end carries an exit reason; a missing one is recorded as unstated and
  marked as defaulted; a value outside the set is kept and named in _off_vocabulary
- the focal child is found whether the role says "focal child (daughter)" or "older son (focal child)"
- the assembler puts moves and bonds on person ids, keeps what it cannot match in the emergent
  slot, and derives ids for maps read before ids existed
- both schemas rebuild exactly from the vocabulary (build_logos_field.py --check)
- the reference check catches an unlisted person, an unlisted bond and an unlisted weigher
- the schema check (needs jsonschema) passes a good field file and fails a gone person with no
  reason and a care value outside its set; without jsonschema it says SKIP, never passes silently

No LLM calls. Made-up records only.

Run standalone: python3 tests/test_logos_field.py  (exit 0 = pass)
Full run including the schema check: ~/.venvs/jsonschema/bin/python tests/test_logos_field.py
"""
import sys
import copy
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

import family_map_operator as fm
import logos_field as lf

failures = []


def check(label, condition, detail=""):
    if condition:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}  {detail}")
        failures.append(label)


def draw():
    return {
        "focal_child": "daughter aged 9",
        "people": [
            {"role": "focal child (daughter aged 9)", "before": "intimate", "after": "intimate"},
            {"role": "mother", "before": "intimate", "after": "intimate"},
            {"role": "father", "before": "intimate", "after": "sympathy_group"},
            {"role": "paternal grandmother", "before": "sympathy_group", "after": "gone", "exit_reason": "cut_off"},
            {"role": "Mother", "before": "unstated", "after": "unstated"},
            {"role": "uncle", "before": "village", "after": "gone"},
            {"role": "aunt", "before": "village", "after": "gone", "exit_reason": "moved_away"},
            {"role": "judge", "before": "unstated", "after": "institution"},
        ],
        "moves": [{"order": 1, "who": "mother with the focal child", "with_child": True,
                   "made_by": "institution", "outcome": "allowed", "child_view": "mixed"}],
        "voice": {"narrator": "the court", "child_heard": "reported", "child_words": "none"},
    }


def inference():
    inf = {"family_map": fm.parse(draw())}
    inf["logos"] = {"bond": {
        "main_bond": "B1", "hazard": "none",
        "bonds": [{"id": "B1", "between": "father and focal child (daughter aged 9)", "standing": "strained"},
                  {"id": "B2", "between": "the family and the town", "standing": "secure"}],
        "events": [{"order": 1, "bonds": ["B1"], "what": "weekly time became holiday blocks",
                    "made_by": "institution", "effect": "reduced", "via": "schedule"},
                   {"order": 2, "bonds": ["B2"], "what": "left the town", "made_by": "members", "effect": "reduced"}],
    }}
    return inf


print("ids and exit reasons")
fmap = fm.parse(draw())
ids = [p["id"] for p in fmap["people"]]
check("ids are unique", len(ids) == len(set(ids)), str(ids))
check("same roles give the same ids", [p["id"] for p in fm.parse(draw())["people"]] == ids)
check("a repeated role gets a suffix", "mother" in ids and "mother_2" in ids, str(ids))
check("ids start with a letter", all(i[0].isalpha() for i in ids), str(ids))
gm = next(p for p in fmap["people"] if p["role"] == "paternal grandmother")
check("exit reason kept", gm.get("exit_reason") == "cut_off")
uncle = next(p for p in fmap["people"] if p["role"] == "uncle")
check("missing exit reason recorded as unstated", uncle.get("exit_reason") == "unstated" and uncle.get("_exit_reason_defaulted"))
aunt = next(p for p in fmap["people"] if p["role"] == "aunt")
check("out-of-set exit reason kept and named", aunt.get("exit_reason") == "moved_away"
      and "exit_reason" in aunt.get("_off_vocabulary", []))
check("focal child found by label", fmap["focal_id"] == "focal_child_daughter_aged_9", str(fmap["focal_id"]))
check("focal child found when the label comes last",
      fm.focal_person([{"id": "older_son_focal_child", "role": "older son (focal child)"}]) == "older_son_focal_child")

print("assembler")
field = lf.assemble(inference())
check("focal on the field", field.get("focal") == "focal_child_daughter_aged_9")
check("move who is a person id", field["ground"]["moves"][0]["who"] in ids, str(field.get("ground")))
check("bond matched to two ids", field["bonds"][0]["between"] == ["father", "focal_child_daughter_aged_9"], str(field.get("bonds")))
check("hazard on the main bond", field["bonds"][0].get("hazard") == "none")
check("unmatched bond kept in emergent", [b["id"] for b in field["emergent"]["unmatched_bonds"]] == ["B2"])
check("event on an unmatched bond kept in emergent", [e["order"] for e in field["emergent"]["unmatched_events"]] == [2])
check("references clean", lf.ref_errors(field) == [], str(lf.ref_errors(field)))
old = inference()
for p in old["family_map"]["people"]:
    p.pop("id")
    p.pop("exit_reason", None)
old["family_map"].pop("focal_id")
field_old = lf.assemble(old)
check("ids derived for an old map", field_old["emergent"].get("ids_derived_by_assembler") is True
      and [p["id"] for p in field_old["people"]] == ids)
check("old map: gone people get unstated reasons", all(p.get("exit_reason") == "unstated"
      for p in field_old["people"] if p["after"] == "gone") and field_old["emergent"].get("exit_reasons_not_asked"))

print("schemas and checks")
r = subprocess.run([sys.executable, str(ROOT / "build_logos_field.py"), "--check"], capture_output=True, text=True)
check("schemas match a fresh build", r.returncode == 0, r.stdout + r.stderr)
broken = copy.deepcopy(field)
broken["bonds"][0]["between"] = ["father", "cousin"]
broken["events"][0]["bonds"] = ["B9"]
broken["acts"] = [{"id": "a1", "act_type": "assertive", "held_by": ["mother"],
                   "credibility": {"given": "believed", "weighed_by": "assessor"}}]
errs = lf.ref_errors(broken)
check("unlisted person caught", any("'cousin'" in e for e in errs), str(errs))
check("unlisted bond caught", any("'B9'" in e for e in errs), str(errs))
check("unlisted weigher caught", any("'assessor'" in e for e in errs), str(errs))

try:
    import jsonschema  # noqa: F401
    have_schema = True
except ImportError:
    have_schema = False
if have_schema:
    good = copy.deepcopy(field)
    good.pop("emergent")
    # the aunt's off-set reason is meant to be flagged (record, don't forbid); the good copy fixes it
    next(p for p in good["people"] if p["role"] == "aunt")["exit_reason"] = "unstated"
    problems, _ = lf.check(field)
    check("off-set exit reason passes through and is flagged by the schema",
          any("'moved_away'" in p for p in problems), str(problems))
    problems, checked = lf.check(good)
    check("good field passes the now-schema", checked and problems == [], str(problems))
    bad = copy.deepcopy(good)
    gone = next(p for p in bad["people"] if p["after"] == "gone")
    gone.pop("exit_reason")
    bad["bonds"][0]["care"] = [{"from": "father", "to": "focal_child_daughter_aged_9", "state": "maybe"}]
    problems, _ = lf.check(bad)
    check("gone without a reason fails the schema", any("exit_reason" in p for p in problems), str(problems))
    check("care value outside its set fails the schema", any("'maybe'" in p for p in problems), str(problems))
    full = copy.deepcopy(good)
    full["people"][0]["kind"] = "person"
    problems, _ = lf.check(full, lf.SCHEMA_FULL)
    check("people may have a kind in the full schema", problems == [], str(problems))
    problems, _ = lf.check(full)
    check("people may not have a kind in the now-schema", any("kind" in p for p in problems), str(problems))
else:
    print("  SKIP schema checks: jsonschema is not installed "
          "(run with ~/.venvs/jsonschema/bin/python for the full test)")

print()
if failures:
    print(f"FAILED: {len(failures)}")
    sys.exit(1)
print("all passed")

# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/tests/test_logos_field.py | created (phase 1 of the LOGOS field): ids, exit reasons, focal child, assembler, emergent slot, schema rebuild, reference and schema checks
