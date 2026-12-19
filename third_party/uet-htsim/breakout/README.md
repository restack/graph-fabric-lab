# htsim_breakout patch

`htsim_breakout.patch` turns a copy of `../overlay` into `htsim_breakout`: `htsim_graph` with a NIC rate apart from the fabric lane rate. `scripts/p3u21_build.sh` runs after `../build.sh`. It copies the overlay to `build/breakout/overlay`, applies the patch there and writes `build/htsim_breakout`. `overlay/`, upstream and `build/htsim_graph` stay as they are.

Inputs, options and output are `htsim_graph`'s. `-linkspeed_gbps L` sets one fabric lane. The graph's host speed `s` must be the same for every host, and it sets the NIC rate `N = L·s`. For example, 4×100G lanes are parallel links with `-linkspeed_gbps 100` and `s = 4`. A 400G unit control uses `-linkspeed_gbps 400` and `s = 1`. With `K = max_switch_hops`:

| Quantity | Value |
| --- | --- |
| `rtt_ps` | `2·((K+2)·hop + (K+1)·switch) + (mtu+64)·8·(K/L + 2/N)` |
| `bdp_pkt` | `ceil(rtt·L/8/mtu)`: fabric output queue, ECN at 0.2 and 0.8 of it |
| `nic_bdp_pkt` | `ceil(rtt·N/8/mtu)`: host downlink queue, ECN at 0.2 and 0.8 of it |
| NSCC | `initNsccParams(rtt, N)`; each flow's `maxwnd = 1.5·rtt·N/8` |
| `-q P` | `P` packets on every switch output |
| `-q_bdp X` | `ceil(X·BDP)` of each output's own speed |

The header adds the line `nic_bps N nic_bdp_pkt B nic_queue_bytes Q`. `linkspeed_bps`, `bdp_pkt` and `queue_bytes` stay in fabric units, so `rnglab.htsim_export.SimResult.rate()` reports lanes. A full 400G NIC reads 4. Trace rows stream from the counting map in `htsim_graph`'s row order. When `N = L`, the output matches `htsim_graph`'s bit for bit, apart from `wall_s` and the added line. `tests/test_p3u21_simulator.py` checks this.

Pitfalls:

- A NIC rate other than `L` requires `-transport uec`. PFC thresholds and the DCQCN `K` are single upstream statics that apply to every port.
- `-lb single` keeps one entropy, so a flow stays on one lane at `1/s` of the NIC rate. Only spraying reaches the NIC rate.
- `rtt` is the unloaded RTT of the longest route. It includes no queueing.

To change the patch, edit a copy of `overlay/` and run `diff -ruN a b` against a clean copy. Strip the timestamps from the `---` and `+++` lines.
