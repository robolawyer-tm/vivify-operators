"""test_raw_text_ref — third-party text kept outside the repo: read_json attaches it, write_json
detaches it, a missing text file fails loudly, dry runs touch nothing.

  python3 tests/test_raw_text_ref.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = tempfile.mkdtemp()
os.environ["VIVIFY_PRIVATE_TEXT"] = ROOT
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import vivify_core as vc  # noqa: E402


def main():
    work = Path(tempfile.mkdtemp())
    (Path(ROOT) / "field_text").mkdir()
    (Path(ROOT) / "field_text" / "inf_x.txt").write_text("case text")
    rec = work / "inf_x.json"
    rec.write_text(json.dumps({"id": "inf_x", "raw_text_ref": "field_text/inf_x.txt", "logos": {}}))
    checks = []

    got = vc.read_json(rec)
    checks.append((got.get("raw_text") == "case text", "read_json attaches the private text"))

    got["raw_text"] = "case text, edited"
    vc.write_json(rec, got)
    on_disk = json.loads(rec.read_text())
    checks.append(("raw_text" not in on_disk, "write_json keeps raw_text out of the JSON"))
    checks.append((on_disk.get("raw_text_ref") == "field_text/inf_x.txt", "write_json keeps the ref"))
    checks.append(((Path(ROOT) / "field_text/inf_x.txt").read_text() == "case text, edited",
                   "write_json saves an edited text to the private file"))

    before = (Path(ROOT) / "field_text/inf_x.txt").read_text()
    vc.write_json(rec, dict(got, raw_text="dry"), dry_run=True)
    checks.append(((Path(ROOT) / "field_text/inf_x.txt").read_text() == before, "dry run touches nothing"))

    plain = work / "plain.json"
    vc.write_json(plain, {"id": "p", "raw_text": "own text"})
    checks.append((json.loads(plain.read_text()).get("raw_text") == "own text", "records without a ref unchanged"))

    (Path(ROOT) / "field_text/inf_x.txt").unlink()
    try:
        vc.read_json(rec)
        checks.append((False, "missing private text raises"))
    except FileNotFoundError:
        checks.append((True, "missing private text raises"))

    bad = [m for ok, m in checks if not ok]
    for m in bad:
        print("FAIL:", m)
    print(f"raw_text_ref tests {'OK' if not bad else 'FAILED'} ({len(checks)} checks)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

# llm: claude-opus-5-5 | 2026-11-27 | vivify-operators/tests/test_raw_text_ref.py | created: attach/detach/dry-run/missing-file checks
