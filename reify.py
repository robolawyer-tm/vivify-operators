"""
reify — FABRIC inverse pass: JSON inference → regenerated text

The vivify pipeline moves from language to structure: raw text enters, keywords
and clumps emerge, the inference is filed into a category tree, and tension
is scored over the operator coordinates. reify runs that process in reverse. It
takes a stored inference — already compressed into left_keywords, clumps,
category_paths, and its tension block — and asks the Claude API to reconstruct the
analog original: the felt thought the structure was built from.

This is not summarization or paraphrase. The model is instructed to speak from
inside the meaning, not about it.

Tension shapes the output, but NOT in the way this file claimed until 2026-09-19.
The old prompt described tension_score as "how far left and right keyword sets
diverge" and told the model to lean into that gap. That was the lexical score,
dead since 2026-07-13, and the number now carries a different meaning entirely:

  predicted   the operators' judgment of UN-TRUTH — the resonance surface vs
              underlying gap (illusion) blended with conflict alarms. High means
              the text presented one thing while something else sat underneath.
  confirmed   the same un-truth measured against the record, from claimed-vs-
              actual discrepancies. Only present on calibration material.
  None        unmeasured. NOT low, NOT sincere. Absence of a measurement.

So a high-tension reconstruction should keep the doubleness the original had —
surface intact, the underneath showing through — rather than lean into a
keyword-overlap gap that no longer exists. calibration_delta is deliberately NOT
sent: it measures operator error, not anything about the felt thought.

Three modes:

  single
    Reconstructs prose from one inference. The model receives left_keywords, clumps,
    and a slice of category_paths, plus the tension score. Output is a short
    preamble, then 3-5 first-person blocks of one claim sentence plus supporting
    bullets. Use this to test whether vivify actually captured what was meant — if
    the reconstruction feels foreign, the keywords drifted.

All three modes keep their blocks at the level of the record (GROUNDING_RULE: no
invented names, numbers, places or scenes) and open with a preamble (PREAMBLE_RULE)
written for a reader who
knows the subject but not this process: what the passage is and how it was made,
in plain words. The blocks after it still speak from inside the meaning. The
domain voice therefore carries a preamble into discovery.jsonld when
build_index.py --voices runs.

  synthesize
    Takes two inference files and generates a single passage that holds both
    simultaneously. Not alternating, not summarizing — finding the place where they
    are the same thought. If the two inferences pull in different directions the
    model writes from that tension. Use this to discover connections the corpus
    has not yet made explicit.

  voice
    Walks an entire category directory and generates a passage that speaks for the
    whole category — a distillation of what all its inferences are reaching toward
    together. This is the most generative mode: the emergent category tree, built
    by co-occurrence across the full corpus, becomes the source material for new
    prose that could not have come from any single inference.

Options:
  --dry-run    Print the full prompt without calling the API. No billing. Use this
               to inspect what the model will receive before committing to a call.
  --dir        Inferences directory (default: inferences). Used with --voice.

Usage:
  python3 reify.py <path/to/inf_XXX.json>
  python3 reify.py --synthesize <path/to/inf_A.json> <path/to/inf_B.json>
  python3 reify.py --voice <category/path>
  python3 reify.py --dry-run <path/to/inf_XXX.json>
  python3 reify.py --dir <inferences_dir> --voice <category/path>
"""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib"))
from vivify_core import read_json, resolve_model, llm_call
from category_index import ids_for_path, load_by_id


# Shared by all three prompts. The output is read by people who know the subject
# but not this process, so it opens by saying what the passage is and how it was
# made. The blocks still speak from inside the meaning; only the preamble may
# describe the process, and only in plain words.
PREAMBLE_RULE = """- Begin with a PREAMBLE: one short paragraph of 2-4 sentences, before the first
  block, separated from it by a blank line. Write it for a reader who knows the
  subject well but has never seen this process.
  - Say what the passage is: a reconstruction of {what}, not the original words.
  - Say plainly how it was made: the original text was reduced to a structured
    record of its meaning, and this passage was regenerated from that record
    alone, without access to the text.
  - It may say what such a reconstruction is useful for and what it cannot show.
  - Use a neutral voice; the blocks that follow stay in first person.
  - Do not add claims the blocks do not make, do not summarize or conclude, and do
    not use internal terms (keywords, clumps, categories, coordinates, tension,
    pipeline, JSON).
"""

