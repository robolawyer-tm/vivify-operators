#!/usr/bin/env python3
"""test_reify_privacy.py: reify sends private material through the privacy gate.

- path_is_private: a path under a folder named private or private_field
- call_api hands its flag to llm_call
- single and domain voice: private material is sensitive, published material is not
Run standalone: python3 tests/test_reify_privacy.py  (exit 0 = pass)
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

import reify

INF = {"id": "inf_x", "left_keywords": ["a"], "clumps": {}, "category_paths": []}


class capture:
    """Replace reify.llm_call and record the sensitive flag of each call."""
    def __enter__(self):
        self.seen, self.saved = [], reify.llm_call
        reify.llm_call = lambda prompt, capability="default", sensitive=False, **kw: (
            self.seen.append(sensitive) or "prose")
        return self.seen

    def __exit__(self, *exc):
        reify.llm_call = self.saved


def test_paths():
    assert reify.path_is_private("/home/x/private_field/family/inf_1.json")
    assert reify.path_is_private("inferences/private/inf_1.json")
    assert not reify.path_is_private("inferences/field/inf_1.json")


def test_single_passes_the_flag():
    with capture() as seen:
        reify.reify_single(INF)
        reify.reify_single(INF, sensitive=True)
    assert seen == [False, True], seen


def test_domain_voice():
    with tempfile.TemporaryDirectory() as d:
        for name in ("private", "field"):
            dom = Path(d) / name
            dom.mkdir()
            (dom / "inf_x.json").write_text(json.dumps(INF))
        with capture() as seen:
            reify.reify_domain_voice(Path(d) / "private")
            reify.reify_domain_voice(Path(d) / "field")
    assert seen == [True, False], seen


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print(f"  ok   {name}")
            except AssertionError as e:
                fails += 1; print(f"  FAIL {name}: {e}")
    sys.exit(1 if fails else 0)
# llm: claude-opus-5-5 | 2026-12-22 | vivify-operators/tests/test_reify_privacy.py | created: reify sends private material through the privacy gate (restart exception on John's word)
