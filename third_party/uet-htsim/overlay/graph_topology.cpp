// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
#include "graph_topology.h"

#include <cassert>
#include <deque>
#include <fstream>
#include <map>
#include <sstream>
#include <stdexcept>
#include "compositequeue.h"
#include "fat_tree_switch.h"  // freeBSDHash
#include "main.h"  // FEEDER_BUFFER
#include "queue_lossless_input.h"
#include "queue_lossless_output.h"

// Mirror the upstream FIFO's virtual input references without modifying packet service.
// A packet stops charging that input only when its output completes service.
class WatchedOutput final : public LosslessOutputQueue {
public:
    using LosslessOutputQueue::LosslessOutputQueue;

    void receivePacket(Packet& pkt, VirtualQueue* prev) override {
        if (pkt.type() != ETH_PAUSE)
            waiting.emplace_back(prev, pkt.size());
        LosslessOutputQueue::receivePacket(pkt, prev);
        if (!is_paused()) continuous = false;
    }

    void completeService() override {
        continuous = false;
        if (waiting.empty()) throw std::logic_error("PFC monitor missing packet");
        waiting.pop_front();
        LosslessOutputQueue::completeService();
    }

    void startWindow() {
        continuous = is_paused();
        initial = waiting.size();
        checkBytes();
    }

    void checkBytes() const {
        mem_b total = 0;
        for (const auto& entry : waiting) total += entry.second;
        if (total != queuesize()) throw std::logic_error("PFC monitor byte mismatch");
    }

    bool continuous = false;
    size_t initial = 0;
    std::deque<std::pair<VirtualQueue*, uint32_t>> waiting;
};

void GraphTopology::startPfcWindow() {
    for (auto q : _watched) q->startWindow();
}

void GraphTopology::writePfcWindow(const std::string& path) {
    std::ofstream out(path);
    out << "low_bytes " << LosslessInputQueue::_low_threshold << "\n";
    std::map<VirtualQueue*, uint32_t> incoming;
    for (uint32_t i = 0; i < _watched.size(); i++) {
        auto q = _watched[i];
        q->checkBytes();
        auto input = dynamic_cast<LosslessInputQueue*>(q->getRemoteEndpoint());
        if (!input) throw std::logic_error("PFC monitor missing remote input");
        incoming[input] = i;
    }
    for (uint32_t i = 0; i < _watched.size(); i++) {
        auto q = _watched[i];
        if (!q->continuous) continue;
        out << "paused " << i << "\n";
        // Keep only packets already present at the start. No departures throughout.
        std::map<uint32_t, uint64_t> bytes;
        for (size_t k = 0; k < q->initial; k++) {
            auto [input, size] = q->waiting[k];
            auto it = incoming.find(input);
            if (it != incoming.end()) bytes[it->second] += size;  // exclude host ingress
        }
        for (auto [in, size] : bytes) out << "held " << in << " " << i << " " << size << "\n";
    }
    out.close();
    if (!out) {
        cerr << "Could not write PFC record " << path << endl;
        exit(1);
    }
}

namespace {

[[noreturn]] void fail(const std::string& path, const std::string& what) {
    cerr << path << ": " << what << endl;
    exit(1);
}

// The next non-comment line; false at end of file.
bool next_line(std::ifstream& in, std::istringstream& line) {
    std::string text;
    while (std::getline(in, text)) {
        if (text.empty() || text[0] == '#')
            continue;
        line.clear();
        line.str(text);
        return true;
    }
    return false;
}

uint64_t expect(std::ifstream& in, std::istringstream& line, const std::string& path, const std::string& key) {
    std::string word;
    uint64_t value;
    if (!next_line(in, line) || !(line >> word >> value) || word != key)
        fail(path, "expected '" + key + " <count>'");
    return value;
}

}  // namespace

