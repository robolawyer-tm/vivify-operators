#!/usr/bin/env python3
"""
family_map_operator.py — the family map: which circle each person sits in, and who moved

Reads an account and records two things the other operators drop: every person in it,
by role, with the circle of the child's life they sat in before the events and at the
end; and every move of home, with who moved, who made it happen and what became of it.
Attaches a top-level family_map block to the inference JSON.

Demanded by the field, not theory first: the readings-only round trip on 23 public
family accounts (depth cameos, 2026-12-04) lost kin roles in 9 of 17 accounts
that named them and lost or blurred who moved in 8 of 14, while force and outcome came
back in 19 of 23 and 17 of 21. The SIN'98 tests (2026-12-03) found the same two things
carry weight in survey width: distance thins contact, and the wider family follows the
child's residence.

- Circles are LOGOS's own social layers (pillars/logos/logos_social_v01.json: intimate 5,
  sympathy_group 15, village 150), placed around the child the account is about, plus
  institution for people present by office (structural_operator's institution layer).
  No new taxonomy: the circle is where the person sits in the child's life, not a kin type
- Kin roles stay in the text's own words (role), never mapped to a kin vocabulary
- Before and after are read separately: a parent going from intimate to sympathy_group is
  the loss the family-court goal is about, and a single circle would hide it
- Moves keep made_by in bond_operator's vocabulary, so the two can be read together
- main_move is DERIVED in code (the earliest move in the family's chronology), not asked:
  bond_operator found a model handed its one summary value to the last procedural act
- voice (narrator, child_heard, child_words): the round trip's clearest remaining loss was the
  child's own voice passing to a parent or a judge (Codex blind scoring rt_001, 2026-12-08)
- made_by for a proposed move is who proposed it; the institution's answer is outcome (Codex
  map check fm_002 split 75% on exactly this)
- Roles only, never names (the source's anonymisation holds)
- Each person gets an id derived in code from the role (never asked of the model), unique within
  one reading; the same role words give the same id, but a rerun can word a role differently, so
  ids do not link people across runs or readers (about 18% of people changed wording between two
  runs, 2026-12-20); focal_id is the person the map labels "focal child"
- movers: each move names its movers exactly as the people list writes them, so the LOGOS field
  never has to guess who moved from free text (Codex review, 2026-12-20: "mother with the focal
  child" had been read as the child moving); a parent moving with the child is the mover and
  with_child is true; match_people() reads older free-text moves by whole words only
- exit_reason for anyone gone at the end: died, cut_off, removed_for_safety, unstated. Restoration
  is possible after cut_off, not after a death, and is not the aim after removal for safety; the
  prize needs the difference (dimension design draft, 2026-12-12; values agreed by John 2026-12-20)
- One draw (call_and_validate): the lists do not vote by mode; voting is deferred until a
  measure for list agreement exists. Out-of-set values are kept and named in
  _off_vocabulary (record, don't forbid)

_src: reify round trip on 23 depth cameos (2026-12-04); SIN'98 S1-S3 (2026-12-03)
"""

import sys
import re
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib"))
from vivify_core import read_json, attach_text, write_json, call_and_validate, LLMUnavailable

CIRCLES = ("intimate", "sympathy_group", "village", "institution", "gone", "unstated")
MADE_BY = ("institution", "members", "one_member", "others")
OUTCOME = ("allowed", "refused", "reversed", "pending", "not_before_institution", "unstated")
CHILD_VIEW = ("wanted", "opposed", "mixed", "unstated")
CHILD_HEARD = ("direct", "reported", "none")
EXIT_REASON = ("died", "cut_off", "removed_for_safety", "unstated")

