"""catalogue: The split is a records file changed only by decisions.

<records root>/split.toml has one row per document that is not plain training: its role (test, test candidate,
development, teacher test, teacher training, excluded, or training stated explicitly) and its source, the decision
("decision:<id>", a file <records root>/decisions/<id>.json) or ledger record ("ledger:<n>") that put it there. A document
not listed is training. A document enters or leaves the test rows only with a new decision as its source.
"""
import pytest

NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")


def _split_file(folder, rows):
    lines = []
    for doc, (role, source) in rows.items():
        lines += [f"[documents.{doc}]", f'role = "{role}"'] + ([f'source = "{source}"'] if source else []) + [""]
    path = folder / "split.toml"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


@pytest.fixture
def records_root(sample_setup):
    return sample_setup["records_root"]


@NOT_BUILT
def test_split_roles(records_root):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import split

    s = split.load(records_root / "split.toml", records_root / "decisions", ledger_count=0)
    assert s.role("docT") == "test"
    assert s.role("docA") == "training"                          # not listed: training
    assert s.rows == {"docT": {"role": "test", "source": "decision:D0001"}}


@NOT_BUILT
@pytest.mark.parametrize("rows, message", [
    ({"docB": ("development", None)}, "docB: no source"),
    ({"docB": ("development", "decision:D9999")}, "docB: decision D9999 not found"),
    ({"docB": ("development", "ledger:40")}, "docB: ledger record 40 not found"),
    ({"docB": ("development", "a chat message")}, "docB: source 'a chat message' is neither decision:<id> nor ledger:<n>"),
    ({"docB": ("holdout", "decision:D0001")}, "docB: unknown role 'holdout'"),
])
def test_known_bad_split_rows_are_refused(records_root, tmp_path, rows, message):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import split

    with pytest.raises(split.SplitError, match=message):
        split.load(_split_file(tmp_path, rows), records_root / "decisions", ledger_count=18)


@NOT_BUILT
def test_ledger_source_within_the_ledger(records_root, tmp_path):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import split

    s = split.load(_split_file(tmp_path, {"docB": ("development", "ledger:18")}), records_root / "decisions",
                   ledger_count=18)
    assert s.role("docB") == "development"


@NOT_BUILT
def test_known_bad_entering_test_without_a_decision(records_root, tmp_path):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import split

    decisions = records_root / "decisions"
    before = split.load(records_root / "split.toml", decisions, ledger_count=18)
    after = split.load(_split_file(tmp_path, {"docT": ("test", "decision:D0001"), "docB": ("test", "ledger:3")}),
                       decisions, ledger_count=18)
    with pytest.raises(split.SplitError, match="docB enters the test rows without a decision"):
        split.check_change(before, after)


@NOT_BUILT
def test_known_bad_leaving_test_without_a_new_decision(records_root, tmp_path):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import split

    decisions = records_root / "decisions"
    before = split.load(records_root / "split.toml", decisions, ledger_count=0)
    for rows in ({"docT": ("excluded", "decision:D0001")}, {}):
        after = split.load(_split_file(tmp_path, rows), decisions, ledger_count=0)
        with pytest.raises(split.SplitError, match="docT leaves the test rows without a new decision"):
            split.check_change(before, after)


@NOT_BUILT
def test_leaving_test_with_a_new_decision(records_root, tmp_path):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import split

    decisions = records_root / "decisions"
    (decisions / "D0002.json").write_text('{"id": "D0002", "decision": "docT leaves the test"}', encoding="utf-8")
    before = split.load(records_root / "split.toml", decisions, ledger_count=0)
    after = split.load(_split_file(tmp_path, {"docT": ("excluded", "decision:D0002")}), decisions, ledger_count=0)
    split.check_change(before, after)
    split.check_change(None, after)                              # the first build has nothing to compare
