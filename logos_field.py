#!/usr/bin/env python3
"""
logos_field.py — assemble a LOGOS field file from an inference, and check it.

A LOGOS field file names the people in one account by id and puts every reading on the person
or pair it is about (schemas: config/logos_field*.schema.json, built by build_logos_field.py).
Phase 1 assembles what the operators already read, with no new model call:

- people, focal child and voice from the family map (ids are derived there, in code)
- moves from the family map; who moved is matched to a person id by role
- bonds and their events from the bond reading; each bond's free-text "between" is matched to
  two person ids by role; hazard goes on the main bond
- anything that cannot be matched is kept, by key, in the field's "emergent" slot, never dropped
  (record, don't forbid)

check() validates a field file against a schema when the jsonschema package is present, and
always checks references: every id must name a person or bond the file lists.

Usage:
  python3 logos_field.py <inference.json> [...]            assemble and check against the now-schema
  python3 logos_field.py --full <inference.json> [...]     check against the full schema
  python3 logos_field.py --write DIR <inference.json> ...  also save <name>.field.json in DIR
The schema check needs jsonschema (local venv: ~/.venvs/jsonschema/bin/python); without it the
reference check still runs and the output says the schema was not checked.
"""
import re
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib"))
from family_map_operator import match_role, person_id, focal_person

ROOT = Path(__file__).resolve().parent
SCHEMA_NOW = ROOT / "config" / "logos_field_now.schema.json"
SCHEMA_FULL = ROOT / "config" / "logos_field.schema.json"

PERSON_KEYS = ("id", "role", "before", "after", "exit_reason", "words")
MOVE_KEYS = ("order", "who", "with_child", "from_to", "distance", "made_by", "outcome", "child_view", "words")
EVENT_KEYS = ("order", "bonds", "what", "made_by", "reported_by", "effect", "registered", "via", "words")


def _keep(rec: dict, keys) -> dict:
    return {k: rec[k] for k in keys if rec.get(k) is not None}


def pair_ids(between, ppl: list):
    """The two person ids a bond's free-text 'between' names, or None when it does not name
    exactly two people ('father and son aged 9', 'mother, child')."""
    parts = [p for p in re.split(r"\s+and\s+|,|&|/", str(between or "")) if p.strip()]
    found = []
    for part in parts:
        pid = match_role(part, ppl)
        if pid and pid not in found:
            found.append(pid)
    return found if len(found) == 2 else None


def assemble(inference: dict) -> dict:
    """One LOGOS field file from the family map and the bond reading of an inference."""
    fmap = inference.get("family_map") or {}
    bond = (inference.get("logos") or {}).get("bond") or {}
    ppl = [dict(p) for p in fmap.get("people") or [] if isinstance(p, dict)]
    field, emergent = {}, {}
    if any("id" not in p for p in ppl):
        # a map read before ids existed (2026-12-20): derive them exactly as the operator now does
        taken = set()
        for p in ppl:
            p["id"] = person_id(p.get("role"), taken)
        emergent["ids_derived_by_assembler"] = True
    if any(p.get("after") == "gone" and "exit_reason" not in p for p in ppl):
        # read before exit reasons were asked: the reason is not known, so it is unstated
        for p in ppl:
            if p.get("after") == "gone" and "exit_reason" not in p:
                p["exit_reason"] = "unstated"
        emergent["exit_reasons_not_asked"] = True
    focal = fmap.get("focal_id") or match_role(fmap.get("focal_child"), ppl) or focal_person(ppl)

    if focal:
        field["focal"] = focal
    elif fmap.get("focal_child"):
        emergent["focal_unmatched"] = fmap["focal_child"]
    ch = (fmap.get("voice") or {}).get("child_heard")
    if ch is not None:
        field["voice"] = {"child_heard": ch}
    field["people"] = [_keep(p, PERSON_KEYS) for p in ppl]

    moves, loose_moves = [], []
    for m in fmap.get("moves") or []:
        rec = _keep(m, MOVE_KEYS)
        who = match_role(m.get("who"), ppl)
        if who and isinstance(rec.get("order"), int) and rec.get("made_by"):
            rec["who"] = who
            moves.append(rec)
        else:
            loose_moves.append(m)
    if moves:
        field["ground"] = {"moves": moves}
    if loose_moves:
        emergent["unmatched_moves"] = loose_moves

    bonds, loose_bonds, kept = [], [], set()
    for b in bond.get("bonds") or []:
        pair = pair_ids(b.get("between"), ppl)
        if pair and b.get("id") and b.get("standing"):
            rec = {"id": b["id"], "between": pair, "standing": b["standing"]}
            if b.get("registered") is not None:
                rec["registered"] = b["registered"]
            if b["id"] == bond.get("main_bond") and bond.get("hazard") is not None:
                rec["hazard"] = bond["hazard"]
            bonds.append(rec)
            kept.add(b["id"])
        else:
            loose_bonds.append(b)
    if bonds:
        field["bonds"] = bonds
    if loose_bonds:
        emergent["unmatched_bonds"] = loose_bonds

    events, loose_events = [], []
    for e in bond.get("events") or []:
        rec = _keep(e, EVENT_KEYS)
        rec["bonds"] = [i for i in (e.get("bonds") or []) if i in kept]
        if rec["bonds"] and isinstance(rec.get("order"), int) and rec.get("what") and rec.get("made_by") and rec.get("effect"):
            events.append(rec)
        else:
            loose_events.append(e)
    if events:
        field["events"] = events
    if loose_events:
        emergent["unmatched_events"] = loose_events

    if emergent:
        field["emergent"] = emergent
    return field