GraphSpec GraphSpec::load(const std::string& path) {
    std::ifstream in(path);
    if (!in)
        fail(path, "cannot open");
    std::istringstream line;
    GraphSpec spec;
    if (expect(in, line, path, "htsim-graph") != 1)
        fail(path, "only format 1 is supported");
    spec.switches = expect(in, line, path, "switches");

    std::string word, rule;
    if (!next_line(in, line) || !(line >> word >> rule) || word != "first_hop"
        || (rule != "all_neighbors" && rule != "next_hop"))
        fail(path, "expected 'first_hop all_neighbors|next_hop'");
    spec.spray_from_hosts = rule == "all_neighbors";
    spec.max_switch_hops = expect(in, line, path, "max_switch_hops");

    uint64_t links = expect(in, line, path, "links");
    for (uint64_t i = 0; i < links; i++) {
        uint32_t u, v;
        if (!next_line(in, line) || !(line >> u >> v) || u >= spec.switches || v >= spec.switches || u == v)
            fail(path, "bad link line " + std::to_string(i));
        spec.links.emplace_back(u, v);
    }

    uint64_t hosts = expect(in, line, path, "hosts");
    for (uint64_t i = 0; i < hosts; i++) {
        uint32_t sw;
        double speed;
        if (!next_line(in, line) || !(line >> sw >> speed) || sw >= spec.switches || speed <= 0)
            fail(path, "bad host line " + std::to_string(i));
        spec.host_switch.push_back(sw);
        spec.host_speed.push_back(speed);
    }

    uint64_t routes = expect(in, line, path, "routes");
    spec.next_hops.assign(spec.switches, std::vector<std::vector<uint32_t>>(spec.switches));
    for (uint64_t i = 0; i < routes; i++) {
        uint32_t t, u, v;
        if (!next_line(in, line) || !(line >> t >> u) || t >= spec.switches || u >= spec.switches)
            fail(path, "bad route line " + std::to_string(i));
        while (line >> v) {
            if (v >= spec.switches)
                fail(path, "bad next hop on route line " + std::to_string(i));
            spec.next_hops[u][t].push_back(v);
        }
        if (spec.next_hops[u][t].empty())
            fail(path, "route line " + std::to_string(i) + " has no next hop");
    }
    return spec;
}

GraphTopology::GraphTopology(const GraphSpec& spec, linkspeed_bps linkspeed, const GraphQueues& queues,
                             simtime_picosec hop_latency, simtime_picosec switch_latency, uint32_t seed,
                             EventList& eventlist)
    : link_bytes(spec.directed_links(), 0),
      _spec(spec),
      _linkspeed(linkspeed),
      _queues(queues),
      _eventlist(eventlist) {
    for (uint32_t u = 0; u < spec.switches; u++) {
        uint32_t salt = freeBSDHash(u, seed, 0x5eed);
        _switches.push_back(new GraphSwitch(eventlist, u, switch_latency, salt, spec.spray_from_hosts,
                                            spec.host_switch, link_bytes));
    }

    // Fabric: each link is a queue and a pipe per direction, the queue owned by the tail switch.
    bool lossless = queues.qt == LOSSLESS_INPUT;
    for (uint32_t i = 0; i < spec.links.size(); i++) {
        for (uint32_t dir = 0; dir < 2; dir++) {
            uint32_t tail = dir ? spec.links[i].second : spec.links[i].first;
            uint32_t head = dir ? spec.links[i].first : spec.links[i].second;
            BaseQueue* q;
            if (queues.watch_pfc) {
                auto watched = new WatchedOutput(linkspeed, queues.queuesize, eventlist, nullptr);
                _watched.push_back(watched);
                q = watched;
            } else {
                q = allocQueue(linkspeed);
            }
            q->setName("L" + ntoa(i) + (dir ? "<" : ">") + "S" + ntoa(tail) + "->S" + ntoa(head));
            Pipe* p = new Pipe(hop_latency, eventlist);
            p->setName("Pipe-L" + ntoa(i) + (dir ? "<" : ">"));
            if (lossless)
                new LosslessInputQueue(eventlist, q, _switches[head], hop_latency);
            else
                q->setRemoteEndpoint(_switches[head]);
            _switches[tail]->addFabricPort(2 * i + dir, head, q, p);
            _switches[head]->addIngress(p, 2 * i + dir, false);
        }
    }

    // Hosts: an uplink from the host queue into the switch and a downlink queue at the switch.
    uint32_t host_base = 2 * spec.links.size();
    for (uint32_t h = 0; h < spec.host_switch.size(); h++) {
        GraphSwitch* sw = _switches[spec.host_switch[h]];
        linkspeed_bps speed = hostSpeed(h);
        BaseQueue* up = new FairPriorityQueue(speed, memFromPkt(FEEDER_BUFFER), eventlist, nullptr);
        up->setName("H" + ntoa(h) + "->S" + ntoa(sw->getID()));
        Pipe* up_pipe = new Pipe(hop_latency, eventlist);
        up_pipe->setName("Pipe-H" + ntoa(h) + "-up");
        if (lossless)
            new LosslessInputQueue(eventlist, up, sw, hop_latency);
        else
            up->setRemoteEndpoint(sw);
        BaseQueue* down = allocQueue(speed);
        down->setName("S" + ntoa(sw->getID()) + "->H" + ntoa(h));
        Pipe* down_pipe = new Pipe(hop_latency, eventlist);
        down_pipe->setName("Pipe-H" + ntoa(h) + "-down");
        sw->addHost(h, down, down_pipe, host_base + 2 * h + 1);
        sw->addIngress(up_pipe, host_base + 2 * h, true);
        _host_up_queue.push_back(up);
        _host_up_pipe.push_back(up_pipe);
    }

    for (uint32_t u = 0; u < spec.switches; u++)
        _switches[u]->setNextHops(spec.next_hops[u]);
}

