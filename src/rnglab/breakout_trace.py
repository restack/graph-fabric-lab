"""Read an htsim_graph result with -trace in bounded memory and summarize what the trace shows.

`htsim_export.parse` holds every trace row as Python lists, then an int64[K, 4] array, and
`htsim_validation._illegal` gathers next_hop[row(t), u] as an int32[K, k] array. At 10,240 NICs
and 1e8 rows that ran a P3-U11 worker past 39.9 GiB (phase3/notes/u11.md section 7). `read_trace`
reads the same "htsim-graph-result 1" file once, the trace in byte chunks, keeps per-connection,
per-link and per-switch accumulators, and returns a SimResult whose trace is empty (0, 4) with a
stats dict in place of the rows. It does not build the [C, D] path matrix, maxmin or fluid models.

Every number below comes from htsim_graph's trace (overlay/graph_switch.cpp GraphSwitch::count):
a row "flow link all untrimmed" counts the data packets of one connection that arrived at the
far end of one directed link over the whole run, trimmed headers included in `all`. A host
uplink row is counted at the source switch, a downlink row when the destination switch hands
the packet to the downlink queue, so trims or drops at the downlink queue itself are not seen.
Rows come from a hash map: order is arbitrary and each (flow, link) appears at most once.

stats (schema "rnglab.breakout_trace/1", JSON-ready):

  schema, transport, lb        the schema tag and the header's transport and lb
  connections                  C, flow lines (== schedule connections)
  trace_rows                   trace rows read (== the "trace K" count)
  unfinished                   connections with finish_ps -1 (tolerated, counted)
  untraced                     connections without any trace row (U11's "untraced")
  untraced_unfinished          of those, unfinished; an untraced finished connection is malformed
  illegal                      trace rows the routing does not allow, with _illegal's rule: a fabric
                               link (u, v) needs v among next_hop[row(t), u], or u the source switch
                               when first_hop is all_neighbors; parallel lanes of an allowed (u, v)
                               are all allowed. A host link must be the connection's own up/downlink.
  illegal_connections          connections with at least one illegal row
  multipath                    lb single only (else None): connections that left some switch on more
                               lanes than one path allows (2 at a spraying source), as _multipath
  fabric_hops                  U11 convention (htsim_transport._paths): lb single -> mean distinct
                               fabric lanes per connection; otherwise mean of a connection's fabric
                               packets over its own uplink packets. Mean over traced connections
                               only; untraced connections are counted in `untraced`, not given a path.
  fabric_hops_packets          the packet-normalized mean, for every lb
  fabric_lanes                 {mean, min, max} distinct fabric lanes per traced connection
  data_packets                 sum of host uplink `all`: data packets the NICs put on their uplinks,
                               header_only included (retransmissions are new packets)
  downlink_packets             sum of host downlink `all`
  trimmed_packets              sum over connections of downlink (all - untrimmed): headers that
                               reached the destination switch trimmed. Excludes trims at the
                               downlink queue and headers dropped before the destination switch.
  lost_packets                 data_packets - downlink_packets: dropped before the destination switch
  header_lane_crossings        sum over fabric rows of (all - untrimmed): fabric lane crossings made
                               by trimmed headers (one header can count on several lanes)
  max_link_bytes               max over fabric lanes of the window's link_bytes
  lanes_window                 fabric lanes, window bytes (link_bytes): lanes, used, max_bytes,
                               mean_bytes (all lanes), max_over_mean, max_utilization (busiest lane's
                               bytes over what it carries in the window), busiest {link, tail, head},
                               and parallel lanes of one switch pair: multi_lane_arcs,
                               arc_max_lane_over_mean {max, mean} (busiest lane over its arc's lane
                               mean, over directed arcs with >= 2 lanes and some bytes; 1 is even)
  lanes_trace                  same per-lane view over the whole run in trace packets (`all`, headers
                               count as packets): max_packets, mean_packets, max_over_mean, busiest,
                               arc_max_lane_over_mean
  first_hop                    traced connections whose switches differ and with an uplink row:
                               connections; source_egress_lanes {mean, min, max}, the distinct fabric
                               lanes the connection's packets left the source switch on;
                               source_neighbors {mean, min, max}, distinct switches those lanes reach;
                               source_egress_per_uplink {mean, max}, packets leaving the source switch
                               over uplink packets; revisit_connections, connections where that ratio
                               exceeds 1. PROXY: a packet that comes back to its source switch and
                               leaves again counts here too, so these are upper bounds on first-hop
                               width; revisit_connections is a lower bound on connections with
                               revisits (drops at the source pull the ratio down).
  malformed                    {check: count} of records that cannot come from a correct run of
                               this graph and schedule (see `MALFORMED`); all zero on a clean file

Anything that stops the read (wrong magic, a missing or short section, a section count that
disagrees with the graph or schedule, bad bytes or token counts in a line) raises
TraceFormatError at once. Record-level problems are counted in stats["malformed"]; with
strict=True (default) a nonzero count raises TraceFormatError after the read, carrying the stats.
"""

