"""breakout_trace.read_trace against htsim_export.parse plus the U11 helpers on small files."""

import numpy as np
import pytest

from rnglab import breakout_trace as bt
from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab import oversub, shortest, spraypoint, traffic
from rnglab.experiments import htsim_transport, htsim_validation
from rnglab.topology import from_edges, random_regular

needs_binary = pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")
MTU = 4096


def schedule(src, dst, size, after=None) -> hc.Schedule:
    c = len(src)
    after = np.full(c, -1, dtype=np.int32) if after is None else np.asarray(after, dtype=np.int32)
    signals = np.full(c, -1, dtype=np.int32)
    barriers = int(np.unique(after[after >= 0]).size)
    if barriers:  # connection 0 signals every barrier the others wait on
        signals[0] = 0
    return hc.Schedule(src=np.asarray(src, dtype=np.int32), dst=np.asarray(dst, dtype=np.int32),
                       size=np.asarray(size, dtype=np.int64), phase=np.zeros(c, dtype=np.int8),
                       pair=np.arange(c, dtype=np.int32), after=after, signals=signals, barriers=barriers)


def fabric(parallel: bool = False):
    if parallel:  # two lanes between 0 and 1, and between 2 and 3
        topo = from_edges(6, [(0, 1), (0, 1), (1, 2), (2, 3), (2, 3), (3, 4), (4, 5), (5, 0), (0, 3), (1, 4), (2, 5)])
    else:
        topo = random_regular(12, 4, 1)
    routing = spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=1))
    hosts = hx.hosts_per_switch(topo, 2)
    return topo, routing, hosts, hx.links(topo, hosts)


def walk(rng, links: hx.Links, routing, hosts, s: hc.Schedule, packets: int, *, single=False, finish=None):
    """Synthetic trace: every packet sprays its first hop (or follows next_hop) then picks next hops
    uniformly; one entropy per connection when single. Returns flow lines' extra columns and rows."""
    lanes = {}
    for f, d in enumerate(links.tail[: links.fabric].tolist()):
        lanes.setdefault((d, int(links.head[f])), []).append(f)
    counts = {}
    for f in range(s.src.size):
        a, b = int(hosts.switch[s.src[f]]), int(hosts.switch[s.dst[f]])
        row = routing.dst_index[b]
        frng = np.random.default_rng((f, 7)) if single else rng
        for p in range(packets):
            if single:
                frng = np.random.default_rng((f, 7))
            trimmed = bool(rng.random() < 0.1)
            hops = [int(links.uplink(s.src[f]))]
            u, first = a, True
            while u != b:
                if first and routing.first_hop == "all_neighbors":
                    options = sorted({v for (x, v) in lanes if x == u})
                else:
                    options = [v for v in routing.next_hop[row, u].tolist() if v >= 0]
                v = int(frng.choice(options))
                hops.append(int(frng.choice(lanes[(u, v)])))
                u, first = v, False
            hops.append(int(links.downlink(s.dst[f])))
            for h in hops:
                c = counts.setdefault((f, h), [0, 0])
                c[0] += 1
                c[1] += not trimmed
    rows = np.array([[f, h, a, u] for (f, h), (a, u) in counts.items()], dtype=np.int64).reshape(-1, 4)
    return rows


def write_result(path, links: hx.Links, s: hc.Schedule, rows, *, finish=None, header_extra="", trace_count=None,
                 flow_lines=None, link_bytes=None):
    c = s.src.size
    finish = np.full(c, 5_000_000) if finish is None else np.asarray(finish)
    start = np.where(s.after >= 0, -1, 0)
    lb = np.arange(links.capacity.size) * 7 % 1000 if link_bytes is None else link_bytes
    lines = ["htsim-graph-result 1", "transport uec lb oblivious paths 64",
             f"linkspeed_bps 100000000000 mtu {MTU} bdp_pkt 12 rtt_ps 1000000 queue_bytes 50000" + header_extra,
             "end_ps 9000000 events 1234 wall_s 0.25", "window_ps 0 8000000", f"flows {c}"]
    lines += flow_lines if flow_lines is not None else [
        f"{i} {s.src[i]} {s.dst[i]} {s.size[i]} {start[i]} {finish[i]} 0 {s.size[i]} {s.size[i]}" for i in range(c)]
    lines.append(f"links {links.capacity.size}")
    lines += [str(int(x)) for x in lb]
    lines.append(f"trace {len(rows) if trace_count is None else trace_count}")
    lines += [" ".join(map(str, r)) for r in np.asarray(rows).tolist()]
    path.write_text("\n".join(lines) + "\n")


