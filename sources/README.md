# Sources

These are the primary sources behind phase 0 and the paper. Only the RNG paper is distributed here, because its license allows it. The other copies stay on the author's machine. They are listed so that every `sources/` path in `decisions.tsv`, `.audit/` and the phase notes leads to its original.

## In this repository

| File | Original | License |
| --- | --- | --- |
| `rng-2604.15261v3.pdf` | G. Bernardi et al., "RNG: Flat Datacenter Networks at Scale", [arXiv:2604.15261v3](https://arxiv.org/abs/2604.15261v3) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), unchanged |
| `rng-2604.15261v3.txt` | Plain-text extraction of the PDF above. Line numbers cited in the notes (for example `txt lines 553-566`) refer to this file | CC BY 4.0, changed: converted to plain text |

## Local only, not distributed

These works carry no license that allows redistribution. `phase0/talk-and-press.md` §8 shows how to fetch them again. All were retrieved on 2026-12-07.

| Local path | Original |
| --- | --- |
| `press/amazon-science-2026-05-28.txt` | [How flat is replacing fat in AWS data center networks](https://www.amazon.science/blog/how-flat-is-replacing-fat-in-aws-data-center-networks), Amazon Science, 2026-05-28 |
| `press/infoq-2026-06-04.txt` | [AWS Replaces Fat-Tree Data Center Networks with Random Graph Theory](https://www.infoq.com/news/2026/06/aws-random-graph-data-center/), InfoQ, 2026-06-04 |
| `press/networkworld-2026-06-05.txt` | [New data center routing design cuts AWS networking energy costs by 40%, Amazon claims](https://www.networkworld.com/article/4181879/new-data-center-routing-design-cuts-aws-networking-energy-costs-by-40-amazon-claims.html), Network World, 2026-06-05 |
| `press/amazon-news-video-2026-05-28.captions.txt` | Captions of [How AWS's radical network redesign is forging a more resilient cloud](https://www.youtube.com/watch?v=yDoRYRRPOA0), Amazon News, 2026-05-28 |
| `talk/nanog-rng-mahajan.*` (video, `.en-orig.vtt` captions, `.transcript.txt`, `.meta.json`) | [RNG: Flat Datacenter Networks at Scale](https://www.youtube.com/watch?v=AVKZmklWsAQ), Ratul Mahajan, NANOG 98, uploaded 2026-10-30 |
| `talk/slides/MMSS-*.png` | Frames of the same talk. The first four digits give the time, linked below |
| `related/*.pdf` | The papers listed in `phase0/related-work.md` and cited in `paper/refs.bib` |
| `ext/spraypoint-flow-bypass` | [github.com/VincentNguyenDuc/spraypoint-flow-bypass](https://github.com/VincentNguyenDuc/spraypoint-flow-bypass) at `bccd3f9`. It has no license, so it was read only |

Slide frames by time in the NANOG talk:

| Frame | Talk time |
| --- | --- |
| `0115-title.png` | [01:15](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=75s) |
| `0130-headline-numbers.png` | [01:30](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=90s) |
| `1710-edge-disjoint-paths.png` | [17:10](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1030s) |
| `2100-models-predictable-design.png` | [21:00](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1260s) |
| `2130-path-to-production.png` | [21:30](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1290s) |
| `2452-throughput-before-failure-slide.png` | [24:52](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1492s) |
| `2510-failures-degrade-gracefully.png`, `.full-1080p.png` | [25:10](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1510s) |
| `2602-summary-after-failure-slide.png` | [26:02](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1562s) |