PROMPT = """You are drawing the family map of one account: who is in the child's life, how close,
and who moved.

The account is about a child or children (if several, the one the account follows most:
the focal child). Refer to people by role only (mother, father, stepmother, maternal
grandmother, older half-brother, the child's lawyer), never by name or initials.

people — EVERY person the text mentions in the child's life, including the focal child,
family, the wider family, people known through the community, and people present by
office. For each, the circle of the child's life they sat in, read separately for
before the events the text is about and at its end:
  intimate        — lives with the child, or cares for the child most days
  sympathy_group  — close to the child but not in daily life (a parent living elsewhere
                    with regular contact, grandparents, siblings in another home)
  village         — known through the child's community (school, neighbours, church, sport)
  institution     — present by office (judge, lawyer, social worker, assessor, police)
  gone            — no longer in the child's life at all (contact ended, died, cut off)
  unstated        — the text does not show it
Put each person where the text shows them, whatever their kin role: a grandparent who
raises the child is intimate; a parent with no contact is gone.
For each person whose circle at the end is gone, say why, as the text shows it:
  died                — the person has died
  cut_off             — the person is alive, but contact ended or was stopped
  removed_for_safety  — the person was kept away to protect the child
  unstated            — the text does not say why

moves — every move of home in the text, in the order it happened in the family's life:
  order       — 1, 2, 3 ... in the family's own chronology
  movers      — the people who moved, each written EXACTLY as their role appears in your people
                list; a parent moving with the focal child is listed, with with_child true; the
                focal child moving alone or to someone else's home lists the focal child
  with_child  — true if the focal child moved with them, false if not
  from_to     — where from and to, in the text's own words, or "unstated"
  distance    — the distance or travel time as the text gives it, or "unstated"
  made_by     — who made the move happen, or for a move that was only proposed, who proposed
                it (what the institution did with it goes in outcome, not here):
                one_member  — one member of the family, on their own
                members     — family members together, by agreement
                institution — a court or agency, by its decision or permission
                others      — someone outside the family and the institution (an employer,
                              the military, a landlord), including a posting or transfer
  outcome     — what became of the move, if it came before an institution:
                allowed | refused | reversed | pending | not_before_institution | unstated
  child_view  — what the focal child wanted about this move: wanted | opposed | mixed | unstated
  words       — a short quote from the text

voice — who tells the account, and how the focal child is heard in it:
  narrator    — the role of the person telling it (the court, the focal child, a parent, a
                researcher, a sibling), as the text shows it
  child_heard — direct   : the focal child's own words are given (quoted or first person)
                reported : the child's views are given only through someone else (a report, a
                           lawyer, a judge, a parent)
                none     : the child's views do not appear
  child_words — the child's own words, a short quote, or "none"

Text:
{text}

Return ONLY valid JSON:
{{
  "focal_child": "<role, e.g. 'daughter aged 13'>",
  "people": [{{"role": "<role>", "before": "<circle>", "after": "<circle>",
              "exit_reason": "<died|cut_off|removed_for_safety|unstated, only when after is gone>",
              "words": "<short quote>"}}],
  "moves": [{{"order": <n>, "movers": ["<role exactly as in people>"], "with_child": <true|false>, "from_to": "<words>",
             "distance": "<words>", "made_by": "<one_member|members|institution|others>",
             "outcome": "<allowed|refused|reversed|pending|not_before_institution|unstated>",
             "child_view": "<wanted|opposed|mixed|unstated>", "words": "<quote>"}}],
  "voice": {{"narrator": "<role>", "child_heard": "<direct|reported|none>", "child_words": "<quote or none>"}},
  "rationale": "<one sentence: how the map changed between before and after>",
  "confidence": <0.0-1.0>
}}
"""


def _off(rec, enums):
    """Names of fields whose value is present but outside its set (kept, not dropped)."""
    return [k for k, allowed in enums.items() if rec.get(k) is not None and rec[k] not in allowed]


def person_id(role, taken: set) -> str:
    """A stable id from the role: lower case, words joined by '_', starting with a letter;
    a repeat of the same role gets _2, _3 ... Derived in code, never asked of the model."""
    base = re.sub(r"[^a-z0-9]+", "_", str(role or "").lower()).strip("_") or "person"
    if not base[0].isalpha():
        base = "p_" + base
    pid, n = base, 1
    while pid in taken:
        n += 1
        pid = f"{base}_{n}"
    taken.add(pid)
    return pid


def focal_person(ppl: list):
    """The id of the person the map marks as the focal child: the draws label that role
    "focal child (daughter aged 13)" or "older son (focal child)". None when there is none."""
    for p in ppl:
        if re.search(r"focal child", str(p.get("role") or ""), re.IGNORECASE):
            return p.get("id")
    return None


def _norm(text) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip().lower()).replace("\u2019", "'")


def _aliases(role) -> set:
    """A role and its core without parentheses: 'grandfather (adoptive father)' -> also 'grandfather'."""
    r = _norm(role)
    core = re.sub(r"\s*\([^)]*\)\s*", " ", r).strip()
    return {a for a in (r, core) if a}