from pathlib import Path

import numpy as np

from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab.routing import Routing

SCHEMA = "rnglab.breakout_trace/1"
CHUNK_BYTES = 8 << 20
REQUIRED_HEADER = ("transport", "lb", "paths", "linkspeed_bps", "mtu", "bdp_pkt", "rtt_ps", "queue_bytes",
                   "end_ps", "events", "wall_s", "window_ps")
MALFORMED = (
    "duplicate_header_key",      # a header key written twice
    "flow_endpoint",             # flow line src/dst differ from the schedule
    "flow_size",                 # flow line size differs from the schedule
    "flow_start",                # start_us is not -1 (trigger) / 0 as the schedule says
    "flow_values",               # a negative or non-integer count, finish_ps < -1, rx_window decreasing
    "trace_index",               # flow or link index out of range
    "trace_counts",              # all < 1 or untrimmed > all
    "duplicate_host_row",        # a connection with two uplink rows or two downlink rows
    "traced_without_uplink",     # rows for a connection that never crossed its uplink
    "delivered_more_than_sent",  # downlink all > uplink all
    "finished_untraced",         # finished but no trace row
    "finished_without_downlink", # finished but no own downlink row
    "finished_short",            # finished with fewer untrimmed downlink packets than its size needs (uec)
    "switch_conservation",       # a switch forwarded more packets (all or untrimmed) than arrived
    "trailing_data",             # bytes after the trace section
)

_SPACE, _NL = 32, 10
_INT_BYTES = np.zeros(256, dtype=bool)
_INT_BYTES[ord("0") : ord("9") + 1] = True
_INT_BYTES[[_SPACE, _NL]] = True
_NUM_BYTES = _INT_BYTES.copy()
_NUM_BYTES[[ord(c) for c in "-+.eE"]] = True


class TraceFormatError(ValueError):
    def __init__(self, message: str, stats: dict | None = None):
        super().__init__(message)
        self.stats = stats


def read_trace(path: Path, links: hx.Links, routing: Routing, hosts: hx.Hosts, schedule: hc.Schedule, *,
               strict: bool = True, chunk_bytes: int = CHUNK_BYTES) -> tuple[hx.SimResult, dict]:
    """Parse and check an htsim_graph -trace result for this graph and schedule; see the module
    docstring for the stats schema."""
    if np.any(routing.dst_index[hosts.switch] < 0):
        raise ValueError("a host sits on a switch that is not a routing destination")
    path = Path(path)
    bad = dict.fromkeys(MALFORMED, 0)
    with open(path, "rb") as fh:
        lines = _Lines(fh, chunk_bytes, path)
        header = _header(lines, bad)
        flows = _flows(lines, schedule, bad)
        link_bytes = _link_bytes(lines, links)
        acc = _Accumulator(links, routing, hosts, schedule, header)
        acc.read(lines, bad)
        if lines.buf or fh.read(1):
            bad["trailing_data"] += 1
    res = hx.SimResult(header=header, src=schedule.src.astype(np.int32), dst=schedule.dst.astype(np.int32),
                       size=flows[:, 3].astype(np.int64), start_us=flows[:, 4], finish_ps=flows[:, 5].astype(np.int64),
                       rx_window=flows[:, 6:8].astype(np.int64), rx_end=flows[:, 8].astype(np.int64),
                       link_bytes=link_bytes, trace=np.empty((0, 4), dtype=np.int64))
    stats = acc.stats(res, bad)
    if strict and any(stats["malformed"].values()):
        found = {k: v for k, v in stats["malformed"].items() if v}
        raise TraceFormatError(f"{path}: malformed records {found}", stats)
    return res, stats


