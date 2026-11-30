# Sources of third-party files

Every file in this repository that was not written for it: where it came from, the exact version, its size and sha256,
and its licence. A file listed here with a matching sha256 is known to come from its official source; the tree test
(tests/test_tree.py) accepts it even when the old project happened to hold the same bytes.

| path | source | version | bytes | sha256 | licence | fetched |
|---|---|---|---|---|---|---|
| src/ghtr/fonts/NotoSansGeorgian[wdth,wght].ttf | https://raw.githubusercontent.com/google/fonts/8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5/ofl/notosansgeorgian/NotoSansGeorgian%5Bwdth,wght%5D.ttf | google/fonts commit 8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5 (2026-03-12) | 231988 | dc591156f36842d38996c4a7a17fee9bb58e45da3e2cac7a31b7d33de700adb9 | SIL Open Font License 1.1 (OFL.txt beside it) | 2026-11-30, on the owner's word "yes, download the font" |
| src/ghtr/fonts/OFL.txt | https://raw.githubusercontent.com/google/fonts/8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5/ofl/notosansgeorgian/OFL.txt | same commit | 4384 | 8c02263c5d73d40544f9ed91e30c4e947407057a3cc430d7b786189aeceff6df | the licence text itself | 2026-11-30, with the font |
