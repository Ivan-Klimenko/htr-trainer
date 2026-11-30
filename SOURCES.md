# Sources of third-party files

Every file in this repository that was not written for it: where it came from, the exact version, its size and sha256,
and its licence. A file listed here with a matching sha256 is known to come from its official source; the tree test
(tests/test_tree.py) accepts it even when the old project happened to hold the same bytes.

| path | source | version | bytes | sha256 | licence | fetched |
|---|---|---|---|---|---|---|
| src/ghtr/fonts/NotoSansGeorgian[wdth,wght].ttf | https://raw.githubusercontent.com/google/fonts/8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5/ofl/notosansgeorgian/NotoSansGeorgian%5Bwdth,wght%5D.ttf | google/fonts commit 8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5 (2026-03-12) | 231988 | dc591156f36842d38996c4a7a17fee9bb58e45da3e2cac7a31b7d33de700adb9 | SIL Open Font License 1.1 (OFL.txt beside it) | 2026-11-30, on the owner's word "yes, download the font" |
| src/ghtr/fonts/NotoSerifGeorgian[wdth,wght].ttf | https://raw.githubusercontent.com/google/fonts/8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5/ofl/notoserifgeorgian/NotoSerifGeorgian%5Bwdth,wght%5D.ttf | google/fonts commit 8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5 (2026-03-12) | 381592 | a13a90c44a612ab80f79032d3edbbc7f6757f0c6b1613dba1a92f38077cccc57 | SIL Open Font License 1.1 (its OFL.txt at that commit is byte-identical to the OFL.txt beside it); "Copyright 2022 The Noto Project Authors" | 2026-11-30, under the owner's standing install rule (the sample's second stand-in font) |
| src/ghtr/fonts/OFL.txt | https://raw.githubusercontent.com/google/fonts/8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5/ofl/notosansgeorgian/OFL.txt | same commit | 4384 | 8c02263c5d73d40544f9ed91e30c4e947407057a3cc430d7b786189aeceff6df | the licence text itself | 2026-11-30, with the font |

## Fetched to the machine, not into the repository

Tools the tests need that live outside the repository. They are fetched from their official source at a pinned
version, by one command, and recorded here (a tree sha256 is the sha256 of the sorted list of every file's path and
sha256).

| what | source | version | files / bytes | tree sha256 | fetched |
|---|---|---|---|---|---|
| Chromium for Playwright's headless browser (render tests) | `uv run playwright install chromium`, from Playwright's official download host | Chrome for Testing 159.0.8154.6, Playwright revision chromium-1255 (Playwright 1.65.2), mac-arm64; installed in ~/Library/Caches/ms-playwright/chromium-1255 | 345 files, 394,131,787 bytes | 3a463f3608f2b52962b9b1ad0be05ce5de6c137ab83a1aa8b234d931580dd543 | 2026-11-30, under the owner's standing install rule |

Optional group `real` (the real model, level 2), from PyPI, pinned with hashes in uv.lock (2026-11-30): transformers
5.20.1, peft 0.21.2, accelerate 1.15.0, torchvision 0.29.1 — the versions the old project's working environment ran
(read on the server); torchvision because the pinned Qwen3-VL processor loads its video processor.