class _Lines:
    """Line-oriented reads of a binary file: single lines, or blocks of whole lines."""

    def __init__(self, fh, chunk: int, path: Path):
        self.fh, self.chunk, self.path = fh, chunk, path
        self.buf = b""
        self.line_no = 0  # lines consumed

    def _more(self) -> bool:
        data = self.fh.read(self.chunk)
        self.buf += data
        return bool(data)

    def peek(self) -> bytes:
        start = 0
        while (end := self.buf.find(b"\n", start)) < 0:
            start = len(self.buf)
            if not self._more():
                raise TraceFormatError(f"{self.path}: truncated at line {self.line_no + 1}")
        return self.buf[:end]

    def line(self) -> str:
        text = self.peek()
        self.buf = self.buf[len(text) + 1 :]
        self.line_no += 1
        try:
            return text.decode("ascii")
        except UnicodeDecodeError:
            raise TraceFormatError(f"{self.path}: non-ASCII header line {self.line_no}") from None

    def blocks(self, count: int):
        """Yield (bytes ending in a newline, first line number, lines) until `count` lines."""
        remaining = count
        while remaining:
            if len(self.buf) < self.chunk:
                self._more()
            found = self.buf.count(b"\n")
            if found == 0:
                if not self._more():
                    raise TraceFormatError(f"{self.path}: truncated at line {self.line_no + 1}, "
                                           f"{remaining} of {count} lines missing")
                continue
            if found > remaining:
                cut = int(np.flatnonzero(np.frombuffer(self.buf, dtype=np.uint8) == _NL)[remaining - 1])
                found = remaining
            else:
                cut = self.buf.rfind(b"\n")
            block, self.buf = self.buf[: cut + 1], self.buf[cut + 1 :]
            first = self.line_no + 1
            self.line_no += found
            remaining -= found
            yield block, first, found

    def section(self, name: str) -> int:
        words = self.line().split()
        if len(words) != 2 or words[0] != name or not words[1].isdigit():
            raise TraceFormatError(f"{self.path}: line {self.line_no}: expected '{name} <count>'")
        return int(words[1])


def _values(lines: _Lines, block: bytes, first: int, count: int, cols: int, allowed: np.ndarray,
            dtype) -> np.ndarray:
    """[count, cols] numbers of a block after checking every line holds `cols` tokens of allowed bytes."""
    a = np.frombuffer(block, dtype=np.uint8)

    def fail(pos: int, why: str):
        line = first + int(np.count_nonzero(a[:pos] == _NL))
        raise TraceFormatError(f"{lines.path}: line {line}: {why}")

    wrong = np.flatnonzero(~allowed[a])
    if wrong.size:
        fail(int(wrong[0]), f"unexpected byte {bytes(a[wrong[0] : wrong[0] + 1])!r}")
    seps = np.flatnonzero((a == _SPACE) | (a == _NL))
    width = np.diff(seps, prepend=-1) - 1
    if width.min() < 1:
        fail(int(seps[np.argmin(width)]), "empty token")
    if width.max() > 18:
        fail(int(seps[np.argmax(width)]), "token longer than 18 bytes")
    ends = np.flatnonzero(a == _NL)
    tokens = np.diff(np.searchsorted(seps, ends, side="right"), prepend=0)
    if np.any(tokens != cols):
        fail(int(ends[np.flatnonzero(tokens != cols)[0]]), f"expected {cols} values per line")
    values = np.fromstring(block, dtype=dtype, sep=" ")
    if values.size != count * cols:
        raise TraceFormatError(f"{lines.path}: lines {first}-{first + count - 1}: unparsable number")
    return values.reshape(count, cols)


