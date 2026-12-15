// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
/*
 * htsim_graph: UEC, RoCE or DCQCN transports on a GraphTopology (graph_topology.h).
 *
 *   htsim_graph -graph G.txt -tm M.cm -o OUT.txt [options]
 *
 * The connection matrix is upstream's format ("Nodes H", "Connections C",
 * "<src>-><dst> id <k> start <us> size <bytes> [trigger ...]"); size 0 is a flow that never
 * ends. Start times are whole microseconds, which is how UecSrc and RoceSrc read them.
 *
 * Options (defaults in brackets):
 *   -transport uec|roce|dcqcn [uec]
 *   -lb single|oblivious|reps|bitmap|mixed|flowlet [single]  UEC entropy per packet:
 *        single keeps one entropy per connection (one path), flowlet draws a new one after an
 *        idle gap, the others are upstream's UecMultipath sprayers. RoCE and DCQCN always
 *        keep one entropy per connection.
 *   -paths N [256]               entropy values for oblivious/reps/bitmap/mixed, a power of 2
 *   -flowlet_gap_us X [10]
 *   -linkspeed_gbps X [100]      one link unit
 *   -mtu B [4096]
 *   -hop_latency_us X [1]  -switch_latency_us X [0]
 *   -end_us X [1000]             simulated time to stop at
 *   -window_us A B [end/2 end]   throughput and link-byte window
 *   -q PKTS                      switch queue size [UEC: 1 BDP; RoCE/DCQCN: 8 BDP]
 *   -q_bdp X                     switch queue size ceil(X * BDP) packets, for any transport; ECN
 *                                and PFC thresholds stay where they are
 *   -no_ecn                      UEC: no ECN marking
 *   -pfc_pkts LOW HIGH [lossless input thresholds, default 0.5 and 1 BDP]
 *   -pfc_window FILE   record continuously paused fabric outputs and retained bytes (PFC only)
 *   -dcqcn_k PKTS [BDP/5]        DCQCN marking threshold
 *   -lossy                       RoCE/DCQCN on drop-tail queues instead of PFC (lossless input)
 *   -trace                       write per-(flow, link) data packet counts, all and untrimmed
 *   -weights FILE                per-link weights for the switches' pick (graph_topology.h)
 *   -stdout FILE                 keep upstream's console output there; dropped by default
 *                                (DCQCN prints a line per rate update)
 *   -seed N [1]
 *
 * The output file lists, per flow, the wire bytes of the unique data packets its sink had
 * delivered in order at the window's start, at its end and when the run stopped, plus its
 * finish time; per directed link, the bytes that crossed it inside the window; with -trace, the
 * data packets of each flow on each link over the whole run, all and untrimmed; and the event
 * count and wall time of the run.
 */

#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>
#include <functional>
#include <iostream>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "connection_matrix.h"
#include "dcqcn.h"
#include "eventlist.h"
#include "graph_topology.h"
#include "queue_lossless_input.h"
#include "queue_lossless_output.h"
#include "roce.h"
#include "trigger.h"
#include "uec.h"
#include "uec_mp.h"
#include "uec_mp_flowlet.h"

using std::string;

EventList eventlist;

