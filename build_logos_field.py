#!/usr/bin/env python3
"""
build_logos_field.py — generate the LOGOS field schemas from the operators' own vocabulary.

A LOGOS field file describes one account as people (by id and role), the bonds between pairs
of them, the events on those bonds, moves of home, the focal child's voice and, later, the
acts people hold. Every reading can then attach to the person or pair it is about.

- Every value list is read from config/coordinates.json or imported from the operators'
  own constants (family_map_operator.py, bond_operator.py), never typed here, so the schema
  cannot drift from the code
- PROPOSED holds vocabularies no operator reads yet (care, credibility, people as groups);
  they are marked as proposed in the schema and move into an operator only when one is built
- Two schemas from one source: the full one (any field, LOGOS per act) and the family-court-now
  one (no groups, no per-act LOGOS, no conflict vocabulary, which is not kept)
- Strict on values, open on keys in one named place: every object has an "emergent" slot
- Started from ChatGPT's build_logos_schema.py (2026-12-11), adopted and extended on John's word
  (2026-12-20); the design notes are kept with the project drafts

Usage:
  python3 build_logos_field.py            write config/logos_field.schema.json and
                                          config/logos_field_now.schema.json
  python3 build_logos_field.py --check    exit 1 if either file differs from a fresh build
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib"))
import family_map_operator as fm
import bond_operator as bo

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config"
OUT_FULL = CONFIG / "logos_field.schema.json"
OUT_NOW = CONFIG / "logos_field_now.schema.json"

# Vocabularies that live in operator code, imported so they cannot drift.
CODE_ENUMS = {
    "family_map": {
        "circle": fm.CIRCLES,
        "made_by": fm.MADE_BY,
        "outcome": fm.OUTCOME,
        "child_view": fm.CHILD_VIEW,
        "child_heard": fm.CHILD_HEARD,
        "exit_reason": fm.EXIT_REASON,
    },
    "bond_event": {
        "made_by": bo.EVENT_ENUMS["made_by"],
        "reported_by": bo.EVENT_ENUMS["reported_by"],
        "effect": bo.EVENT_ENUMS["effect"],
    },
}

# Proposed vocabularies: no operator reads these yet.
PROPOSED = {
    "person": {"kind": ("person", "group")},
    "care": {"state": ("carried", "promised_not_carried", "refused", "not_needed", "unstated")},
    "credibility": {"given": ("believed", "partly_believed", "disbelieved", "not_asked", "unstated")},
}

# Left out of the family-court-now schema: not kept (blind check fell short, 2026-12-08).
NOT_KEPT_PREFIXES = ("conflict.",)

GRADE = {"type": "number", "minimum": 0, "maximum": 1}
EMERGENT = {
    "type": "object",
    "description": "Open slot: structure not yet in the vocabulary grows here, by key; "
                   "the evolution loop turns what recurs into a dimension.",
}


def enum_defs(spec, now):
    """One $def per operator enum, named <operator>.<field>; proposed ones say so."""
    defs = {}
    for op, block in spec.get("operators", {}).items():
        for field, values in block.get("enums", {}).items():
            d = {"enum": list(values)}
            if field in block.get("nullable", []):
                d = {"enum": list(values) + [None]}
            defs[f"{op}.{field}"] = d
        for field, values in block.get("enum_maps", {}).items():
            defs[f"{op}.{field}"] = {"enum": list(values)}
    for op, block in CODE_ENUMS.items():
        for field, values in block.items():
            defs[f"{op}.{field}"] = {"enum": list(values)}
    for op, block in PROPOSED.items():
        for field, values in block.items():
            defs[f"{op}.{field}"] = {"enum": list(values),
                                     "description": "PROPOSED: not in any operator yet"}
    if now:
        defs = {k: v for k, v in defs.items() if not k.startswith(NOT_KEPT_PREFIXES)}
    return defs


def ref(name):
    return {"$ref": f"#/$defs/{name}"}


def obj(props, required=()):
    """Strict object: known keys only, plus the emergent slot."""
    props = dict(props)
    props["emergent"] = ref("emergent")
    return {"type": "object", "properties": props, "required": list(required),
            "additionalProperties": False}


def ids(min_items=0, max_items=None):
    d = {"type": "array", "items": ref("id"), "uniqueItems": True}
    if min_items:
        d["minItems"] = min_items
    if max_items:
        d["maxItems"] = max_items
    return d


def build(spec, now=False):
    cap = spec.get("_max_string_len", 600)
    text = {"type": "string", "maxLength": cap}
    defs = enum_defs(spec, now)
    defs["grade"] = GRADE
    defs["text"] = text
    defs["id"] = {"type": "string", "pattern": "^[A-Za-z][A-Za-z0-9_-]*$"}
    defs["emergent"] = EMERGENT

    # ground: every move of home; movers are named by the reading from its own people list; an
    # older reading gives only the people its words name (named), never a guessed mover
    move = obj({
        "order": {"type": "integer", "minimum": 1},
        "movers": ids(min_items=1),
        "named": ids(min_items=1),
        "who_words": text,
        "with_child": {"type": "boolean"},
        "from_to": text,
        "distance": text,
        "made_by": ref("family_map.made_by"),
        "outcome": ref("family_map.outcome"),
        "child_view": ref("family_map.child_view"),
        "words": text,
    }, required=("order", "made_by"))
    move["anyOf"] = [{"required": ["movers"]}, {"required": ["named"]}]
    defs["move"] = move

    # kin: people by id and role, in circles before and after; a gone person has an exit reason
    person_props = {
        "id": ref("id"),
        "role": text,
        "before": ref("family_map.circle"),
        "after": ref("family_map.circle"),
        "exit_reason": ref("family_map.exit_reason"),
        "words": text,
    }
    if not now:
        person_props["kind"] = ref("person.kind")
    person = obj(person_props, required=("id", "role", "before", "after"))
    person["if"] = {"properties": {"after": {"const": "gone"}}, "required": ["after"]}
    person["then"] = {"required": ["exit_reason"]}
    defs["person"] = person

    # care: who looks after whom, and does it arrive (proposed)
    defs["care"] = obj({
        "from": ref("id"),
        "to": ref("id"),
        "state": ref("care.state"),
        "words": text,
    }, required=("from", "to", "state"))

    # kin: a bond joins two people; care runs along it; a third person may carry the tie
    defs["bond"] = obj({
        "id": ref("id"),
        "between": ids(min_items=2, max_items=2),
        "standing": ref("bond.standing"),
        "hazard": ref("bond.hazard"),
        "registered": ref("bond_registered.registered"),
        "care": {"type": "array", "items": ref("care")},
        "carried_by": ids(),
    }, required=("id", "between", "standing"))

    defs["event"] = obj({
        "order": {"type": "integer", "minimum": 1},
        "bonds": ids(min_items=1),
        "what": text,
        "made_by": ref("bond_event.made_by"),
        "reported_by": ref("bond_event.reported_by"),
        "effect": ref("bond_event.effect"),
        "registered": ref("bond_registered.registered"),
        "via": ref("bond_via.via"),
        "tie_effects": {"type": "object", "propertyNames": {"pattern": "^[A-Za-z][A-Za-z0-9_-]*$"},
                        "additionalProperties": ref("bond_tie.effect")},
        "words": text,
    }, required=("order", "bonds", "what", "made_by", "effect"))

    # whose word counts: the credibility an act was given, and who weighed it (proposed)
    defs["credibility"] = obj({
        "given": ref("credibility.given"),
        "weighed_by": ref("id"),
        "words": text,
    }, required=("given",))

    # logos: one communication act held by people; the now-schema keeps only what family court needs
    act_props = {
        "id": ref("id"),
        "words": text,
        "held_by": ids(),
        "act_type": ref("act_type.act_type"),
        "credibility": ref("credibility"),
        "links": ids(),
    }
    if not now:
        act_props.update({
            "utility": ref("utility.utility"),
            "utility_secondary": ref("utility.secondary"),
            "transmission": ref("transmission.transmission"),
            "resonance": ref("resonance.resonance"),
            "authority": ref("authority.authority"),
            "social_field": obj({
                "grid": ref("grade"),
                "group": ref("grade"),
                "quadrant": ref("social_field.quadrant"),
            }, required=("grid", "group", "quadrant")),
            "structural": obj({
                "scale": ref("structural.scale"),
                "density": ref("structural.density"),
                "persistence": ref("structural.persistence"),
                "authority": ref("structural.authority"),
                "transmission": ref("structural.transmission"),
                "memory_channel": ref("structural.memory_channel"),
                "language_mode": ref("structural.language_mode"),
            }, required=("scale",)),
        })
    defs["act"] = obj(act_props, required=("id", "act_type"))

    scope = ("family court now: people, pairs, care and credibility; the eight logos dimensions "
             "stay per account, groups as actors wait, and conflict is left out (not kept)" if now
             else "any field: people and groups, pairs, care, credibility, and the eight logos "
             "dimensions per act")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": OUT_NOW.name if now else OUT_FULL.name,
        "title": "Logos field (family court now)" if now else "Logos field",
        "description": "Generated by build_logos_field.py from config/coordinates.json, the "
                       "operators' code constants and the PROPOSED vocabularies. Do not edit by "
                       "hand. Scope: " + scope + ". Strata: ground (moves), kin (people, bonds, "
                       "events), logos (acts).",
        "type": "object",
        "required": ["focal", "people"],
        "properties": {
            "focal": ref("id"),
            "voice": obj({"narrator": text, "child_heard": ref("family_map.child_heard"),
                          "child_words": text}),
            "ground": obj({"moves": {"type": "array", "items": ref("move")}}),
            "people": {"type": "array", "items": ref("person"), "minItems": 1},
            "bonds": {"type": "array", "items": ref("bond")},
            "events": {"type": "array", "items": ref("event")},
            "acts": {"type": "array", "items": ref("act")},
            "emergent": ref("emergent"),
        },
        "additionalProperties": False,
        "$defs": dict(sorted(defs.items())),
    }


def render(schema) -> str:
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def built():
    """Both schemas as text, freshly built from the current vocabulary."""
    spec = json.loads((CONFIG / "coordinates.json").read_text())
    return {OUT_FULL: render(build(spec, now=False)), OUT_NOW: render(build(spec, now=True))}


if __name__ == "__main__":
    fresh = built()
    if "--check" in sys.argv[1:]:
        stale = [p.name for p, t in fresh.items() if not p.exists() or p.read_text() != t]
        if stale:
            print(f"stale: {', '.join(stale)} (run build_logos_field.py)")
            sys.exit(1)
        print("both schemas match the vocabulary")
        sys.exit(0)
    for path, text in fresh.items():
        path.write_text(text)
        print(f"wrote {path.relative_to(ROOT)}")

# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/build_logos_field.py | created (phase 1 of the LOGOS field, restart exception on John's word): schemas generated from coordinates.json and the operators' constants, proposed vocabularies marked, family-court-now filter, emergent slot; from ChatGPT's build_logos_schema.py (2026-12-11)
# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/build_logos_field.py | after Codex's review (John: yes): moves carry movers or named people plus the words; events carry per-bond tie effects; voice keeps narrator and the child's words
