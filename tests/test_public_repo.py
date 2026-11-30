"""release: The repository is public, so what may enter it is checked, not trusted.

`guards/public_repo.py` (a repository tool, run by the pre-commit and pre-push hooks and by this test) reads the
tracked files and fails on:
- a picture, font, model or archive file not in the allowed list (`guards/allowed.toml`, each by path and sha256), and
  any tracked file above MAX_BYTES;
- in text: an e-mail address, a home or server path, a host name or address, an old-project document number (a desk
  stem such as "abc__123456", or a 5–7 digit number named as a document, page, fond or delo), unless the line is
  allowed by path and hash with its reason;
- a run of Georgian text whose hash is not in the allowed set (the sample's own texts and the tests' planted strings),
  so a real owner-typed line pasted into a test or a decision row is caught.
"""
import hashlib
import importlib.util
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _guard():
    spec = importlib.util.spec_from_file_location("public_repo", ROOT / "guards" / "public_repo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_repo_is_clean():
    """release: The repository is public, so what may enter it is checked"""
    assert _guard().findings(ROOT) == []


def test_known_bad_files(tmp_path):
    """release: The repository is public, so what may enter it is checked"""
    guard = _guard()
    (tmp_path / "photo.jpg").write_bytes(b"\xff\xd8\xff not really a jpeg")
    (tmp_path / "font.ttf").write_bytes(b"a font")
    (tmp_path / "model.pt").write_bytes(b"weights")
    (tmp_path / "big.txt").write_text("x" * (guard.MAX_BYTES + 1), encoding="utf-8")
    allowed = {"files": {"font.ttf": "0" * 64}, "lines": [], "georgian": []}
    found = guard.findings(tmp_path, files=["photo.jpg", "font.ttf", "model.pt", "big.txt"], allowed=allowed)
    assert "photo.jpg: a picture not in the allowed list" in found
    assert "font.ttf: sha256 differs from the allowed list" in found
    assert "model.pt: a model not in the allowed list" in found
    assert f"big.txt: {guard.MAX_BYTES + 1} bytes, above {guard.MAX_BYTES}" in found


def test_known_bad_text(tmp_path):
    """release: The repository is public, so what may enter it is checked
    Known-bad: an owner-typed line pasted into a test"""
    guard = _guard()
    planted = "ეს ნიმუშის სტრიქონია"
    lines = ["contact: someone@example.org",
             'DATA = "/Users/someone/Work/data"',
             "ssh server.local or 10.1.2.3",
             "Known-bad: documents 12345 (German)",
             "stem abc__123456__p001__l24",
             "the owner typed: მამა ჩემი წავიდა ქალაქში",
             f'TEXT = "{planted}"',
             "assert len(CW.load_set(SET)) == 32068"]
    (tmp_path / "notes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    allowed = {"files": {}, "lines": [], "georgian": [_sha(planted)]}
    found = guard.findings(tmp_path, files=["notes.md"], allowed=allowed)
    kinds = sorted({f.split(": ", 2)[1] for f in found})
    assert kinds == ["a document number", "a home or server path", "a host name or address", "an e-mail address",
                     "unlisted Georgian text"]
    assert [f.split(":")[1] for f in found if "Georgian" in f] == ["6"]          # the planted sample line passes
    assert not [f for f in found if ":8:" in f]                               # a count is not a document number


def test_allowed_line_needs_its_hash(tmp_path):
    """release: The repository is public, so what may enter it is checked"""
    guard = _guard()
    line = '    (tmp_path / "x.toml").write_text(\'root = "/home/someone/data"\')'
    (tmp_path / "t.py").write_text(line + "\n", encoding="utf-8")
    allowed = {"files": {}, "georgian": [],
               "lines": [{"path": "t.py", "sha256": _sha(line), "why": "a planted path in a test"}]}
    assert guard.findings(tmp_path, files=["t.py"], allowed=allowed) == []
    (tmp_path / "t.py").write_text(line.replace("someone", "another") + "\n", encoding="utf-8")
    assert guard.findings(tmp_path, files=["t.py"], allowed=allowed) == [
        "t.py:1: a home or server path: " + line.replace("someone", "another").strip()]


def test_hooks_run_the_guard():
    """release: The repository is public, so what may enter it is checked"""
    for hook in ("pre-commit", "pre-push"):
        text = (ROOT / ".githooks" / hook).read_text(encoding="utf-8")
        assert "guards/public_repo.py" in text, hook
    hooks = subprocess.run(["git", "config", "core.hooksPath"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    assert hooks == ".githooks", ("the hooks are not enabled in this copy: run `uv run ghtr setup` (or "
                                  "`git config core.hooksPath .githooks`)")   # a repository checkout only; an
                                                                              # installed wheel has no hooks


def test_every_pattern_hits_its_example():
    """release: The repository is public, so what may enter it is checked"""
    guard = _guard()
    assert [label for label, _ in guard.TEXT_RULES] == list(guard.EXAMPLES)
    for label, rule in guard.TEXT_RULES:
        assert rule.search(guard.EXAMPLES[label]), label                  # a pattern that matches nothing fails here
    assert guard.GEORGIAN_RUN.findall("x ქალაქი თბილისი, 1885 y") == ["ქალაქი თბილისი"]


def test_the_numbers_that_got_through_are_caught(tmp_path):
    """release: The repository is public, so what may enter it is checked"""
    guard = _guard()
    lines = ["#### Scenario: Known-bad: documents 12345 (German) and 67890 (Russian)",
             '| Q2 | Answers on tags | They become proposals, shown to you as one tap ("Yes, tag document 12345 '
             'German"). |']
    (tmp_path / "spec.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    found = guard.findings(tmp_path, files=["spec.md"], allowed={"files": {}, "lines": [], "georgian": []})
    assert [f.split(": ", 2)[:2] for f in found] == [["spec.md:1", "a document number"],
                                                     ["spec.md:2", "a document number"]]


def test_a_long_line_is_scanned_quickly(tmp_path):
    """release: The repository is public, so what may enter it is checked"""
    import time

    guard = _guard()
    (tmp_path / "long.txt").write_text("x" * (guard.MAX_BYTES - 10) + "\n", encoding="utf-8")
    started = time.monotonic()
    assert guard.findings(tmp_path, files=["long.txt"], allowed={"files": {}, "lines": [], "georgian": []}) == []
    assert time.monotonic() - started < 2.0                                   # no pattern backtracks over a long line