def case(tmp_path, *, parallel=False, packets=30, single=False, routing_for_trace=None, seed=3):
    topo, routing, hosts, links = fabric(parallel)
    h = hosts.switch.size
    src = np.arange(h)
    dst = (src + h // 2 + 1) % h
    s = schedule(src, dst, np.full(h, 20 * (MTU - hc.MSS_HEADER)))
    rows = walk(np.random.default_rng(seed), links, routing_for_trace or routing, hosts, s, packets, single=single)
    return topo, routing, hosts, links, s, rows


def reference(path, links, routing, hosts, s, lb):
    """The full-memory U11 path: parse, _illegal, _paths, _multipath, fabric hops."""
    res = hx.parse(path)
    paths, untraced = htsim_transport._paths(res.trace, s, links, lb)
    return res, {"illegal": htsim_validation._illegal(res.trace, links, routing, hosts, s.src, s.dst),
                 "multipath": htsim_validation._multipath(res.trace, links, routing, hosts, s.src),
                 "untraced": untraced, "fabric_hops": float(np.asarray(paths[:, : links.fabric].sum(axis=1)).mean()),
                 "source_links": htsim_validation._source_links(res.trace, links, hosts, s.src)}


def test_matches_the_full_parse_and_u11_helpers(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    write_result(tmp_path / "o.txt", links, s, rows, header_extra=" nic_bps 400000000000 nic_bdp_pkt 48 nic_queue_bytes 200000")
    res, st = bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s)
    ref_res, ref = reference(tmp_path / "o.txt", links, routing, hosts, s, "oblivious")

    assert res.trace.shape == (0, 4) and res.header["nic_bps"] == 400000000000 and res.header["nic_bdp_pkt"] == 48
    for k in ("src", "dst", "size", "start_us", "finish_ps", "rx_window", "rx_end", "link_bytes"):
        assert np.array_equal(getattr(res, k), getattr(ref_res, k)), k
    assert {k: v for k, v in ref_res.header.items()} == res.header
    assert st["trace_rows"] == len(rows) and st["illegal"] == ref["illegal"] == 0 and st["untraced"] == 0
    assert st["fabric_hops"] == pytest.approx(ref["fabric_hops"], rel=1e-12)
    assert st["first_hop"]["source_egress_lanes"]["mean"] == pytest.approx(ref["source_links"])
    assert st["data_packets"] == 30 * s.src.size == st["downlink_packets"] and st["lost_packets"] == 0
    trimmed = rows[links.host[rows[:, 1]] == s.dst[rows[:, 0]]]
    trimmed = trimmed[(trimmed[:, 1] - links.fabric) % 2 == 1]
    assert st["trimmed_packets"] == int((trimmed[:, 2] - trimmed[:, 3]).sum()) > 0
    fab = rows[rows[:, 1] < links.fabric]
    assert st["header_lane_crossings"] == int((fab[:, 2] - fab[:, 3]).sum())
    assert st["max_link_bytes"] == int(res.link_bytes[: links.fabric].max())
    assert st["multipath"] is None and not any(st["malformed"].values())
    # Spraypoint's later hops may return to the source switch; the proxy counts those departures.
    at_src = (rows[:, 1] < links.fabric) & (links.tail[rows[:, 1]] == hosts.switch[s.src[rows[:, 0]]])
    leave = np.bincount(rows[at_src, 0], rows[at_src, 2], minlength=s.src.size)
    assert st["first_hop"]["revisit_connections"] == int(np.count_nonzero(leave > 30))
    assert st["first_hop"]["source_egress_per_uplink"]["mean"] == pytest.approx((leave / 30).mean())


def test_row_order_and_chunk_size_do_not_change_anything(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    write_result(tmp_path / "a.txt", links, s, rows)
    write_result(tmp_path / "b.txt", links, s, rows[np.random.default_rng(1).permutation(len(rows))])
    _, a = bt.read_trace(tmp_path / "a.txt", links, routing, hosts, s)
    _, b = bt.read_trace(tmp_path / "b.txt", links, routing, hosts, s, chunk_bytes=37)
    assert a == b


def test_illegal_rows_match_the_old_check_under_the_wrong_routing(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    write_result(tmp_path / "o.txt", links, s, rows)
    wrong = shortest.build(topo)
    _, st = bt.read_trace(tmp_path / "o.txt", links, wrong, hosts, s)
    _, ref = reference(tmp_path / "o.txt", links, wrong, hosts, s, "oblivious")
    assert st["illegal"] == ref["illegal"] > 0 and st["illegal_connections"] > 0
    # A host row on another connection's uplink is illegal too.
    bad = rows.copy()
    up = bad[:, 1] == links.uplink(s.src[bad[:, 0]])
    bad[np.flatnonzero(up)[0], 1] = links.uplink((s.src[bad[np.flatnonzero(up)[0], 0]] + 1) % s.src.size)
    write_result(tmp_path / "h.txt", links, s, bad)
    _, st = bt.read_trace(tmp_path / "h.txt", links, routing, hosts, s, strict=False)
    trace = hx.parse(tmp_path / "h.txt").trace  # _paths cannot read it: one connection lost its uplink row
    assert st["illegal"] == htsim_validation._illegal(trace, links, routing, hosts, s.src, s.dst) >= 1
    assert st["malformed"]["traced_without_uplink"] == 1


def test_single_path_hops_and_multipath_follow_u11(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path, single=True)
    text = tmp_path / "o.txt"
    write_result(text, links, s, rows)
    text.write_text(text.read_text().replace("lb oblivious", "lb single"))
    _, st = bt.read_trace(text, links, routing, hosts, s)
    _, ref = reference(text, links, routing, hosts, s, "single")
    assert st["fabric_hops"] == pytest.approx(ref["fabric_hops"]) and st["multipath"] == ref["multipath"] == 0
    assert st["fabric_hops_packets"] == pytest.approx(st["fabric_hops"])  # no drops: every packet crosses every lane
    sprayed = case(tmp_path)[-1]
    write_result(text, links, s, sprayed)
    text.write_text(text.read_text().replace("lb oblivious", "lb single"))
    _, st = bt.read_trace(text, links, routing, hosts, s)
    _, ref = reference(text, links, routing, hosts, s, "single")
    assert st["multipath"] == ref["multipath"] > 0


def test_parallel_lanes_are_reported_per_lane(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path, parallel=True, packets=200)
    lb = np.zeros(links.capacity.size, dtype=np.int64)
    pair = np.flatnonzero((links.tail[: links.fabric] == 0) & (links.head[: links.fabric] == 1))
    assert pair.size == 2
    lb[pair] = [3000, 1000]  # one arc, two lanes: busiest lane 1.5 x its arc mean
    lb[np.flatnonzero(links.tail[: links.fabric] == 4)[0]] = 2000
    write_result(tmp_path / "o.txt", links, s, rows, link_bytes=lb)
    _, st = bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s)
    w = st["lanes_window"]
    assert w["max_bytes"] == 3000 == st["max_link_bytes"] and w["busiest"]["link"] == pair[0]
    assert (w["busiest"]["tail"], w["busiest"]["head"]) == (0, 1) and w["used"] == 3
    assert w["arc_max_lane_over_mean"]["max"] == pytest.approx(1.5) and w["multi_lane_arcs"] == 4
    assert w["max_utilization"] == pytest.approx(8 * 3000 / 8e-6 / 1e11)
    assert w["max_over_mean"] == pytest.approx(3000 / (6000 / links.fabric))
    t = st["lanes_trace"]
    per_lane = np.bincount(rows[:, 1], rows[:, 2], minlength=links.capacity.size)[: links.fabric]
    assert t["max_packets"] == per_lane.max() and t["arc_max_lane_over_mean"]["max"] >= 1
    nbrs = st["first_hop"]["source_neighbors"]
    assert nbrs["max"] <= 4 and st["first_hop"]["source_egress_lanes"]["max"] >= nbrs["max"]


def test_unfinished_untraced_connection_is_tolerated_but_finished_one_is_not(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    keep = rows[rows[:, 0] != 5]
    finish = np.full(s.src.size, 5_000_000)
    finish[5] = -1
    write_result(tmp_path / "o.txt", links, s, keep, finish=finish)
    _, st = bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s)
    _, ref = reference(tmp_path / "o.txt", links, routing, hosts, s, "oblivious")
    assert st["untraced"] == ref["untraced"] == 1 == st["untraced_unfinished"] == st["unfinished"]
    # Untraced connections get no invented path: fabric_hops averages the traced ones.
    c = s.src.size
    assert st["fabric_hops"] == pytest.approx(ref["fabric_hops"] * c / (c - 1))
    write_result(tmp_path / "f.txt", links, s, keep)
    with pytest.raises(bt.TraceFormatError, match="finished_untraced") as err:
        bt.read_trace(tmp_path / "f.txt", links, routing, hosts, s)
    assert err.value.stats["malformed"]["finished_without_downlink"] == 1


def test_duplicate_host_rows_are_counted_and_raise_when_strict(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    up = np.flatnonzero(rows[:, 1] == links.uplink(s.src[rows[:, 0]]))
    write_result(tmp_path / "o.txt", links, s, np.vstack([rows, rows[up[:1]]]))
    _, st = bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s, strict=False)
    assert st["malformed"]["duplicate_host_row"] == 1
    with pytest.raises(bt.TraceFormatError, match="duplicate_host_row") as err:
        bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s)
    assert err.value.stats == st


def test_accounting_checks(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    down = (rows[:, 1] >= links.fabric) & ((rows[:, 1] - links.fabric) % 2 == 1)
    up = (rows[:, 1] >= links.fabric) & ~down

    def counts(r, **kw):
        write_result(tmp_path / "o.txt", links, s, r, **kw)
        return bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s, strict=False)[1]

    more = rows.copy()
    more[np.flatnonzero(down)[0], 2:] += 5  # five packets delivered that were never sent
    st = counts(more)
    assert st["malformed"]["delivered_more_than_sent"] == 1 and st["malformed"]["switch_conservation"] >= 1
    short = rows.copy()
    short[np.flatnonzero(down)[0], 3] = 1  # finished on one untrimmed packet of twenty needed
    assert counts(short)["malformed"]["finished_short"] == 1
    lost = rows.copy()
    lost[np.flatnonzero(up)[0], 2:] += 2  # two more sent than arrived: dropped, which is legitimate
    st = counts(lost)
    assert st["lost_packets"] == 2 and not any(st["malformed"].values())
    noup = rows[~(up & (rows[:, 0] == 3))]
    assert counts(noup)["malformed"]["traced_without_uplink"] == 1
    assert counts(rows, trace_count=None)["malformed"]["trace_counts"] == 0
    zero = rows.copy()
    zero[0, 2:] = [0, 0]
    assert counts(zero)["malformed"]["trace_counts"] == 1
    oob = np.vstack([rows, [[0, links.capacity.size, 1, 1]]])
    assert counts(oob)["malformed"]["trace_index"] == 1


def test_flow_lines_must_match_the_schedule(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    c = s.src.size
    lines = [f"{i} {s.src[i]} {s.dst[i]} {s.size[i]} 0 5000000 0 {s.size[i]} {s.size[i]}" for i in range(c)]
    swapped = lines.copy()
    swapped[1] = f"1 {s.dst[1]} {s.src[1]} {s.size[1]} 0 5000000 0 1 1"
    write_result(tmp_path / "o.txt", links, s, rows, flow_lines=swapped)
    with pytest.raises(bt.TraceFormatError, match="flow_endpoint"):
        bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s)
    sized = lines.copy()
    sized[2] = f"2 {s.src[2]} {s.dst[2]} 7 0 5000000 0 1 1"
    write_result(tmp_path / "o.txt", links, s, rows, flow_lines=sized)
    with pytest.raises(bt.TraceFormatError, match="flow_size"):
        bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s)
    triggered = schedule(s.src, s.dst, s.size, after=[-1] + [0] * (c - 1))
    write_result(tmp_path / "o.txt", links, s, rows)
    with pytest.raises(bt.TraceFormatError, match="flow_start"):
        bt.read_trace(tmp_path / "o.txt", links, routing, hosts, triggered)