namespace {

struct Options {
    string graph, tm, out, weights, pfc_window;
    string transport = "uec";
    string lb = "single";
    uint32_t paths = 256;
    double flowlet_gap_us = 10;
    double linkspeed_gbps = 100;
    int mtu = 4096;
    double hop_latency_us = 1, switch_latency_us = 0;
    double end_us = 1000;
    double window_us[2] = {-1, -1};
    int queue_pkts = 0;
    double queue_bdp = 0;
    bool ecn = true;
    double pfc_pkts[2] = {0, 0};
    int dcqcn_k = 0;
    bool trace = false;
    bool lossy = false;
    string stdout_path;
    int seed = 1;
};

[[noreturn]] void usage(const string& why) {
    cerr << "htsim_graph: " << why << "\nsee the comment at the top of main_graph.cpp" << endl;
    exit(2);
}

Options parse(int argc, char** argv) {
    Options o;
    auto need = [&](int i, int n) {
        if (i + n >= argc)
            usage(string(argv[i]) + " needs " + std::to_string(n) + " value(s)");
    };
    for (int i = 1; i < argc; i++) {
        string a = argv[i];
        if (a == "-graph") { need(i, 1); o.graph = argv[++i]; }
        else if (a == "-tm") { need(i, 1); o.tm = argv[++i]; }
        else if (a == "-o") { need(i, 1); o.out = argv[++i]; }
        else if (a == "-transport") { need(i, 1); o.transport = argv[++i]; }
        else if (a == "-lb") { need(i, 1); o.lb = argv[++i]; }
        else if (a == "-paths") { need(i, 1); o.paths = atoi(argv[++i]); }
        else if (a == "-flowlet_gap_us") { need(i, 1); o.flowlet_gap_us = atof(argv[++i]); }
        else if (a == "-linkspeed_gbps") { need(i, 1); o.linkspeed_gbps = atof(argv[++i]); }
        else if (a == "-mtu") { need(i, 1); o.mtu = atoi(argv[++i]); }
        else if (a == "-hop_latency_us") { need(i, 1); o.hop_latency_us = atof(argv[++i]); }
        else if (a == "-switch_latency_us") { need(i, 1); o.switch_latency_us = atof(argv[++i]); }
        else if (a == "-end_us") { need(i, 1); o.end_us = atof(argv[++i]); }
        else if (a == "-window_us") { need(i, 2); o.window_us[0] = atof(argv[++i]); o.window_us[1] = atof(argv[++i]); }
        else if (a == "-q") { need(i, 1); o.queue_pkts = atoi(argv[++i]); }
        else if (a == "-q_bdp") { need(i, 1); o.queue_bdp = atof(argv[++i]); }
        else if (a == "-no_ecn") { o.ecn = false; }
        else if (a == "-pfc_pkts") { need(i, 2); o.pfc_pkts[0] = atof(argv[++i]); o.pfc_pkts[1] = atof(argv[++i]); }
        else if (a == "-dcqcn_k") { need(i, 1); o.dcqcn_k = atoi(argv[++i]); }
        else if (a == "-trace") { o.trace = true; }
        else if (a == "-pfc_window") { need(i, 1); o.pfc_window = argv[++i]; }
        else if (a == "-weights") { need(i, 1); o.weights = argv[++i]; }
        else if (a == "-lossy") { o.lossy = true; }
        else if (a == "-stdout") { need(i, 1); o.stdout_path = argv[++i]; }
        else if (a == "-seed") { need(i, 1); o.seed = atoi(argv[++i]); }
        else usage("unknown option " + a);
    }
    if (o.graph.empty() || o.tm.empty() || o.out.empty())
        usage("-graph, -tm and -o are required");
    if (o.transport != "uec" && o.transport != "roce" && o.transport != "dcqcn")
        usage("unknown transport " + o.transport);
    if (o.transport != "uec" && o.lb != "single")
        usage("RoCE and DCQCN keep one entropy per connection; use -lb single");
    if (o.paths == 0 || (o.paths & (o.paths - 1)) || o.paths > 32768)
        usage("-paths must be a power of 2 up to 32768");
    if (o.window_us[0] < 0) {
        o.window_us[0] = o.end_us / 2;
        o.window_us[1] = o.end_us;
    }
    if (!(0 <= o.window_us[0] && o.window_us[0] < o.window_us[1] && o.window_us[1] <= o.end_us))
        usage("-window_us needs 0 <= A < B <= end");
    if (o.queue_pkts && o.queue_bdp > 0)
        usage("-q and -q_bdp are exclusive");
    return o;
}

std::unique_ptr<UecMultipath> make_multipath(const Options& o) {
    if (o.lb == "single") return std::make_unique<UecMpOblivious>(1, false);
    if (o.lb == "oblivious") return std::make_unique<UecMpOblivious>(o.paths, false);
    if (o.lb == "reps") return std::make_unique<UecMpReps>(o.paths, false, true);
    if (o.lb == "bitmap") return std::make_unique<UecMpBitmap>(o.paths, false);
    if (o.lb == "mixed") return std::make_unique<UecMpMixed>(o.paths, false);
    if (o.lb == "flowlet") return std::make_unique<UecMpFlowlet>(timeFromUs(o.flowlet_gap_us), false);
    usage("unknown -lb " + o.lb);
}

// Records when a sender finishes, then fires the matrix's own send-done trigger, if any.
class FinishRecorder : public Trigger {
public:
    FinishRecorder(simtime_picosec& slot, Trigger* next) : Trigger(eventlist, 0), _slot(slot), _next(next) {}
    void activate() override {
        _slot = eventlist.now();
        if (_next)
            _next->activate();
    }

private:
    simtime_picosec& _slot;
    Trigger* _next;
};

// Runs a callback once at a fixed time.
class At : public EventSource {
public:
    At(simtime_picosec when, std::function<void()> fn) : EventSource(::eventlist, "at"), _fn(std::move(fn)) {
        ::eventlist.sourceIsPending(*this, when);
    }
    void doNextEvent() override { _fn(); }

private:
    std::function<void()> _fn;
};

struct Flow {
    uint32_t src, dst;
    uint64_t size;
    double start_us;
    flowid_t flow_id = 0;
    simtime_picosec finish = 0;
    uint64_t rx[2] = {0, 0};
    std::function<uint64_t()> received;
};

}  // namespace