# Shared by all three prompts. The record holds abstract meanings, not scenes, and
# a first live run (Sutton, 2026-10-07) showed the model filling the gap with
# confident inventions — a beard, a one-man show-up "under headlights", a lone
# reporter — several contradicting the case. Readers who know the subject catch
# those at once and stop trusting the rest, so the blocks stay at the record's level.
GROUNDING_RULE = """- Stay at the level of the record. Do not invent concrete particulars it does
  not contain: no physical descriptions, numbers, names, dates, documents, places,
  or specific scenes and events. Say what happened in kind ("the identification
  was made under suggestive conditions"), never as an invented scene.
"""


# Judgements stay with whoever made them, and nothing is put in anyone's mouth. Voice chain 01
# (2026-12-20, scored blind by Codex): codes about belief and weight came back as findings ("the
# court disbelieved her"), and nearly every rebuild added a quotation, interview, report or decision
# the record lacks. John approved this rule the same day.
JUDGEMENT_RULE = """- When the record says how someone's word or conduct was judged (believed, doubted,
  given weight, set aside, influenced, alienated, strategic), say who judged it and that
  the record says so ("the court set his wish aside as possibly strategic"); never state
  it as a fact about the person, and never add a judgement the record does not contain.
  Where the record does not say how a word was received, say that it does not say.
- Never invent a quotation, an interview, a hearing, testimony, a report, a file or a
  decision. Quote only words the record gives as words; otherwise say what was said in kind.
"""


def _shared_rules(what):
    """The grounding and judgement rules plus a preamble rule naming what the passage reconstructs."""
    return GROUNDING_RULE + JUDGEMENT_RULE + PREAMBLE_RULE.format(what=what)

REIFY_PROMPT = """You are the inverse pass of a vivify pipeline.

You will receive a structured inference: left_keywords (felt semantic meaning),
clumps (grouped keyword clusters), category_paths (emergent filing), and a
tension block.

Your task is to reconstruct the felt thought — the analog original — from this
structure. Do not explain the keywords. Do not describe what the pipeline did.
Speak from inside the meaning, not about it.

Rules:
- Write in first person, direct voice
- If the inference records who tells the account (a narrator or voice), the first person is
  that teller and no one else. If it records that the child is heard in their own words,
  the child speaks as the child; never give the child's words or wishes to a parent, a
  judge or another adult, and never let an adult narrate what the record gives the child to say
- Do not mention keywords by name — let them shape the prose, not appear in it
- Do not reference the pipeline, categories, or JSON
- The tension block measures UN-TRUTH, not keyword overlap:
  - "predicted" (0-1) is how far the text's surface stood apart from what was
    underneath it. High means the original said one thing and meant, or was, another.
    Reconstruct that doubleness — let the surface stand while the underneath shows
    through it. Do not resolve the gap and do not announce it.
  - "confirmed" (0-1) is the same distance measured against the record rather than
    inferred. When present and high, the gap is established fact, not suspicion;
    write with that footing.
  - null, or a missing tension block, means UNMEASURED. It does not mean low, and
    it does not mean the thought was sincere. Write without leaning either way.
- Output format: a series of sentence+bullets constructs. Each block is one
  direct claim sentence (active voice, 25 words max), followed by 3-5 bullet
  points that each expand a distinct angle — evidence, example, or constraint.
  No concluding statements. No bullets that restate the opener.
- Produce 3-5 such blocks. Each block covers a distinct facet of the felt meaning.
{preamble}
Inference:
"""