def ref_errors(field: dict) -> list:
    """Every id a field file uses must name something the file lists."""
    people = {p.get("id") for p in field.get("people", [])}
    bonds = {b.get("id") for b in field.get("bonds", [])}
    errors = []

    def need(kind, value, where, pool):
        if value not in pool:
            errors.append(f"{where}: {kind} '{value}' is not listed")

    need("person", field.get("focal"), "focal", people)
    for m in field.get("ground", {}).get("moves", []):
        need("person", m.get("who"), f"move {m.get('order')}", people)
    for b in field.get("bonds", []):
        for pid in b.get("between", []):
            need("person", pid, f"bond {b.get('id')} between", people)
        for pid in b.get("carried_by", []):
            need("person", pid, f"bond {b.get('id')} carried_by", people)
        for c in b.get("care", []):
            need("person", c.get("from"), f"bond {b.get('id')} care from", people)
            need("person", c.get("to"), f"bond {b.get('id')} care to", people)
    for e in field.get("events", []):
        for bid in e.get("bonds", []):
            need("bond", bid, f"event {e.get('order')}", bonds)
    for a in field.get("acts", []):
        for pid in a.get("held_by", []):
            need("person", pid, f"act {a.get('id')} held_by", people)
        w = (a.get("credibility") or {}).get("weighed_by")
        if w is not None:
            need("person", w, f"act {a.get('id')} weighed_by", people)
    return errors


def check(field: dict, schema_path=SCHEMA_NOW):
    """(problems, schema_checked): reference problems always; schema problems when jsonschema
    is installed. schema_checked says which, so a missing package is never silent."""
    problems = ref_errors(field)
    try:
        import jsonschema
    except ImportError:
        return problems, False
    schema = json.loads(Path(schema_path).read_text())
    validator = jsonschema.Draft202012Validator(schema)
    problems += [f"schema: {'/'.join(map(str, e.path)) or '(top)'}: {e.message}"
                 for e in validator.iter_errors(field)]
    return problems, True


if __name__ == "__main__":
    args = sys.argv[1:]
    schema = SCHEMA_FULL if "--full" in args else SCHEMA_NOW
    out_dir = None
    if "--write" in args:
        i = args.index("--write")
        out_dir = Path(args[i + 1])
        del args[i:i + 2]
    files = [a for a in args if a != "--full"]
    if not files:
        sys.exit(__doc__)
    failed, unchecked = 0, False
    for f in files:
        inf = json.loads(Path(f).read_text())
        field = assemble(inf)
        problems, checked = check(field, schema)
        unchecked = unchecked or not checked
        loose = {k: len(v) for k, v in field.get("emergent", {}).items() if isinstance(v, list)}
        tag = "FAIL" if problems else "ok  "
        print(f"{tag} {Path(f).name}: people={len(field.get('people', []))} bonds={len(field.get('bonds', []))} "
              f"events={len(field.get('events', []))} moves={len(field.get('ground', {}).get('moves', []))}"
              + (f" unmatched={loose}" if loose else ""))
        for p in problems:
            print(f"     {p}")
        failed += bool(problems)
        if out_dir:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / f"{Path(f).stem}.field.json").write_text(json.dumps(field, indent=2, ensure_ascii=False) + "\n")
    if unchecked:
        print("schema NOT checked: jsonschema is not installed (run with ~/.venvs/jsonschema/bin/python)")
    sys.exit(1 if failed else 0)

# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/logos_field.py | created (phase 1 of the LOGOS field, restart exception on John's word): assemble a field file from the family map and bond reading, ids matched by role, unmatched kept in the emergent slot; reference and schema checks
