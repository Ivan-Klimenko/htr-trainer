# The sample records root

What a records root holds that the chain reads (the ledger is made by `ghtr ledger sync`), written by hand for the
sample:

- `split.toml`: the documents that are not plain training, each with its source;
- `decisions/`: the decision records those sources name;
- `cards/`: experiment cards;
- `approvals/`: the owner's approval of a card (their words and the card's sha256 at approval).