SYNTHESIZE_PROMPT = """You are the synthesis pass of a vivify pipeline.

You will receive two structured inferences. Each has left_keywords capturing its
felt meaning and clumps grouping those keywords. Your task is to generate output
that holds both inferences simultaneously — not alternating between them, not
summarizing them, but finding the place where they are the same thought.

Rules:
- Write in first person, direct voice
- Do not mention keywords by name
- Do not reference the pipeline, categories, or JSON
- If the two inferences pull in different directions, find the tension and write from it
- Output format: a series of sentence+bullets constructs. Each block is one direct
  claim sentence (active voice, 25 words max) followed by 3-5 bullets expanding
  distinct angles. Produce 3-5 blocks. The synthesis should feel inevitable, not constructed.
{preamble}
Inference A:
{inf_a}

Inference B:
{inf_b}
"""

VOICE_PROMPT = """You are the category voice pass of a vivify pipeline.

You will receive a set of inferences that share a category. Each has left_keywords
capturing its felt meaning. Your task is to speak for the whole category — a
distillation of what all these inferences are reaching toward together.

Rules:
- Write in first person, direct voice
- Do not mention keywords by name
- Do not reference the pipeline, categories, or JSON
- This is not a summary — it is a synthesis. Find the irreducible core.
- Output format: a series of sentence+bullets constructs. Each block is one direct
  claim sentence (active voice, 25 words max) followed by 3-5 bullets expanding
  distinct angles. Produce 3-5 blocks.
{preamble}
Category: {category}

Inferences:
{inferences}
"""


def _tension_for_prompt(inference):
    """The tension the model should see: predicted and confirmed only.

    - calibration_delta is withheld deliberately. It is predicted minus confirmed,
      a measure of how far the OPERATORS were off — a fact about the instrument,
      not about the felt thought. Sending it invites the model to dramatise the
      pipeline's own error as if it were something the original text contained.
    - Absent stays absent. A missing block reads as unmeasured in the prompt, which
      is what it is; filling it with 0.0 would tell the model the thought was plain.
    """
    t = inference.get("tension")
    if isinstance(t, dict):
        out = {k: t.get(k) for k in ("predicted", "confirmed") if t.get(k) is not None}
        return out or None
    legacy = inference.get("tension_score")
    return {"predicted": legacy} if legacy is not None else None


PRIVATE_PARTS = {"private", "private_field"}   # folders that hold unpublished material
PRIVATE_DOMAINS = {"private"}                   # as build_index.py: never published


def path_is_private(path):
    """True if the path lies under a folder that holds unpublished material."""
    return any(part in PRIVATE_PARTS for part in Path(path).resolve().parts)


def call_api(prompt, dry_run=False, sensitive=False):
    if dry_run:
        print("[dry-run] prompt:\n")
        print(prompt)
        sys.exit(0)
    # The anthropic SDK needs an API key this box does not have, and it bypassed the
    # privacy gate entirely — reify was the last caller still on that path after
    # vivify.py was migrated off it. llm_call resolves the same capability, dispatches
    # through the claude CLI, enforces the gate, and strips markdown fences.
    # Published material (the domain voices that become discovery.jsonld's public
    # descriptions) goes with sensitive=False, as before. Material from a private
    # folder or domain is sensitive, so it goes through the privacy gate.
    return llm_call(prompt, capability="prose_reconstruction", sensitive=sensitive)


def reify_single(inference, dry_run=False, sensitive=False):
    """Reconstruct prose from a single inference's structure."""
    payload = {
        "left_keywords": inference.get("left_keywords", []),
        "clumps": inference.get("clumps", {}),
        "category_paths": inference.get("category_paths", [])[:4],
        "tension": _tension_for_prompt(inference)
    }
    prompt = (REIFY_PROMPT.replace("{preamble}", _shared_rules("one thought"))
              + json.dumps(payload, indent=2))
    return call_api(prompt, dry_run=dry_run, sensitive=sensitive)


