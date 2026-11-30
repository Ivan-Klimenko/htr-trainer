"""The public repository's guard (spec release): what may enter the repository is checked, not trusted.

Run by the pre-commit and pre-push hooks (`python3 guards/public_repo.py`) and by tests/test_public_repo.py. It reads
the tracked files (`git ls-files`) and fails on:
- a picture, font, model or archive file that is not in the allowed list (`guards/allowed.toml`, by path and sha256);
- any tracked file above MAX_BYTES;
- in a text line: an e-mail address, a home or server path, a host name or address, or an old-project document number,
  unless that exact line (by path and sha256) is allowed with its reason;
- a run of Georgian text whose sha256 is not in the allowed set (the sample's own texts and the tests' planted
  strings), so a real owner-typed line pasted into a test or a decision row is caught.

`--allow-georgian TEXT --why WHY` adds one Georgian string to the allowed set; `--allow-line PATH:N --why WHY` one line.
Each is a deliberate step in its own commit.
"""
import hashlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path

MAX_BYTES = 1_000_000
KINDS = {"a picture": (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".gif", ".bmp", ".heic"),
         "a font": (".ttf", ".otf", ".woff", ".woff2"),
         "a model": (".pt", ".pth", ".ckpt", ".safetensors", ".onnx", ".gguf", ".bin", ".npz", ".npy"),
         "an archive": (".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".xz", ".bz2")}
TEXT_RULES = [
    ("an e-mail address", re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]++@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("a home or server path", re.compile(r"(?:/Users/|/home/|/private/var/|/mnt/|/Volumes/|[A-Za-z]:\\Users\\)\w")),
    ("a host name or address", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|\b[\w-]+\.(?:local|lan|internal|corp)\b")),
    ("a document number", re.compile(r"\b[a-z][a-z0-9]*__\d{4,}|(?i:\b(?:doc(?:ument)?s?|pages?|fonds?|delo|opis)\b)"
                                     r"[^0-9\n]{0,12}(?<![\d.])[1-9]\d{4,6}(?!\d)")),
]
MADE_UP_NUMBERS = {"12345", "67890", "123456"}    # the only document numbers a planted example may use
EXAMPLES = {     # each rule's planted example: the guard's own positive controls (tests/test_public_repo.py)
    "an e-mail address": "write to someone@example.org",
    "a home or server path": 'ROOT = "/home/someone/project"',
    "a host name or address": "ssh server.local or 10.1.2.3",
    "a document number": "#### Scenario: Known-bad: documents 12345 (German) and 67890 (Russian)",
}
LETTER = "\u10a0-\u10c5\u10c7\u10cd\u10d0-\u10ff\u1c90-\u1cba\u1cbd-\u1cbf\u2d00-\u2d25\u2d27\u2d2d"
GEORGIAN_RUN = re.compile(f"[{LETTER}](?:[{LETTER}0-9 ,.;:!?()\\-\u2014\u2013\u00ab\u00bb\u201e\u201c\u2047\u2116/]*"
                          f"[{LETTER}\u2047])?")
ALLOWED = Path("guards") / "allowed.toml"
GENERATED = {"uv.lock"}     # written by uv from the package index (versions, URLs, hashes): size-checked only


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def tracked(root):
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def load_allowed(root):
    path = Path(root) / ALLOWED
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {"files": data.get("files", {}), "lines": data.get("lines", []),
            "georgian": [x["sha256"] for x in data.get("georgian", [])]}


def kind_of(name):
    lower = name.lower()
    return next((kind for kind, ends in KINDS.items() if lower.endswith(ends)), None)


def file_findings(root, name, allowed):
    path = Path(root) / name
    data = path.read_bytes()
    out = []
    if len(data) > MAX_BYTES:
        out.append(f"{name}: {len(data)} bytes, above {MAX_BYTES}")
    kind = kind_of(name)
    if kind and name not in allowed["files"]:
        out.append(f"{name}: {kind} not in the allowed list")
    elif kind and allowed["files"][name] != sha(data):
        out.append(f"{name}: sha256 differs from the allowed list")
    too_big = len(data) > MAX_BYTES                   # already refused; its text is not scanned as well
    return out, (None if kind or too_big or b"\0" in data[:8192] else data)


def text_findings(name, data, allowed):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [f"{name}: not UTF-8 text and not an allowed binary"]
    lines_ok = {(x["path"], x["sha256"]) for x in allowed["lines"]}
    georgian_ok = set(allowed["georgian"])
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if (name, sha(line)) in lines_ok:
            continue
        for label, rule in TEXT_RULES:
            if rule.search(line):
                out.append(f"{name}:{i}: {label}: {line.strip()}")
                break
        for run in GEORGIAN_RUN.findall(line):
            if sha(run) not in georgian_ok:
                out.append(f"{name}:{i}: unlisted Georgian text: {run}")
    return out


def findings(root, files=None, allowed=None):
    """Every reason the tracked files may not enter the public repository; [] when none."""
    allowed = load_allowed(root) if allowed is None else allowed
    out = []
    for name in sorted(tracked(root) if files is None else files):
        if name == ALLOWED.as_posix():
            continue                                    # the allowed list itself holds only hashes and reasons
        found, text = file_findings(root, name, allowed)
        out += found
        if text is not None and name not in GENERATED:
            out += text_findings(name, text, allowed)
    return out


def add_allowed(root, section, entry):
    path = Path(root) / ALLOWED
    with path.open("a", encoding="utf-8") as f:
        f.write(entry)
    print(f"added to {ALLOWED} [{section}]")


def main(argv):
    root = Path(__file__).resolve().parent.parent
    if argv[:1] in (["--allow-georgian"], ["--allow-line"]) and "--why" in argv:
        why = argv[argv.index("--why") + 1].replace('"', "'")
        if argv[0] == "--allow-georgian":
            add_allowed(root, "georgian", f'\n[[georgian]]\nsha256 = "{sha(argv[1])}"\nwhy = "{why}"\n')
        else:
            name, number = argv[1].rsplit(":", 1)
            line = (root / name).read_text(encoding="utf-8").splitlines()[int(number) - 1]
            add_allowed(root, "lines", f'\n[[lines]]\npath = "{name}"\nsha256 = "{sha(line)}"\nwhy = "{why}"\n')
        return 0
    found = findings(root)
    for row in found:
        print(row)
    if found:
        print(f"public repository guard: {len(found)} finding(s); nothing may enter the public repository like this")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