void GraphTopology::loadWeights(const std::string& path) {
    std::ifstream in(path);
    if (!in)
        fail(path, "cannot open");
    std::istringstream line;
    if (expect(in, line, path, "htsim-weights") != 1)
        fail(path, "only weights format 1 is supported");
    if (expect(in, line, path, "switches") != _spec.switches)
        fail(path, "switch count differs from the graph's");
    for (const std::string kind : {"spray", "point"}) {
        uint64_t count = expect(in, line, path, kind);
        for (uint64_t i = 0; i < count; i++) {
            uint32_t t, u;
            if (!next_line(in, line) || !(line >> t >> u) || t >= _spec.switches || u >= _spec.switches)
                fail(path, "bad " + kind + " line " + std::to_string(i));
            std::vector<std::pair<uint32_t, uint32_t>> weights;
            std::string entry;
            while (line >> entry) {
                size_t colon = entry.find(':');
                if (colon == std::string::npos)
                    fail(path, "expected <neighbour>:<weight> on " + kind + " line " + std::to_string(i));
                weights.emplace_back(std::stoul(entry.substr(0, colon)), std::stoul(entry.substr(colon + 1)));
            }
            if (kind == "spray")
                _switches[u]->setSprayWeights(t, weights);
            else
                _switches[u]->setPointWeights(t, weights);
        }
    }
}

BaseQueue* GraphTopology::allocQueue(linkspeed_bps speed) {
    switch (_queues.qt) {
    case COMPOSITE: {
        CompositeQueue* q = new CompositeQueue(speed, _queues.queuesize, _eventlist, nullptr,
                                               _queues.trim_size, _queues.disable_trim);
        if (_queues.ecn)
            q->set_ecn_thresholds(_queues.ecn_low, _queues.ecn_high);
        return q;
    }
    case LOSSLESS_INPUT:
        return new LosslessOutputQueue(speed, _queues.queuesize, _eventlist, nullptr);
    default:
        cerr << "GraphTopology supports queue types COMPOSITE and LOSSLESS_INPUT" << endl;
        abort();
    }
}

Route* GraphTopology::hostToSwitch(uint32_t h) const {
    Route* route = new Route();
    route->push_back(_host_up_queue[h]);
    route->push_back(_host_up_pipe[h]);
    route->push_back(_host_up_queue[h]->getRemoteEndpoint());
    return route;
}