def match_people(text, ppl: list) -> list:
    """Every person a free-text mention names, in the order they appear.

    Whole words only ('grandfather' never matches 'father'); the longest name is taken first and
    each stretch of text names one person ('father's new partner' is not also 'father'); a name
    followed by "'s" is someone else's relation, not the person ('the paternal grandmother's home'
    is a place, 'the mother's father' is not the mother); "focal child" names the focal child.
    Nothing is guessed: a mention that names no listed role gives an empty list, and words two
    people share name neither of them."""
    t = " " + _norm(text) + " "
    if not t.strip():
        return []
    owners = {}
    for p in ppl:
        for a in _aliases(p.get("role")):
            owners.setdefault(a, set()).add(p.get("id"))
    # words shared by two people name neither: the mention is ambiguous and is not resolved
    cands = [(a, next(iter(ids))) for a, ids in owners.items() if len(ids) == 1]
    fp = focal_person(ppl)
    if fp:
        cands += [("focal child", fp), ("focal children", fp)]
    cands.sort(key=lambda c: -len(c[0]))
    taken, hits = [], []
    for alias, pid in cands:
        pat = r"(?<![a-z0-9'])" + re.escape(alias) + r"(?!'s\b)(?![a-z0-9])"
        for m in re.finditer(pat, t):
            a, b = m.span()
            if any(s0 < b and a < e0 for s0, e0 in taken):
                continue
            if re.search(r"'s\s+$", t[:a]):          # 'the mother's father': a relation of someone else
                continue
            taken.append((a, b))
            hits.append((a, pid))
    out = []
    for _, pid in sorted(hits):
        if pid not in out:
            out.append(pid)
    return out


def match_role(text, ppl: list):
    """The one person a mention names: an exact role, or the single person match_people finds.
    None when the mention names nobody, or more than one person (an ambiguity is never resolved
    by guessing)."""
    t = _norm(text)
    if not t:
        return None
    for p in ppl:
        if _norm(p.get("role")) == t:
            return p.get("id")
    named = match_people(text, ppl)
    return named[0] if len(named) == 1 else None


def people(raw: list) -> list:
    """Person records: id, role, circle before and after, exit reason when gone, words;
    moved_out marks a person whose circle got further from the child (the loss the goal is
    about), never someone present by office."""
    rank = {c: i for i, c in enumerate(("intimate", "sympathy_group", "village", "institution", "gone"))}
    out, taken = [], set()
    for p in raw or []:
        if not isinstance(p, dict):
            continue
        rec = {"id": person_id(p.get("role"), taken)}
        rec.update({k: p.get(k) for k in ("role", "before", "after", "words")})
        if p.get("exit_reason") is not None or rec["after"] == "gone":
            rec["exit_reason"] = p.get("exit_reason")
            if rec["after"] == "gone" and rec["exit_reason"] is None:
                rec["exit_reason"] = "unstated"      # the draw gave no reason: recorded as such
                rec["_exit_reason_defaulted"] = True
        off = _off(rec, {"before": CIRCLES, "after": CIRCLES, "exit_reason": EXIT_REASON})
        if off:
            rec["_off_vocabulary"] = off
        b, a = rank.get(rec["before"]), rank.get(rec["after"])
        # a professional arriving or leaving is not a family bond lost (Codex check fm_002, 2026-12-08:
        # a contact supervisor leaving was flagged as moved out)
        rec["moved_out"] = (b is not None and a is not None and a > b
                            and "institution" not in (rec["before"], rec["after"]))
        out.append(rec)
    return out


def moves(raw: list) -> list:
    """Move records in the family's chronology; unordered moves sort last."""
    out = []
    for m in raw or []:
        if not isinstance(m, dict):
            continue
        rec = {k: m.get(k) for k in ("order", "who", "with_child", "from_to", "distance",
                                     "made_by", "outcome", "child_view", "words")}
        if isinstance(m.get("movers"), list):
            rec["movers"] = [str(x) for x in m["movers"] if x]
            if not rec["who"]:
                rec["who"] = ", ".join(rec["movers"])      # older readers of the map use who
        off = _off(rec, {"made_by": MADE_BY, "outcome": OUTCOME, "child_view": CHILD_VIEW})
        if rec["with_child"] is not None and not isinstance(rec["with_child"], bool):
            off.append("with_child")
        if off:
            rec["_off_vocabulary"] = off
        out.append(rec)
    return sorted(out, key=lambda r: r["order"] if isinstance(r.get("order"), int) else 10**6)


def main_move(mvs: list):
    """The earliest move in the family's chronology: the one the rest of the account
    usually follows from. None when the text shows no move."""
    return mvs[0] if mvs else None


def voice(raw) -> dict | None:
    """Who tells the account and how the focal child is heard (out-of-set child_heard kept and named)."""
    if not isinstance(raw, dict):
        return None
    rec = {k: raw.get(k) for k in ("narrator", "child_heard", "child_words")}
    off = _off(rec, {"child_heard": CHILD_HEARD})
    if off:
        rec["_off_vocabulary"] = off
    return rec