def _header(lines: _Lines, bad: dict) -> dict:
    if lines.line() != f"htsim-graph-result {hx.FORMAT}":
        raise TraceFormatError(f"{lines.path}: not an htsim_graph result")
    header: dict = {}
    while not lines.peek().startswith(b"flows "):
        words = lines.line().split()
        if not words:
            raise TraceFormatError(f"{lines.path}: line {lines.line_no}: empty header line")
        if words[0] == "window_ps":
            if len(words) != 3:
                raise TraceFormatError(f"{lines.path}: line {lines.line_no}: window_ps needs two values")
            pairs = [("window_ps", (int(words[1]), int(words[2])))]
        elif len(words) % 2:
            raise TraceFormatError(f"{lines.path}: line {lines.line_no}: header keys and values do not pair")
        else:
            pairs = [(k, hx._number(v)) for k, v in zip(words[0::2], words[1::2])]
        for key, value in pairs:
            bad["duplicate_header_key"] += key in header
            header[key] = value
    missing = [k for k in REQUIRED_HEADER if k not in header]
    if missing:
        raise TraceFormatError(f"{lines.path}: header lacks {missing}")
    return header


def _flows(lines: _Lines, s: hc.Schedule, bad: dict) -> np.ndarray:
    count = lines.section("flows")
    if count != s.src.size:
        raise TraceFormatError(f"{lines.path}: {count} flows, the schedule has {s.src.size} connections")
    parts = [_values(lines, block, first, n, 9, _NUM_BYTES, np.float64) for block, first, n in lines.blocks(count)]
    flows = np.concatenate(parts) if parts else np.empty((0, 9))
    if not np.array_equal(flows[:, 0], np.arange(count)):
        raise TraceFormatError(f"{lines.path}: flow ids are not 0..{count - 1} in order")
    ints = np.delete(flows, 4, axis=1)
    bad["flow_values"] += int(np.count_nonzero(
        (ints != np.round(ints)).any(axis=1) | (np.abs(ints) >= 2.0 ** 53).any(axis=1)
        | (np.delete(ints, 4, axis=1) < 0).any(axis=1) | (flows[:, 5] < -1) | (flows[:, 7] < flows[:, 6])))
    bad["flow_endpoint"] += int(np.count_nonzero((flows[:, 1] != s.src) | (flows[:, 2] != s.dst)))
    bad["flow_size"] += int(np.count_nonzero(flows[:, 3] != s.size))
    bad["flow_start"] += int(np.count_nonzero(flows[:, 4] != np.where(s.after >= 0, -1.0, 0.0)))
    return flows


def _link_bytes(lines: _Lines, links: hx.Links) -> np.ndarray:
    count = lines.section("links")
    if count != links.capacity.size:
        raise TraceFormatError(f"{lines.path}: {count} links, the graph has {links.capacity.size} directed links")
    parts = [_values(lines, block, first, n, 1, _INT_BYTES, np.int64)[:, 0] for block, first, n in lines.blocks(count)]
    return np.concatenate(parts) if parts else np.empty(0, dtype=np.int64)


