"""test_jsonld_license — the JSON-LD discovery surface declares CC BY 4.0 on the catalog and every public
Dataset, and private domains stay out.

  python3 tests/test_jsonld_license.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_index  # noqa: E402

CC_BY = "https://creativecommons.org/licenses/by/4.0/"


def main():
    index = {"domains": {
        "logos": {"count": 2, "tree": {"a": {}, "b": {}}},
        "private": {"count": 9, "tree": {"secret": {}}},
    }}
    j = build_index.to_jsonld(index)
    checks = [
        (j["license"] == CC_BY, "catalog carries CC BY 4.0"),
        (all(d["license"] == CC_BY for d in j["dataset"]), "every dataset carries CC BY 4.0"),
        ([d["name"] for d in j["dataset"]] == ["logos"], "private domain excluded"),
        ("secret" not in str(j), "no private category leaks"),
    ]
    bad = [msg for ok, msg in checks if not ok]
    for msg in bad:
        print("FAIL:", msg)
    print(f"jsonld_license tests {'OK' if not bad else 'FAILED'} ({len(checks)} checks)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

# llm: claude-opus-5-5 | 2026-11-27 | vivify-operators/tests/test_jsonld_license.py | created: licence field + private exclusion checks
