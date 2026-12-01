# The sample records root

What a records root holds that the chain reads (the ledger is made by `ghtr ledger sync`), written by hand for the
sample:

- `split.toml`: the documents that are not plain training, each with its source;
- `decisions/`: the decision records those sources name;
- `cards/`: experiment cards;
- `legacy_picture_rule.toml`: the cards (by id and sha256) that may name no end rule, made as FC1b's pictures;
- approvals are not sample data: the owner approves a card after seeing its sheet (the tests and the rehearsal
  write a made-up approval into their own records copy).