def mover_ids(mvs: list, ppl: list) -> None:
    """Give each move the ids of its movers, by the exact role the reading wrote; a mover that
    names no listed person is kept in _unmatched_movers, never guessed."""
    by_role = {}
    for p in ppl:
        by_role.setdefault(_norm(p.get("role")), []).append(p.get("id"))
    for m in mvs:
        if "movers" not in m:
            continue
        ids, loose, twice = [], [], []
        for r in m["movers"]:
            found = by_role.get(_norm(r), [])
            if not found and _norm(r) in ("focal child", "the focal child") and focal_person(ppl):
                found = [focal_person(ppl)]
            if len(found) == 1:
                ids.append(found[0])
            elif found:
                twice.append(r)                     # two people share these role words: not chosen
            else:
                loose.append(r)
        m["mover_ids"] = list(dict.fromkeys(ids))
        if loose:
            m["_unmatched_movers"] = loose
        if twice:
            m["_ambiguous_movers"] = twice


def parse(result: dict) -> dict:
    ppl = people(result.get("people"))
    mvs = moves(result.get("moves"))
    mover_ids(mvs, ppl)
    mm = main_move(mvs)
    return {
        "focal_child": result.get("focal_child"),
        "focal_id": focal_person(ppl) or match_role(result.get("focal_child"), ppl),
        "people": ppl,
        "moved_out": [p["role"] for p in ppl if p["moved_out"]],
        "moved_out_ids": [p["id"] for p in ppl if p["moved_out"]],
        "moves": mvs,
        "main_move": ({k: mm.get(k) for k in ("who", "with_child", "made_by", "outcome", "child_view")}
                      if mm else None),
        "voice": voice(result.get("voice")),
        "rationale": result.get("rationale"),
        "confidence": result.get("confidence"),
        "_model": result.get("_model"),
        "_src": ["Dunbar (LOGOS social layers)", "reify round trip 2026-12-04"],
        "_operator": "family_map_operator.py",
    }


def run(inference: dict) -> dict:
    text = inference.get("raw_text") or ""
    if not text.strip():
        return inference
    result = call_and_validate(PROMPT.format(text=text), "family_map",
                               capability="family_map_operator", sensitive=True)
    inference["family_map"] = parse(result)
    return inference


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tag an inference with its family map: circles and moves")
    parser.add_argument("file", nargs="?", help="inference JSON file")
    parser.add_argument("--dry-run", action="store_true", help="print result, do not write")
    args = parser.parse_args()

    path = Path(args.file) if args.file else None
    inference = read_json(path) if path else attach_text(json.load(sys.stdin))
    try:
        tagged = run(inference)
    except LLMUnavailable as e:
        print(f"LLM unavailable (quota/auth?): {e}", file=sys.stderr)
        sys.exit(3)

    if args.dry_run or not path:
        print(json.dumps(tagged, indent=2, ensure_ascii=False))
    else:
        write_json(path, tagged)
        fm = tagged.get("family_map") or {}
        mm = fm.get("main_move") or {}
        print(f"family_map: people={len(fm.get('people', []))} moved_out={fm.get('moved_out')} "
              f"moves={len(fm.get('moves', []))} main_move={mm.get('who')}/{mm.get('made_by')}/{mm.get('outcome')}")

# llm: claude-opus-5-5 | 2026-12-06 | vivify-operators/family_map_operator.py | created: family circle (before/after, LOGOS layers) and who-moved coordinates, demanded by the reify round trip
# llm: claude-opus-5-5 | 2026-12-08 | vivify-operators/family_map_operator.py | moved_out excludes people present by office before or after (Codex check fm_002)
# llm: claude-opus-5-5 | 2026-12-08 | vivify-operators/family_map_operator.py | voice block (narrator, child_heard, child_words); made_by for a proposed move = proposer; postings = others
# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/family_map_operator.py | phase 1 of the LOGOS field (restart exception, John 2026-12-20): person ids derived in code from roles, focal_id, moved_out_ids, exit_reason for anyone gone (died, cut_off, removed_for_safety, unstated)
# llm: claude-opus-5-5 | 2026-12-20 | vivify-operators/family_map_operator.py | phase 1 finished after Codex's review (John: yes): moves name movers exactly as listed (prompt), mover_ids by exact role; match_people whole-word, longest-first, possessive-aware, no guessing; match_role single or None; focal by label first; ids documented as not stable across runs
