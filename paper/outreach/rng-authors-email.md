# Email draft to the RNG authors

- Status: draft for the author to edit and send from their own mail client. Not sent.
- To: the RNG paper's corresponding author (arXiv 2604.15261v3 lists Giacomo Bernardi, Ratul Mahajan, C. Seshadhri et al.). Find the current address on the paper or the authors' pages.
- Attach: the paper PDF (`paper/main.pdf`) once revised.

---

**Subject:** Questions on RNG's oversubscription LP before posting a follow-up preprint

Dear Dr. Mahajan and co-authors,

I am an independent researcher who reimplemented RNG from your paper ("RNG: Flat Datacenter Networks at Scale", arXiv 2604.15261v3) to study whether a non-blocking RNG could serve AI training fabrics. Your paper was clear enough that most of its evaluation reproduced: Figures 7, 11, 12 (Spraypoint and 8-shortest), 14, and Figure 13 in direction. I plan to post the follow-up to arXiv and would like to describe your work accurately. May I ask a few questions?

1. **The LP's split.** In section 9.1, does the multi-commodity flow LP choose how each pair's traffic divides across Spraypoint paths, or is the split fixed to the ECMP even split? We assumed the former, since a fixed split leaves nothing to optimize. Our main result depends on this reading: under the LP's split, our reimplementation matches your numbers, while an even split gives 3.6-12 times higher oversubscription.
2. **The production benchmark.** Section 8 reports parity with a fat tree for a multipath transport whose sender spreads data over tens of flowlets and uses latency as one signal when picking a flowlet. Is anything public about the other signals or how the choice is weighted? We did not simulate that transport and want to say so precisely.
3. **Simulation graphs.** For Figures 7, 11 and 12, were the graphs random regular graphs, configuration-model graphs, or ShuffleBox-built graphs? Figure 7 at p = 16 matches us best with a mean distinct degree of about 62 rather than 64.
4. **Figure 13's fat tree.** How many ToRs per pod did it use? We matched your curves with 24-ToR pods and four parallel ToR-aggregation links at 128 ports.

Any of these would help, and I am glad to share the draft, the code and the result files. Thank you for publishing the design in such detail.

Best regards,
Yeongpil Yoon
Independent Researcher
