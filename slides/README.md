# Slides

A one-hour talk on this study, *From Path Diversity to Usable Capacity*, in 40 slides with speaker notes. It is published at <https://restack.github.io/graph-fabric-lab/slides/>.

The deck is one HTML file on [reveal.js](https://revealjs.com/) 5.1.0, styled with the [restack design system](https://github.com/restack-ai/design-system) (dark face, DM Sans and IBM Plex Mono). Every number on a slide comes from the paper in [`../paper/`](../paper/), and [`../paper/CLAIMS.md`](../paper/CLAIMS.md) traces each one to its result file.

## Presenting

| Key | Action |
| --- | --- |
| `→` `Space` / `←` | Next / previous step |
| `S` | Speaker view with notes and a timer |
| `F` | Full screen |
| `O` or `Esc` | Overview of all slides |

For a PDF, open the deck with `?print-pdf` at the end of its address and print to PDF from Chromium, with margins set to none and background graphics on.

The deck loads reveal.js from jsDelivr and its fonts from Google Fonts. For an offline venue, export the PDF beforehand.

## Editing

`index.html` holds the slides and `theme.css` the design tokens and layouts. Push to `main` and the Pages workflow (`../.github/workflows/pages.yml`) republishes the deck.