def reify_synthesize(inf_a, inf_b, dry_run=False, sensitive=False):
    """Generate text holding two inferences simultaneously."""
    def slim(inf):
        return {
            "left_keywords": inf.get("left_keywords", []),
            "clumps": inf.get("clumps", {}),
            "tension": _tension_for_prompt(inf)
        }
    prompt = SYNTHESIZE_PROMPT.format(
        preamble=_shared_rules("two related thoughts read together"),
        inf_a=json.dumps(slim(inf_a), indent=2),
        inf_b=json.dumps(slim(inf_b), indent=2)
    )
    return call_api(prompt, dry_run=dry_run, sensitive=sensitive)


def reify_voice(category, inferences_dir="inferences", dry_run=False):
    """Generate text that speaks for an entire category, read from the index."""
    index = read_json(Path(inferences_dir) / "index.json", missing_ok=True)
    ids = ids_for_path(index, category)
    if not ids:
        raise ValueError(f"No inferences indexed under category: {category}")

    inferences = []
    for inf_id in ids:
        inf = load_by_id(inferences_dir, inf_id)
        if inf:
            inferences.append({
                "id": inf["id"],
                "left_keywords": inf.get("left_keywords", []),
                "clumps": inf.get("clumps", {}),
                "tension": _tension_for_prompt(inf)
            })

    if not inferences:
        raise ValueError(f"Indexed ids for {category} not found in storage")

    prompt = VOICE_PROMPT.format(
        preamble=_shared_rules("what a group of related thoughts share"),
        category=category,
        inferences=json.dumps(inferences, indent=2)
    )
    sensitive = (path_is_private(inferences_dir)
                 or category.strip("/").split("/")[0] in PRIVATE_DOMAINS)
    return call_api(prompt, dry_run=dry_run, sensitive=sensitive)


def reify_domain_voice(inferences_dir, domain_name=None, dry_run=False):
    """Generate one voice for an entire domain — synthesizes all its inferences.

    Unlike reify_voice (a single category path), this speaks for the whole domain
    by loading every inference directly under the domain dir. Used to populate the
    domain descriptions in the JSON-LD discovery surface.
    """
    d = Path(inferences_dir)
    domain_name = domain_name or d.name

    inferences = []
    # rglob, not glob: only `field` stores its inferences flat. logos, pillars and
    # claude_code_sessions use seed/sub nesting, so a direct-children glob found
    # nothing and raised "No inferences found" for three of the four domains — which
    # is why no index has ever carried a voice for them. Same bug, and same fix, as
    # build_index.discover_domains (77f0d2e).
    for path in d.rglob("inf_*.json"):
        inf = read_json(path)
        if inf:
            inferences.append({
                "id": inf["id"],
                "left_keywords": inf.get("left_keywords", []),
                "clumps": inf.get("clumps", {}),
                "tension": _tension_for_prompt(inf)
            })

    if not inferences:
        raise ValueError(f"No inferences found in {d}")

    prompt = VOICE_PROMPT.format(
        preamble=_shared_rules("what a whole body of related thoughts share"),
        category=domain_name,
        inferences=json.dumps(inferences, indent=2)
    )
    sensitive = path_is_private(d) or domain_name in PRIVATE_DOMAINS
    return call_api(prompt, dry_run=dry_run, sensitive=sensitive)


def usage():
    print(__doc__)
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--synthesize", action="store_true")
    parser.add_argument("--voice", metavar="CATEGORY")
    parser.add_argument("--dir", default="inferences")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("-h", "--help", action="store_true")
    args = parser.parse_args()

    if args.help:
        usage()

    dry_run = args.dry_run
    sensitive = (any(path_is_private(p) for p in args.paths)
                 or (bool(args.voice) and path_is_private(args.dir)))

    if args.voice:
        text = reify_voice(args.voice, inferences_dir=args.dir, dry_run=dry_run)
        print(f"[voice: {args.voice}]\n")
        print(text)
        return

    if args.synthesize:
        if len(args.paths) != 2:
            print("Error: --synthesize requires exactly two inference paths.")
            usage()
        inf_a = read_json(args.paths[0])
        inf_b = read_json(args.paths[1])
        if not inf_a or not inf_b:
            print("Error: could not read one or both inference files.")
            sys.exit(1)
        text = reify_synthesize(inf_a, inf_b, dry_run=dry_run, sensitive=sensitive)
        print(f"[synthesis: {inf_a['id']} + {inf_b['id']}]\n")
        print(text)
        return

    if len(args.paths) == 1:
        inf = read_json(args.paths[0])
        if not inf:
            print(f"Error: could not read {args.paths[0]}")
            sys.exit(1)
        text = reify_single(inf, dry_run=dry_run, sensitive=sensitive)
        print(f"[reify: {inf['id']}  tension: {_tension_for_prompt(inf) or 'unmeasured'}]\n")
        print(text)
        return

    usage()


