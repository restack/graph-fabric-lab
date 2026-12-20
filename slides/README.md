# From Path Diversity to Usable Capacity

[Present online](https://restack.github.io/graph-fabric-lab/slides/) · [Slides PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-slides.pdf) · [Editable slides](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-slides.tar.gz) · [Paper PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0.pdf)

The v1.4.0 talk runs for 55 minutes with five minutes for questions. All 52 slides have speaker notes in the web edition.

| Slides | What to look for |
| --- | --- |
| [22–23](https://restack.github.io/graph-fabric-lab/slides/#/21) | Switch counts for the wired layouts and flow certificates for 135 four-lane cases |
| [32–35](https://restack.github.io/graph-fabric-lab/slides/#/31) | Weight reuse, the 100G logical comparison, 400G packet times and six stress cases |
| [36–37](https://restack.github.io/graph-fabric-lab/slides/#/35) | Why first-hop weights fell short and how equal slots differ from weighted neighbors |
| [38–39](https://restack.github.io/graph-fabric-lab/slides/#/37) | Packet times relative to the fully weighted RNG and the space saved by changing fewer transit rows |
| [44](https://restack.github.io/graph-fabric-lab/slides/#/43) | Circular waits under priority flow control |
| [47](https://restack.github.io/graph-fabric-lab/slides/#/46) | GPU rack reservations and the effect of path restrictions on background traffic |

## Presenting

| Key | Action |
| --- | --- |
| `→` `Space` / `←` | Next / previous step |
| `S` | Speaker view with notes and a timer |
| `F` | Full screen |
| `O` or `Esc` | Overview of all slides |

The deck loads [reveal.js](https://revealjs.com/) 5.1.0 from jsDelivr and DM Sans and IBM Plex Mono from Google Fonts. It follows the [restack design system](https://github.com/restack-ai/design-system). For an offline venue, download the PDF beforehand.

To export a PDF, open the [print view](https://restack.github.io/graph-fabric-lab/slides/?print-pdf) in Chromium. Wait for the fonts to load, enable background graphics and select no margins. Each slide prints once with all steps visible.

## Editing

The v1.4.0 research tag predates the slide update. Download the **editable slides** above for the 52-slide edition. Extract the archive and edit `slides/index.html` for the slides and notes or `slides/theme.css` for the layouts. Run `python -m http.server 8000 --bind 127.0.0.1` from the extracted directory that contains `slides/`, then open [the local talk](http://127.0.0.1:8000/slides/). The [Pages workflow](https://github.com/restack/graph-fabric-lab/blob/main/.github/workflows/pages.yml) republishes changes to this directory on `main`.

## Checking the charts

Clone the [research repository at v1.4.0](https://github.com/restack/graph-fabric-lab/tree/v1.4.0) with full Git history. The scripts check the commits that produced each record. From the repository root, run the commands below. [Evidence by claim](https://github.com/restack/graph-fabric-lab/blob/v1.4.0/paper/CLAIMS.md) links each result to the experiment records.

```sh
uv run --frozen python scripts/p3u21_verify.py
uv run --frozen python scripts/p3u22d_report.py --check
uv run --frozen python scripts/p3u22d_report.py --sparse --check
uv run --frozen python scripts/p3u22d_report.py --joint --check
uv run --frozen python scripts/p3u22_members.py --check
```

The last command checks the weighted lane entries. Without cached reference weights it solves six linear programs, which can take several minutes. These checks run without the packet simulator.

Both charts show the mean and range of three paired time ratios. **Slide 34** divides RNG time by Clos time within each seed. REPS uses REPS on both fabrics. The oracle and even-spray series use even-spray Clos. **Slide 38** divides time by the fully weighted RNG time on the same wiring and demand. The 1.05 limit applies to each seed. **Slide 39** counts entries in the weight files. Actual switch memory use remains unmeasured.

The slides and notes are licensed under [CC BY 4.0](../LICENSES/CC-BY-4.0.txt).