class _Accumulator:
    """Per-connection, per-lane and per-switch sums over trace chunks."""

    def __init__(self, links: hx.Links, routing: Routing, hosts: hx.Hosts, s: hc.Schedule, header: dict):
        self.links, self.routing, self.s, self.header = links, routing, s, header
        c, d = s.src.size, links.capacity.size
        n = routing.next_hop.shape[1]
        self.n, self.c, self.d = n, c, d
        self.spray = routing.first_hop == "all_neighbors"
        self.s_sw = hosts.switch[s.src].astype(np.int64)
        self.t_sw = hosts.switch[s.dst].astype(np.int64)
        self.row = routing.dst_index[self.t_sw].astype(np.int64)
        # legal[(row * n + u) * n + v]: v is a next hop of u toward the destination of `row`.
        rows, us, ks = np.nonzero(routing.next_hop >= 0)
        self.legal = np.zeros(routing.next_hop.shape[0] * n * n, dtype=bool)
        self.legal[(rows.astype(np.int64) * n + us) * n + routing.next_hop[rows, us, ks]] = True
        z = lambda: np.zeros(c, dtype=np.int64)  # noqa: E731
        self.rows, self.illegal_rows = z(), z()
        self.up_rows, self.up_all, self.up_untr = z(), z(), z()
        self.down_rows, self.down_all, self.down_untr = z(), z(), z()
        self.fabric_rows, self.fabric_all = z(), z()
        self.src_rows, self.src_all = z(), z()
        self.src_nbr = np.zeros(c * n, dtype=bool)
        self.single = header["lb"] == "single"
        self.per_switch = np.zeros(c * n, dtype=np.uint8) if self.single else None
        self.lane_all = np.zeros(d, dtype=np.int64)
        self.sw_in, self.sw_out = np.zeros((2, n), dtype=np.int64), np.zeros((2, n), dtype=np.int64)
        self.trace_rows = 0
        self.header_lane = 0

    def read(self, lines: _Lines, bad: dict) -> None:
        count = lines.section("trace")
        for block, first, n in lines.blocks(count):
            self._chunk(_values(lines, block, first, n, 4, _INT_BYTES, np.int64), bad)
        self.trace_rows = count

    def _chunk(self, t: np.ndarray, bad: dict) -> None:
        c, d, n, L = self.c, self.d, self.n, self.links
        flow, link, a, u_ = t[:, 0], t[:, 1], t[:, 2], t[:, 3]
        ok = (flow >= 0) & (flow < c) & (link >= 0) & (link < d)
        bad["trace_index"] += int(np.count_nonzero(~ok))
        counts = (a >= 1) & (u_ >= 0) & (u_ <= a)
        bad["trace_counts"] += int(np.count_nonzero(ok & ~counts))
        if not ok.all():
            flow, link, a, u_ = flow[ok], link[ok], a[ok], u_[ok]
        bins = lambda idx, w=None, m=c: np.bincount(idx, w, minlength=m).astype(np.int64)  # noqa: E731
        self.rows += bins(flow)
        self.lane_all += bins(link, a, d)
        tail, head = L.tail[link].astype(np.int64), L.head[link].astype(np.int64)
        for k, w in enumerate((a, u_)):
            self.sw_in[k] += bins(head[head >= 0], w[head >= 0], n)
            self.sw_out[k] += bins(tail[tail >= 0], w[tail >= 0], n)

        fabric = link < L.fabric
        host = ~fabric
        hl = link[host] - L.fabric
        up = hl % 2 == 0
        hf = flow[host]
        own = np.where(up, self.s.src[hf], self.s.dst[hf]) == L.host[link[host]]
        ha, hu = a[host], u_[host]
        for sel, rows_, all_, untr in ((own & up, self.up_rows, self.up_all, self.up_untr),
                                       (own & ~up, self.down_rows, self.down_all, self.down_untr)):
            rows_ += bins(hf[sel])
            all_ += bins(hf[sel], ha[sel])
            untr += bins(hf[sel], hu[sel])
        self.illegal_rows += bins(hf[~own])

        ff, fa, fu, fv = flow[fabric], a[fabric], tail[fabric], head[fabric]
        s_sw = self.s_sw[ff]
        legal = self.legal[(self.row[ff] * n + fu) * n + fv] | (self.spray & (fu == s_sw))
        self.illegal_rows += bins(ff[~legal])
        self.fabric_rows += bins(ff)
        self.fabric_all += bins(ff, fa)
        at_src = fu == s_sw
        self.src_rows += bins(ff[at_src])
        self.src_all += bins(ff[at_src], fa[at_src])
        self.src_nbr[ff[at_src] * n + fv[at_src]] = True
        self.header_lane += int((fa - u_[fabric]).sum())
        if self.single:
            keys, k = np.unique(ff * n + fu, return_counts=True)
            self.per_switch[keys] = np.minimum(self.per_switch[keys].astype(np.int64) + k, 255).astype(np.uint8)

    def stats(self, res: hx.SimResult, bad: dict) -> dict:
        s, L, n = self.s, self.links, self.n
        traced = self.rows > 0
        finished = res.finish_ps >= 0
        bad["duplicate_host_row"] += int(np.count_nonzero((self.up_rows > 1) | (self.down_rows > 1)))
        bad["traced_without_uplink"] += int(np.count_nonzero(traced & (self.up_rows == 0)))
        bad["delivered_more_than_sent"] += int(np.count_nonzero(self.down_all > self.up_all))
        bad["finished_untraced"] += int(np.count_nonzero(finished & ~traced))
        bad["finished_without_downlink"] += int(np.count_nonzero(finished & (self.down_rows == 0)))
        if self.header["transport"] == "uec":
            needed = np.ceil(s.size / (self.header["mtu"] - hc.MSS_HEADER)).astype(np.int64)
            bad["finished_short"] += int(np.count_nonzero(finished & (self.down_untr < needed)))
        bad["switch_conservation"] += int(np.count_nonzero((self.sw_out > self.sw_in).any(axis=0)))

        sent = traced & (self.up_all > 0)
        hops_pkt = self.fabric_all[sent] / self.up_all[sent]
        lanes = self.fabric_rows[sent]
        multipath = None
        if self.single:
            flat = np.flatnonzero(self.per_switch)
            f, sw = flat // n, flat % n
            allowed = np.where(self.spray & (sw == self.s_sw[f]), 2, 1)
            multipath = int(np.unique(f[self.per_switch[flat] > allowed]).size)
        wide = sent & (self.s_sw != self.t_sw)
        nbrs = self.src_nbr.reshape(self.c, n).sum(axis=1)
        ratio = self.src_all[wide] / self.up_all[wide]
        data = int(self.up_all.sum())
        down = int(self.down_all.sum())
        return {
            "schema": SCHEMA, "transport": self.header["transport"], "lb": self.header["lb"],
            "connections": int(self.c), "trace_rows": int(self.trace_rows),
            "unfinished": int(np.count_nonzero(~finished)),
            "untraced": int(np.count_nonzero(~traced)),
            "untraced_unfinished": int(np.count_nonzero(~traced & ~finished)),
            "illegal": int(self.illegal_rows.sum()),
            "illegal_connections": int(np.count_nonzero(self.illegal_rows)),
            "multipath": multipath,
            "fabric_hops": _mean(lanes if self.single else hops_pkt),
            "fabric_hops_packets": _mean(hops_pkt),
            "fabric_lanes": _spread(lanes),
            "data_packets": data, "downlink_packets": down,
            "trimmed_packets": int((self.down_all - self.down_untr).sum()),
            "lost_packets": data - down,
            "header_lane_crossings": self.header_lane,
            "max_link_bytes": int(res.link_bytes[: L.fabric].max()) if L.fabric else 0,
            "lanes_window": self._lanes(res.link_bytes[: L.fabric].astype(np.float64), res, "bytes"),
            "lanes_trace": self._lanes(self.lane_all[: L.fabric].astype(np.float64), None, "packets"),
            "first_hop": {
                "connections": int(np.count_nonzero(wide)),
                "source_egress_lanes": _spread(self.src_rows[wide]),
                "source_neighbors": _spread(nbrs[wide]),
                "source_egress_per_uplink": {"mean": _mean(ratio), "max": float(ratio.max()) if ratio.size else None},
                "revisit_connections": int(np.count_nonzero(ratio > 1)),
            },
            "malformed": dict(bad),
        }

    def _lanes(self, x: np.ndarray, res: hx.SimResult | None, unit: str) -> dict:
        L = self.links
        if x.size == 0:
            return {"lanes": 0}
        busiest = int(np.argmax(x))
        mean = float(x.mean())
        out = {"lanes": int(x.size), "used": int(np.count_nonzero(x)), f"max_{unit}": float(x[busiest]),
               f"mean_{unit}": mean, "max_over_mean": float(x[busiest] / mean) if mean > 0 else None,
               "busiest": {"link": busiest, "tail": int(L.tail[busiest]), "head": int(L.head[busiest])}}
        if res is not None:
            out["max_utilization"] = float(8.0 * x[busiest] / res.window_s
                                           / (res.header["linkspeed_bps"] * L.capacity[busiest]))
        arcs = L.arc
        width = np.bincount(arcs)
        total = np.bincount(arcs, x)
        top = np.zeros(width.size)
        np.maximum.at(top, arcs, x)
        multi = (width >= 2) & (total > 0)
        skew = top[multi] / (total[multi] / width[multi])
        out["multi_lane_arcs"] = int(np.count_nonzero(width >= 2))
        out["arc_max_lane_over_mean"] = {"max": float(skew.max()) if skew.size else None, "mean": _mean(skew)}
        return out


def _mean(x: np.ndarray):
    return float(np.mean(x)) if np.size(x) else None


def _spread(x: np.ndarray) -> dict:
    x = np.asarray(x)
    if not x.size:
        return {"mean": None, "min": None, "max": None}
    return {"mean": float(x.mean()), "min": int(x.min()), "max": int(x.max())}