if __name__ == "__main__":
    main()

# llm: claude-sonnet-4-6 | 2026-04-17 | repos/vivify-inferences/reify.py | created — inverse pass, JSON inference → prose via Claude API; single/synthesize/voice modes
# llm: claude-sonnet-4-6 | 2026-04-21 | repos/vivify-inferences/reify.py | updated all three prompts — output format changed to series of sentence+bullets constructs
# llm: claude-sonnet-4-6 | 2026-04-27 | repos/vivify-inferences/reify.py | replaced hardcoded model string with resolve_model("prose_reconstruction")
# llm: claude-opus-4-8 | 2026-06-28 | repos/vivify-operators/reify.py | ported index-based reify_voice + added reify_domain_voice (kept operators anthropic-SDK call_api)

# llm: claude-opus-5 | 2026-09-15 | repos/vivify-operators/reify.py | reify_domain_voice rglobs the domain: a direct-children glob raised "No inferences found" for every nested domain (logos, pillars, claude_code_sessions), so --voices could only ever work for flat `field`

# llm: claude-opus-5 | 2026-09-15 | repos/vivify-operators/reify.py | call_api goes through llm_call (claude CLI + privacy gate) instead of the anthropic SDK, which could not authenticate on this box and bypassed the gate — the last caller left on that path

# llm: claude-opus-5 | 2026-09-19 | repos/vivify-operators/reify.py | the prompt described tension as left/right keyword divergence and told the model to lean into that gap — dead since the 2026-07-13 rewire, and this is an executable instruction, not a doc; now sends predicted/confirmed with their real meaning, withholds calibration_delta as an instrument fact, and makes unmeasured explicit instead of readable as low
# llm: claude-opus-5-5 | 2026-10-07 | repos/vivify-operators/reify.py | PREAMBLE_RULE added to all three prompts (single, synthesize, voice + domain voice): a 2-4 sentence plain-language opener for a subject expert new to the process, saying what the passage is and how it was made; blocks unchanged; docstring updated
# llm: claude-opus-5-5 | 2026-10-07 | repos/vivify-operators/reify.py | GROUNDING_RULE added to all three prompts via _shared_rules(): blocks may not invent particulars (descriptions, numbers, names, dates, documents, places, scenes) the record lacks — first live Sutton run invented several that contradicted the case
# llm: claude-opus-5-5 | 2026-10-30 | repos/vivify-operators/reify.py | read_json(..., missing_ok=True) where a missing file means empty (read_json now raises by default)
# llm: claude-opus-5-5 | 2026-12-08 | vivify-operators/reify.py | REIFY_PROMPT: first person is the recorded teller; the child's own words stay the child's (round trip lost the child's voice to a parent or judge in 7-9 of 23, Codex-scored)
# llm: claude-opus-5-5 | 2026-12-20 | repos/vivify-operators/reify.py | JUDGEMENT_RULE added to all reify passes via _shared_rules(): judgements stay with whoever made them (said as what the record shows), and no invented quotations, interviews, hearings, testimony, reports, files or decisions; from voice chain 01, on John's word
# llm: claude-opus-5-5 | 2026-12-22 | vivify-operators/reify.py | material from a private folder or domain goes through the privacy gate (sensitive=True); published material unchanged; restart exception on John's word, found by Gemini (AI Studio)
