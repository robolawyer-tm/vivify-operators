#!/usr/bin/env python3
"""test_fabric_privacy.py: fabric's facts call (raw text) must go through the privacy gate.

- facts_call_is_sensitive follows vivify's rule: sensitive unless Claude-origin text goes to claude
- run() hands that flag to apply_right_pass instead of the default sensitive=False
Run standalone: python3 tests/test_fabric_privacy.py  (exit 0 = pass)
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "lib"))

import fabric


class patched:
    """Swap attributes on fabric for the length of a with-block."""
    def __init__(self, **swaps):
        self.swaps, self.saved = swaps, {}

    def __enter__(self):
        for k, v in self.swaps.items():
            self.saved[k] = getattr(fabric, k)
            setattr(fabric, k, v)

    def __exit__(self, *exc):
        for k, v in self.saved.items():
            setattr(fabric, k, v)


def test_field_source_is_sensitive():
    with patched(resolve_model=lambda cap, cfg="config": "m", split_backend=lambda m: ("claude", "opus")):
        assert fabric.facts_call_is_sensitive("field") is True


def test_claude_session_to_claude_is_exempt():
    with patched(resolve_model=lambda cap, cfg="config": "m", split_backend=lambda m: ("claude", "opus")):
        assert fabric.facts_call_is_sensitive("claude_session") is False


def test_claude_session_elsewhere_is_sensitive():
    with patched(resolve_model=lambda cap, cfg="config": "m", split_backend=lambda m: ("openrouter", "x")):
        assert fabric.facts_call_is_sensitive("claude_session") is True


def test_run_passes_the_flag():
    seen = {}

    class Stop(Exception):
        pass

    def fake_right_pass(inf, sensitive=False, **k):
        seen["sensitive"] = sensitive
        raise Stop()

    with tempfile.TemporaryDirectory() as tmp:
        with patched(vivify=lambda *a, **k: ({"id": "x"}, str(Path(tmp) / "x.json")),
                     apply_right_pass=fake_right_pass,
                     facts_call_is_sensitive=lambda source, config_dir="config": True):
            try:
                fabric.run("text", source="field", inferences_dir=tmp)
            except Stop:
                pass
    assert seen.get("sensitive") is True


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  ok   {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"  FAIL {t.__name__}: {e!r}")
    sys.exit(1 if failed else 0)

# llm: claude-opus-5-5 | 2026-12-19 | repos/vivify-operators/tests/test_fabric_privacy.py | created: fabric's facts call must pass the privacy gate (restart exception on John's word)
