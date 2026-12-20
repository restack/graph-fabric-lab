# Slides

[Present online](https://restack.github.io/graph-fabric-lab/slides/) · [Download the v1.3.0 slide PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.3.0/graph-fabric-lab-v1.3.0-slides.pdf) · [Read the paper](../paper/main.pdf)

*From Path Diversity to Usable Capacity* is a 55-minute talk with five minutes for questions. All 48 slides have speaker notes in the web edition.

| Slides | What to look for |
| --- | --- |
| [22–23](https://restack.github.io/graph-fabric-lab/slides/#/21) | Switch counts for the wired layouts and flow certificates for 135 four-lane cases |
| [32–35](https://restack.github.io/graph-fabric-lab/slides/#/31) | Weight reuse, the 100G logical comparison, 400G packet times and six stress cases |
| [40](https://restack.github.io/graph-fabric-lab/slides/#/39) | Circular waits under priority flow control |
| [43](https://restack.github.io/graph-fabric-lab/slides/#/42) | GPU rack reservations and the effect of path restrictions on background traffic |

The deck uses [reveal.js](https://revealjs.com/) 5.1.0 and the [restack design system](https://github.com/restack-ai/design-system) with DM Sans and IBM Plex Mono. [Evidence by claim](../paper/CLAIMS.md) connects the paper to the experiment records.

## Presenting

| Key | Action |
| --- | --- |
| `→` `Space` / `←` | Next / previous step |
| `S` | Speaker view with notes and a timer |
| `F` | Full screen |
| `O` or `Esc` | Overview of all slides |

To export a PDF, open the [print view](https://restack.github.io/graph-fabric-lab/slides/?print-pdf) in Chromium. Wait for the fonts to load, enable background graphics and select no margins. Each slide prints once with all steps visible.

The deck loads reveal.js from jsDelivr and its fonts from Google Fonts. For an offline venue, export the PDF beforehand.

## Editing

`index.html` holds the slides and `theme.css` the layouts. The [Pages workflow](../.github/workflows/pages.yml) republishes changes to this directory on `main`.

Run `uv run --frozen python scripts/p3u21_verify.py` from the repository root to reproduce slide 34. Each point is a three-seed mean of paired completion times. The endpoints are the smallest and largest ratios. Divide RNG time by Clos time within each seed. The REPS series uses REPS on both fabrics. The oracle and even-spray series use even-spray Clos.