@pytest.mark.parametrize("mangle, message", [
    (lambda t: t.replace("htsim-graph-result 1", "htsim-graph-result 2"), "not an htsim_graph result"),
    (lambda t: t[: t.index("trace ") + 30], "truncated"),
    (lambda t: t.replace("\ntrace ", "\ntrace 1"), "truncated"),
    (lambda t: t.replace("window_ps 0 8000000\n", ""), "lacks"),
    (lambda t: t.replace("\nlinks ", "\nlinks 1"), "directed links"),
    (lambda t: _edit_trace(t, lambda r: r + " 9"), "expected 4 values"),
    (lambda t: _edit_trace(t, lambda r: r.replace(" ", "  ", 1)), "empty token"),
    (lambda t: _edit_trace(t, lambda r: r.replace(" ", " -", 1)), "unexpected byte"),
    (lambda t: _edit_trace(t, lambda r: "9" * 19 + r[r.index(" "):]), "longer than 18"),
    (lambda t: t.replace("\n0 ", "\n1 ", 1), "flow ids"),
])
def test_unreadable_files_raise_at_once(tmp_path, mangle, message):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    write_result(tmp_path / "o.txt", links, s, rows)
    path = tmp_path / "o.txt"
    path.write_text(mangle(path.read_text()))
    with pytest.raises(bt.TraceFormatError, match=message):
        bt.read_trace(path, links, routing, hosts, s, strict=False)