int main(int argc, char** argv) {
    Options o = parse(argc, argv);
    std::ofstream console;
    std::streambuf* terminal = cout.rdbuf();
    if (o.stdout_path.empty()) {
        cout.rdbuf(nullptr);  // upstream's prints; failbit set, so they cost little
    } else {
        console.open(o.stdout_path);
        cout.rdbuf(console.rdbuf());
    }
    srand(o.seed);
    srandom(o.seed);
    Packet::set_packet_size(o.mtu);
    linkspeed_bps linkspeed = speedFromGbps(o.linkspeed_gbps);
    simtime_picosec hop_latency = timeFromUs(o.hop_latency_us);
    simtime_picosec switch_latency = timeFromUs(o.switch_latency_us);
    eventlist.setEndtime(timeFromUs(o.end_us) + 1);  // events at exactly end_us still run

    GraphSpec spec = GraphSpec::load(o.graph);
    uint32_t H = spec.host_switch.size();

    // Worst unloaded RTT: host, max_switch_hops + 1 switches, host; data out and an ACK back.
    uint32_t wires = spec.max_switch_hops + 2;
    simtime_picosec rtt = 2 * (wires * hop_latency + (spec.max_switch_hops + 1) * switch_latency)
        + timeFromSec((double)(o.mtu + 64) * 8 * wires / linkspeed);
    uint32_t bdp_pkt = (uint32_t)ceil(timeAsSec(rtt) * linkspeed / 8 / o.mtu);
    if (o.queue_bdp > 0)
        o.queue_pkts = (int)ceil(o.queue_bdp * bdp_pkt);

    GraphQueues queues{};
    queues.trim_size = 64;
    if (o.transport == "uec") {
        queues.qt = COMPOSITE;
        queues.queuesize = memFromPkt(o.queue_pkts ? o.queue_pkts : bdp_pkt);
        queues.ecn = o.ecn;
        queues.ecn_low = memFromPkt(ceil(bdp_pkt * 0.2));
        queues.ecn_high = memFromPkt(ceil(bdp_pkt * 0.8));
        UecSrc::_mtu = Packet::data_packet_size();
        UecSrc::_mss = UecSrc::_mtu - UecSrc::_hdr_size;
        UecSrc::initNsccParams(rtt, linkspeed, 0, -1, true);
    } else if (o.lossy) {
        // RoCE over drop-tail queues: a drop shows up as a gap, the sink NACKs, the source goes
        // back N. DCQCN marks above K like the lossless case.
        uint32_t k = o.dcqcn_k ? o.dcqcn_k : std::max(1u, bdp_pkt / 5);
        queues.qt = COMPOSITE;
        queues.disable_trim = true;
        queues.queuesize = memFromPkt(o.queue_pkts ? o.queue_pkts : 8 * bdp_pkt);
        queues.ecn = o.transport == "dcqcn";
        queues.ecn_low = queues.ecn_high = memFromPkt(k);
    } else {
        queues.qt = LOSSLESS_INPUT;
        queues.queuesize = memFromPkt(o.queue_pkts ? o.queue_pkts : 8 * bdp_pkt);
        double low = o.pfc_pkts[1] > 0 ? o.pfc_pkts[0] : std::max(1.0, bdp_pkt * 0.5);
        double high = o.pfc_pkts[1] > 0 ? o.pfc_pkts[1] : std::max(2.0, (double)bdp_pkt);
        LosslessInputQueue::_low_threshold = Packet::data_packet_size() * low;
        LosslessInputQueue::_high_threshold = Packet::data_packet_size() * high;
        if (o.transport == "dcqcn") {
            LosslessOutputQueue::_ecn_enabled = true;
            LosslessOutputQueue::_K = (o.dcqcn_k ? o.dcqcn_k : std::max(1u, bdp_pkt / 5)) * Packet::data_packet_size();
        }
    }

    queues.watch_pfc = !o.pfc_window.empty();
    if (queues.watch_pfc && queues.qt != LOSSLESS_INPUT)
        usage("-pfc_window requires lossless input queues");
    GraphTopology topo(spec, linkspeed, queues, hop_latency, switch_latency, o.seed, eventlist);
    if (!o.weights.empty())
        topo.loadWeights(o.weights);
    std::unordered_map<uint64_t, std::array<uint64_t, 2>> trace;
    if (o.trace)
        GraphSwitch::trace = &trace;

    ConnectionMatrix conns(H);
    if (!conns.load(o.tm.c_str()))
        usage("cannot load connection matrix " + o.tm);
    if (conns.N != H)
        usage("connection matrix has " + std::to_string(conns.N) + " nodes, the graph " + std::to_string(H) + " hosts");

    std::vector<std::unique_ptr<UecNIC>> nics;
    if (o.transport == "uec")
        for (uint32_t h = 0; h < H; h++)
            nics.push_back(std::make_unique<UecNIC>(h, eventlist, topo.hostSpeed(h), 1));

    std::vector<Flow> flows;
    std::vector<connection*>* all = conns.getAllConnections();
    flows.reserve(all->size());
    for (connection* c : *all) {
        if (c->msgid.has_value())
            usage("msg (connection reuse) is not supported");
        Flow& f = flows.emplace_back();
        f.src = c->src;
        f.dst = c->dst;
        f.size = c->size > 0 ? c->size : 0;
        f.start_us = c->start == TRIGGER_START ? -1 : (double)c->start;
        Trigger* next = c->send_done_trigger ? conns.getTrigger(c->send_done_trigger, eventlist) : nullptr;
        auto* done = new FinishRecorder(f.finish, next);
        string name = ntoa(c->src) + "_" + ntoa(c->dst) + "_" + ntoa(flows.size() - 1);

        if (o.transport == "uec") {
            auto* src = new UecSrc(nullptr, eventlist, make_multipath(o), *nics[c->src], 1);
            auto* snk = new UecSink(nullptr, topo.hostSpeed(c->dst), 1.1,
                                    UecBasePacket::unquantize(UecSink::_credit_per_pull), eventlist,
                                    *nics[c->dst], 1);
            if (c->flowid) {
                src->setFlowId(c->flowid);
                snk->setFlowId(c->flowid);
            }
            src->initNscc(0, rtt);
            src->setDst(c->dst);
            snk->setSrc(c->src);
            src->setName("Uec_" + name);
            ((DataReceiver*)snk)->setName("Uec_sink_" + name);
            src->setFlowsize(f.size ? f.size : (uint64_t)1 << 40);  // UEC has no endless flow
            if (c->trigger)
                conns.getTrigger(c->trigger, eventlist)->add_target(*src);
            src->setEndTrigger(*done);
            if (c->recv_done_trigger)
                snk->setEndTrigger(*conns.getTrigger(c->recv_done_trigger, eventlist));
            src->connectPort(0, *topo.hostToSwitch(c->src), *topo.hostToSwitch(c->dst), *snk, c->start);
            topo.switchOf(c->src)->addHostPort(c->src, snk->flowId(), src->getPort(0));
            topo.switchOf(c->dst)->addHostPort(c->dst, src->flowId(), snk->getPort(0));
            f.flow_id = src->flowId();
            // Unique data packets delivered in order; total_received() also counts trimmed headers
            // and duplicates.
            uint64_t wire = Packet::data_packet_size();
            f.received = [snk, wire] { return snk->cumulative_ack() * wire; };
        } else {
            RoceSrc* src = o.transport == "dcqcn"
                ? new DCQCNSrc(nullptr, nullptr, eventlist, topo.hostSpeed(c->src))
                : new RoceSrc(nullptr, nullptr, eventlist, topo.hostSpeed(c->src));
            RoceSink* snk = o.transport == "dcqcn" ? new DCQCNSink(eventlist) : new RoceSink();
            src->set_dst(c->dst);
            if (c->flowid)
                src->set_flowid(c->flowid);
            if (f.size)
                src->set_flowsize(f.size);
            if (c->trigger)
                conns.getTrigger(c->trigger, eventlist)->add_target(*src);
            src->set_end_trigger(*done);
            src->setName("Roce_" + name);
            snk->set_src(c->src);
            snk->setName("Roce_sink_" + name);
            ((HostQueue*)topo.hostQueue(c->src))->addHostSender(src);
            src->connect(topo.hostToSwitch(c->src), topo.hostToSwitch(c->dst), *snk, c->start);
            topo.switchOf(c->src)->addHostPort(c->src, src->flow_id(), src);
            topo.switchOf(c->dst)->addHostPort(c->dst, src->flow_id(), snk);
            f.flow_id = src->flow_id();
            // In-order packets delivered, as wire bytes.
            uint64_t wire = Packet::data_packet_size() + RocePacket::ACKSIZE;
            f.received = [snk, wire] { return (uint64_t)snk->total_received() * wire; };
        }
    }

    std::vector<uint64_t> link_at_start;
    std::vector<uint64_t> link_in_window;
    At window_start(timeFromUs(o.window_us[0]), [&] {
        for (Flow& f : flows) f.rx[0] = f.received();
        link_at_start = topo.link_bytes;
        if (queues.watch_pfc) topo.startPfcWindow();
    });
    At window_end(timeFromUs(o.window_us[1]), [&] {
        for (Flow& f : flows) f.rx[1] = f.received();
        link_in_window = topo.link_bytes;
        if (queues.watch_pfc) topo.writePfcWindow(o.pfc_window);
        for (size_t i = 0; i < link_in_window.size(); i++) link_in_window[i] -= link_at_start[i];
    });

    auto t0 = std::chrono::steady_clock::now();
    uint64_t events = 0;
    while (eventlist.doNextEvent())
        events++;
    double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (link_in_window.empty())
        usage("the run ended before the window closed");

    std::ofstream out(o.out);
    out << "htsim-graph-result 1\n";
    out << "transport " << o.transport << " lb " << o.lb << " paths " << o.paths << "\n";
    out << "linkspeed_bps " << linkspeed << " mtu " << o.mtu << " bdp_pkt " << bdp_pkt
        << " rtt_ps " << rtt << " queue_bytes " << queues.queuesize << "\n";
    out << "end_ps " << eventlist.now() << " events " << events << " wall_s " << wall << "\n";
    out << "window_ps " << timeFromUs(o.window_us[0]) << " " << timeFromUs(o.window_us[1]) << "\n";
    out << "flows " << flows.size() << "\n";
    for (size_t i = 0; i < flows.size(); i++) {
        const Flow& f = flows[i];
        out << i << " " << f.src << " " << f.dst << " " << f.size << " " << f.start_us << " "
            << (f.finish ? (int64_t)f.finish : -1) << " " << f.rx[0] << " " << f.rx[1] << " " << f.received() << "\n";
    }
    out << "links " << link_in_window.size() << "\n";
    for (uint64_t b : link_in_window)
        out << b << "\n";
    std::unordered_map<flowid_t, size_t> index;
    for (size_t i = 0; i < flows.size(); i++)
        index[flows[i].flow_id] = i;
    std::vector<std::string> rows;
    for (const auto& [key, counts] : trace) {
        auto it = index.find(key >> 32);
        if (it != index.end())
            rows.push_back(std::to_string(it->second) + " " + std::to_string(key & 0xffffffff) + " "
                           + std::to_string(counts[0]) + " " + std::to_string(counts[1]));
    }
    out << "trace " << rows.size() << "\n";
    for (const auto& r : rows)
        out << r << "\n";
    cerr << "htsim_graph: " << flows.size() << " flows, " << events << " events, "
         << timeAsUs(eventlist.now()) << " us simulated in " << wall << " s" << endl;
    cout.rdbuf(terminal);
    return 0;
}
