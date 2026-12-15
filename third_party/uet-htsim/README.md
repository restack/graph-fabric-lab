# uet-htsim with GraphSwitch

[uet-htsim](https://github.com/ultraethernet/uet-htsim), the Ultra Ethernet Consortium's htsim, pinned at the commit in `COMMIT`, plus an overlay that runs it on any switch graph with routing tables written by `rnglab.htsim_export`.

| Path | Contents | In git |
| --- | --- | --- |
| `COMMIT` | Pinned upstream commit, `65ea315b25725df9791a5b93b61cbd6938cba0a8` (main, 2026-02-11) | yes |
| `build.sh` | Clones upstream into `src/` at `COMMIT` if needed, refuses a modified checkout, builds `build/htsim_graph` | yes |
| `overlay/` | `GraphSwitch`, `GraphTopology`, `UecMpFlowlet`, `main_graph.cpp` (the `htsim_graph` binary) and the CMake project that adds upstream as a subdirectory | yes |
| `LICENSE-htsim`, `LICENSE-Transport-WG.txt` | Upstream's licenses, both BSD 2-Clause (UCL, UPB, Broadcom; Ultra Ethernet Consortium) | yes |
| `src/`, `build/` | Upstream checkout and build outputs | no |

Build with `third_party/uet-htsim/build.sh` (about 10 s with 12 jobs, g++ 13, CMake 3.16 or later). Upstream is never patched: the overlay links upstream's `htsim` and `htsim_dc` libraries and uses its headers. `freeBSDHash` comes from upstream's `fat_tree_switch.h`, and `GraphSwitch::receivePacket` follows `FatTreeSwitch::receivePacket`.

`overlay/main_graph.cpp` lists the binary's options, and `overlay/graph_topology.h` defines the graph file. `src/rnglab/htsim_export.py` writes both input files and parses the output.

## PFC observation

With lossless input queues, `-pfc_window FILE` records the resume threshold in bytes and identifies directed fabric outputs that stayed paused without completing service throughout `-window_us`. A `held A B N` row counts the N bytes already queued on output B at the start that still charge the input on directed link A. Host inputs and packets added later are excluded. The monitor checks its byte count against the upstream FIFO at both boundaries. See the [P3-U13 analysis](../../phase3/notes/u13.md).

## Known upstream limits at this commit

- `UecSrc` sends nothing for a flow of size 0, so `htsim_graph` gives UEC flows of size 0 a size of 2^40 bytes.
- `UecSrc::connectPort` and `RoceSrc::connect` read a connection's start as whole microseconds. The comment in `connection_matrix.cpp` says picoseconds.
- DCQCN (`-dcqcn`) grows memory without bound. Upstream's own `htsim_roce -dcqcn 30` on its 128-node fat tree used 4 GB in 57 s and finished 13 of 128 flows. Plain RoCE finished all 128 in 0.57 s.