def test_trailing_bytes_and_repeated_header_keys_are_flagged(tmp_path):
    topo, routing, hosts, links, s, rows = case(tmp_path)
    write_result(tmp_path / "o.txt", links, s, rows, header_extra=" mtu 4096")
    path = tmp_path / "o.txt"
    path.write_text(path.read_text() + "0 0 1 1\n")
    _, st = bt.read_trace(path, links, routing, hosts, s, strict=False)
    assert st["malformed"]["trailing_data"] == 1 and st["malformed"]["duplicate_header_key"] == 1


def _edit_trace(text: str, fix) -> str:
    head, body = text.split("\ntrace ", 1)
    count, first, rest = body.split("\n", 2)
    return f"{head}\ntrace {count}\n{fix(first)}\n{rest}"


@needs_binary
@pytest.mark.parametrize("lb", ["oblivious", "weighted", "single", "reps"])
def test_real_run_agrees_with_the_full_parse(tmp_path, lb):
    topo = random_regular(16, 4, 1)
    routing = spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=1))
    hosts = hx.hosts_per_switch(topo, 4)
    links = hx.write_graph(tmp_path / "g.txt", topo, routing, hosts)
    src, dst = htsim_validation._host_pairs(np.arange(16), 4, traffic.permutation(np.arange(16), 1))
    s = schedule(src, dst, np.full(src.size, 64 * (MTU - hc.MSS_HEADER)))
    hc.write(tmp_path / "m.cm", hosts.switch.size, s)
    weights = None
    if lb == "weighted":  # every row written, so the weighted pick runs with the even outcome
        weights = tmp_path / "w.txt"
        hx.write_weights(weights, topo, routing, oversub.even_split(topo, routing), every_row=True)
        lb = "oblivious"
    full = hx.run(tmp_path / "g.txt", tmp_path / "m.cm", tmp_path / "o.txt", lb=lb, paths=256, end_us=2000,
                  trace=True, weights=weights)
    res, st = bt.read_trace(tmp_path / "o.txt", links, routing, hosts, s)
    _, ref = reference(tmp_path / "o.txt", links, routing, hosts, s, lb)
    assert np.array_equal(res.finish_ps, full.finish_ps) and np.array_equal(res.link_bytes, full.link_bytes)
    assert st["unfinished"] == 0 and st["untraced"] == ref["untraced"] == 0 and st["illegal"] == ref["illegal"] == 0
    assert st["trace_rows"] == full.trace.shape[0]
    assert st["fabric_hops"] == pytest.approx(ref["fabric_hops"], rel=1e-12)
    if lb == "single":
        assert st["multipath"] == ref["multipath"] == 0
    up = full.trace[full.trace[:, 1] == links.uplink(s.src[full.trace[:, 0]])]
    assert st["data_packets"] == int(up[:, 2].sum())
