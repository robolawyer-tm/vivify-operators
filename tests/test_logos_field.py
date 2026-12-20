#!/usr/bin/env python3
"""Focused test: the LOGOS field (phase 1) — ids, exit reasons, matching, the assembler, the schemas.

- person ids come from roles, are unique within one reading, and the same role words give the same id
- a person gone at the end carries an exit reason; a missing one is recorded as unstated and marked
  as defaulted; a value outside the set is kept and named; both markers survive into the field file
- the focal child is found by the map's own label, wherever the label sits in the role
- matching reads whole words only, longest name first, and never guesses: "grandfather" is not
  "father", "the mother's father" is nobody listed, "the paternal grandmother's home" is a place
- a reading that names its movers from its own list gives movers by id; an older free-text "who"
  gives only the people it names, never a chosen mover ("mother with the focal child" is not the child)
- the voice block is kept whole: different words from the child give different field files
- an event keeps its effect per bond: a different effect on one bond gives a different field file
- both schemas rebuild exactly from the vocabulary (build_logos_field.py --check)
- the reference check catches unlisted people, bonds, movers and weighers
- the schema check (needs jsonschema) passes a good field file and fails the planted faults; without
  jsonschema it says SKIP, never passes silently

No LLM calls. Made-up records only. The mover and voice checks are Codex's review of 2026-12-20.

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
CHILD = "focal child (daughter aged 9)"
CHILD_ID = "focal_child_daughter_aged_9"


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
            {"role": CHILD, "before": "intimate", "after": "intimate"},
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
        "voice": {"narrator": "the court", "child_heard": "reported",
                  "child_words": "I want to stay near my friends"},
    }


def single():
    """The same draw with one mother only, so role words name one person each."""
    d = draw()
    d["people"] = [x for x in d["people"] if x["role"] != "Mother"]
    return d


def inference(d=None):
    inf = {"family_map": fm.parse(d or single())}
    inf["logos"] = {"bond": {
        "main_bond": "B1", "hazard": "none",
        "bonds": [{"id": "B1", "between": "father and " + CHILD, "standing": "strained"},
                  {"id": "B2", "between": "the family and the town", "standing": "secure"},
                  {"id": "B3", "between": "mother and " + CHILD, "standing": "secure"}],
        "events": [{"order": 1, "bonds": ["B1", "B3"], "what": "weekly time became holiday blocks",
                    "made_by": "institution", "effect": "reduced", "via": "schedule",
                    "tie_effects": {"B1": "reduced", "B3": "preserved"}},
                   {"order": 2, "bonds": ["B2"], "what": "left the town", "made_by": "members", "effect": "reduced"}],
    }}
    return inf


print("ids and exit reasons")
fmap = fm.parse(draw())
ids = [p["id"] for p in fmap["people"]]
check("ids are unique", len(ids) == len(set(ids)), str(ids))
check("same role words give the same ids", [p["id"] for p in fm.parse(draw())["people"]] == ids)
check("a repeated role gets a suffix", "mother" in ids and "mother_2" in ids, str(ids))
check("ids start with a letter", all(i[0].isalpha() for i in ids), str(ids))
gm = next(p for p in fmap["people"] if p["role"] == "paternal grandmother")
check("exit reason kept", gm.get("exit_reason") == "cut_off")
uncle = next(p for p in fmap["people"] if p["role"] == "uncle")
check("missing exit reason recorded as unstated", uncle.get("exit_reason") == "unstated" and uncle.get("_exit_reason_defaulted"))
aunt = next(p for p in fmap["people"] if p["role"] == "aunt")
check("out-of-set exit reason kept and named", aunt.get("exit_reason") == "moved_away"
      and "exit_reason" in aunt.get("_off_vocabulary", []))
check("focal child found by its label", fmap["focal_id"] == CHILD_ID, str(fmap["focal_id"]))
check("focal child found when the label comes last",
      fm.focal_person([{"id": "older_son_focal_child", "role": "older son (focal child)"}]) == "older_son_focal_child")

print("matching: whole words, no guessing")
ppl = [{"id": i, "role": r} for i, r in [
    ("mother", "mother"), ("father", "father"), ("child", "focal child (son)"),
    ("partner", "father's new partner"), ("pgm", "paternal grandmother"),
    ("gf", "grandfather (adoptive father)"), ("aunts", "paternal aunts and uncles")]]
check("'grandfather' is not 'father'", fm.match_people("grandfather", ppl) == ["gf"], str(fm.match_people("grandfather", ppl)))
check("'the mother's father' names nobody listed", fm.match_people("the mother's father", ppl) == [])
check("a possessive place is not a person",
      fm.match_people("focal child, to the paternal grandmother's home", ppl) == ["child"],
      str(fm.match_people("focal child, to the paternal grandmother's home", ppl)))
check("the longest name is taken first",
      fm.match_people("father, father's new partner", ppl) == ["father", "partner"],
      str(fm.match_people("father, father's new partner", ppl)))
check("a part of a role is not the role", fm.match_people("uncles", ppl) == [])
check("an ambiguous mention gives no single person", fm.match_role("mother with the focal child", ppl) is None)
check("an exact role gives that person", fm.match_role("Mother", ppl) == "mother")
twins = ppl + [{"id": "mother_2", "role": "Mother"}]
check("words two people share name neither", fm.match_people("mother with the focal child", twins) == ["child"],
      str(fm.match_people("mother with the focal child", twins)))

print("movers")
mv = draw()
mv["moves"] = [{"order": 1, "movers": ["mother"], "with_child": True, "made_by": "institution"},
               {"order": 2, "movers": ["father", "the lodger"], "with_child": False, "made_by": "one_member"}]
mv["people"] = [x for x in mv["people"] if x["role"] != "Mother"]      # one mother, so the role is unambiguous
m = fm.parse(mv)["moves"]
check("movers named from the list get ids", m[0]["mover_ids"] == ["mother"], str(m[0]))
twin = draw()
twin["moves"] = [{"order": 1, "movers": ["mother"], "with_child": True, "made_by": "institution"}]
tm = fm.parse(twin)["moves"][0]
check("role words shared by two people give an ambiguity, not a choice",
      tm["mover_ids"] == [] and tm.get("_ambiguous_movers") == ["mother"], str(tm))
check("older readers still get who", m[0]["who"] == "mother")
check("a mover not in the list is kept, not guessed", m[1]["mover_ids"] == ["father"] and m[1]["_unmatched_movers"] == ["the lodger"], str(m[1]))
check("the prompt asks for movers exactly as listed", "EXACTLY as their role appears" in fm.PROMPT and '"movers"' in fm.PROMPT)

print("assembler")
field = lf.assemble(inference())
move = field["ground"]["moves"][0]
check("free-text move: the people named, no chosen mover",
      move.get("named") == ["mother", CHILD_ID] and "movers" not in move, str(move))
check("free-text move keeps its words", move.get("who_words") == "mother with the focal child")
field_mv = lf.assemble({"family_map": fm.parse(mv)})
check("listed move: the mover is the mother, the child goes with her",
      field_mv["ground"]["moves"][0].get("movers") == ["mother"] and field_mv["ground"]["moves"][0].get("with_child") is True,
      str(field_mv["ground"]["moves"][0]))
check("an unmatched mover stays visible", field_mv["ground"]["moves"][1].get("emergent", {}).get("unmatched_movers") == ["the lodger"])
check("voice kept whole", field.get("voice") == {"narrator": "the court", "child_heard": "reported",
                                                  "child_words": "I want to stay near my friends"}, str(field.get("voice")))
other = single()
other["voice"]["child_words"] = "I am frightened of my father"
check("different words from the child give different field files", lf.assemble(inference(other)) != field)
check("bond matched to two ids", field["bonds"][0]["between"] == ["father", CHILD_ID], str(field.get("bonds")))
check("hazard on the main bond", field["bonds"][0].get("hazard") == "none")
check("effects per bond kept", field["events"][0].get("tie_effects") == {"B1": "reduced", "B3": "preserved"}, str(field["events"][0]))
changed = inference()
changed["logos"]["bond"]["events"][0]["tie_effects"]["B3"] = "severed"
check("a different effect on one bond gives a different field file", lf.assemble(changed) != field)
check("unmatched bond kept in emergent", [b["id"] for b in field["emergent"]["unmatched_bonds"]] == ["B2"])
check("event on an unmatched bond kept in emergent", [e["order"] for e in field["emergent"]["unmatched_events"]] == [2])
f_uncle = next(p for p in field["people"] if p["role"] == "uncle")
f_aunt = next(p for p in field["people"] if p["role"] == "aunt")
check("defaulted exit reason stays marked", f_uncle.get("emergent", {}).get("exit_reason_defaulted") is True, str(f_uncle))
check("off-set value stays marked", f_aunt.get("emergent", {}).get("off_vocabulary") == ["exit_reason"], str(f_aunt))
check("references clean", lf.ref_errors(field) == [], str(lf.ref_errors(field)))
old = inference()
for p in old["family_map"]["people"]:
    p.pop("id")
    p.pop("exit_reason", None)
    p.pop("_exit_reason_defaulted", None)
old["family_map"].pop("focal_id")
field_old = lf.assemble(old)
check("ids derived for an old map", field_old["emergent"].get("ids_derived_by_assembler") is True
      and [p["id"] for p in field_old["people"]] == [p["id"] for p in fm.parse(single())["people"]])
shared = lf.assemble(inference(draw()))
check("with two people called mother, the mother's bond is left unmatched, not guessed",
      "B3" in [b["id"] for b in shared["emergent"]["unmatched_bonds"]], str(shared.get("emergent")))
check("old map: gone people get unstated reasons", all(p.get("exit_reason") == "unstated"
      for p in field_old["people"] if p["after"] == "gone") and field_old["emergent"].get("exit_reasons_not_asked"))

print("schemas and checks")
r = subprocess.run([sys.executable, str(ROOT / "build_logos_field.py"), "--check"], capture_output=True, text=True)
check("schemas match a fresh build", r.returncode == 0, r.stdout + r.stderr)
broken = copy.deepcopy(field)
broken["bonds"][0]["between"] = ["father", "cousin"]
broken["events"][0]["bonds"] = ["B9"]
broken["ground"]["moves"][0]["named"] = ["lodger"]
broken["acts"] = [{"id": "a1", "act_type": "assertive", "held_by": ["mother"],
                   "credibility": {"given": "believed", "weighed_by": "assessor"}}]
errs = lf.ref_errors(broken)
check("unlisted person caught", any("'cousin'" in e for e in errs), str(errs))
check("unlisted bond caught", any("'B9'" in e for e in errs), str(errs))
check("unlisted mover caught", any("'lodger'" in e for e in errs), str(errs))
check("unlisted weigher caught", any("'assessor'" in e for e in errs), str(errs))

try:
    import jsonschema  # noqa: F401
    have_schema = True
except ImportError:
    have_schema = False
if have_schema:
    problems, _ = lf.check(field)
    check("off-set exit reason passes through and is flagged by the schema",
          any("'moved_away'" in p for p in problems), str(problems))
    good = copy.deepcopy(field)
    good.pop("emergent")
    next(p for p in good["people"] if p["role"] == "aunt")["exit_reason"] = "unstated"
    problems, checked = lf.check(good)
    check("good field passes the now-schema", checked and problems == [], str(problems))
    bad = copy.deepcopy(good)
    gone = next(p for p in bad["people"] if p["after"] == "gone")
    gone.pop("exit_reason")
    bad["bonds"][0]["care"] = [{"from": "father", "to": CHILD_ID, "state": "maybe"}]
    bad["events"][0]["tie_effects"]["B1"] = "vanished"
    bad["ground"]["moves"][0].pop("named")
    problems, _ = lf.check(bad)
    check("gone without a reason fails the schema", any("exit_reason" in p for p in problems), str(problems))
    check("care value outside its set fails the schema", any("'maybe'" in p for p in problems), str(problems))
    check("tie effect outside its set fails the schema", any("'vanished'" in p for p in problems), str(problems))
    check("a move naming nobody fails the schema", any("ground/moves/0" in p for p in problems), str(problems))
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
# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/tests/test_logos_field.py | rewritten after Codex's review: checks the RIGHT person (movers, named, never guessed), whole-word matching, voice kept whole, per-bond effects, kept markers, more planted faults
