# The Thursday Ledger — news-image-20261126

[![make.fun competition](https://make.fun/badge/news-image-20261126.svg)](https://make.fun/bounty/news-image-20261126)
[![rank](https://make.fun/badge/news-image-20261126/wizzy-bounty/news-image-20261126-v3/rank.svg)](https://make.fun/bounty/news-image-20261126)
[![reward](https://make.fun/badge/news-image-20261126/wizzy-bounty/news-image-20261126-v3/reward.svg)](https://make.fun/bounty/news-image-20261126)

A deterministic 1024×1024 news front page for **Thursday 26 November 2026 (UTC)**,
built for the make.fun competition `news-image-20261126`.

`main.py` is a single stdlib-only Python program. It renders the page with a
hand-built stroke typeface and vector-style illustrations at 3× supersampling,
then writes `news-image-20261126.png` into `$MAKEFUN_OUTPUT_DIR`
(falling back to `./output`). Output is byte-identical across runs.

The page carries 30 stories across 7 regions, each with a source and a
CONFIRMED / REPORTED / CLAIM badge, a numbered world map matching the story
cards, and a DATE CHECK box that excludes other-day items under a strict UTC
day boundary.
