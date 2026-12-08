// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
#include "graph_switch.h"

#include <algorithm>
#include <cassert>
#include "fat_tree_switch.h"  // freeBSDHash, the hash FatTreeSwitch uses for ECMP
#include "queue.h"

std::unordered_map<uint64_t, std::array<uint64_t, 2>>* GraphSwitch::trace = nullptr;

GraphSwitch::GraphSwitch(EventList& eventlist, uint32_t id, simtime_picosec delay, uint32_t salt,
                         bool spray_from_hosts, const std::vector<uint32_t>& host_switch,
                         std::vector<uint64_t>& link_bytes)
    : Switch(eventlist, "GraphSwitch_" + ntoa(id)),
      _salt(salt),
      _spray_from_hosts(spray_from_hosts),
      _host_switch(host_switch),
      _link_bytes(link_bytes) {
    _id = id;
    _pipe = new CallbackPipe(delay, eventlist, this);
    _fib = new RouteTable();
}

GraphSwitch::~GraphSwitch() {
    delete _pipe;
    delete _fib;
}

void GraphSwitch::addFabricPort(uint32_t link, uint32_t neighbour, BaseQueue* queue, Pipe* pipe) {
    addPort(queue);
    Route* route = new Route();
    route->push_back(queue);
    route->push_back(pipe);
    route->push_back(queue->getRemoteEndpoint());
    _all_ports.push_back(_fabric.size());
    _all_cum.push_back(_fabric.size() + 1);
    _fabric.push_back({link, neighbour, route});
}

void GraphSwitch::addIngress(PacketSink* pipe, uint32_t link, bool from_host) {
    _ingress[pipe] = {link, from_host};
}

void GraphSwitch::addHost(uint32_t addr, BaseQueue* down_queue, Pipe* down_pipe, uint32_t down_link) {
    addPort(down_queue);
    _hosts[addr] = {down_queue, down_pipe, down_link};
}

void GraphSwitch::setNextHops(const std::vector<std::vector<uint32_t>>& next_hops) {
    std::unordered_map<uint32_t, std::vector<uint32_t>> by_neighbour;
    for (uint32_t i = 0; i < _fabric.size(); i++)
        by_neighbour[_fabric[i].neighbour].push_back(i);
    _toward_start.assign(1, 0);
    _toward_ports.clear();
    _toward_cum.clear();
    for (const auto& hops : next_hops) {
        for (uint32_t v : hops) {
            auto it = by_neighbour.find(v);
            if (it == by_neighbour.end()) {
                cerr << "GraphSwitch " << _id << ": next hop " << v << " is not a neighbour" << endl;
                abort();
            }
            _toward_ports.insert(_toward_ports.end(), it->second.begin(), it->second.end());
        }
        for (uint32_t i = _toward_start.back(); i < _toward_ports.size(); i++)
            _toward_cum.push_back(i - _toward_start.back() + 1);
        _toward_start.push_back(_toward_ports.size());
    }
    _spray_cum.assign(next_hops.size(), {});
}

bool GraphSwitch::cumulative(const uint32_t* ports, size_t k, const std::vector<std::pair<uint32_t, uint32_t>>& weights,
                             uint32_t* out) const {
    std::unordered_map<uint32_t, uint32_t> by_neighbour(weights.begin(), weights.end());
    std::unordered_set<uint32_t> seen;
    uint64_t total = 0;
    for (size_t i = 0; i < k; i++) {
        auto it = by_neighbour.find(_fabric[ports[i]].neighbour);
        if (it != by_neighbour.end()) {
            total += it->second;
            seen.insert(it->first);
        }
        out[i] = total;
    }
    return seen.size() == by_neighbour.size() && total > 0 && total <= UINT32_MAX;
}

void GraphSwitch::setSprayWeights(uint32_t t, const std::vector<std::pair<uint32_t, uint32_t>>& weights) {
    assert(t < _spray_cum.size());
    std::vector<uint32_t> cum(_all_ports.size());
    if (!cumulative(_all_ports.data(), _all_ports.size(), weights, cum.data())) {
        cerr << "GraphSwitch " << _id << ": bad spray weights toward switch " << t << endl;
        abort();
    }
    _spray_cum[t] = std::move(cum);
}

void GraphSwitch::setPointWeights(uint32_t t, const std::vector<std::pair<uint32_t, uint32_t>>& weights) {
    assert(t + 1 < _toward_start.size());
    uint32_t start = _toward_start[t], k = _toward_start[t + 1] - start;
    if (!cumulative(_toward_ports.data() + start, k, weights, _toward_cum.data() + start)) {
        cerr << "GraphSwitch " << _id << ": bad point weights toward switch " << t << endl;
        abort();
    }
}

void GraphSwitch::addHostPort(int addr, int flowid, PacketSink* transport) {
    auto it = _hosts.find(addr);
    assert(it != _hosts.end());
    Route* route = new Route();
    route->push_back(it->second.down_queue);
    route->push_back(it->second.down_pipe);
    route->push_back(transport);
    _fib->addHostRoute(addr, route, flowid);
}

void GraphSwitch::receivePacket(Packet& pkt) {
    // ETH_PAUSE reaches a switch only in LOSSLESS (per-switch) mode, which GraphTopology does not
    // build; LOSSLESS_INPUT sends PAUSE between queues directly.
    assert(pkt.type() != ETH_PAUSE);
    if (_in_pipeline.erase(&pkt)) {
        pkt.sendOn();  // egress, after the switching delay
        return;
    }
    _in_pipeline.insert(&pkt);
    Route* next = getNextHop(pkt, nullptr);
    pkt.set_route(*next);
    _pipe->receivePacket(pkt);
}

Route* GraphSwitch::getNextHop(Packet& pkt, BaseQueue*) {
    auto in = _ingress.find(pkt.previousHop());
    assert(in != _ingress.end());
    count(pkt, in->second.link);
    bool from_host = in->second.from_host;

    uint32_t dst = pkt.dst();
    assert(dst < _host_switch.size());
    uint32_t target = _host_switch[dst];
    if (target == _id) {
        HostFibEntry* entry = _fib->getHostRoute(dst, pkt.flow_id());
        assert(entry);
        count(pkt, _hosts[dst].down_link);
        return entry->getEgressPort();
    }

    const uint32_t* candidates;
    const uint32_t* cum;
    size_t k;
    if (from_host && _spray_from_hosts) {
        candidates = _all_ports.data();
        k = _all_ports.size();
        cum = _spray_cum[target].empty() ? _all_cum.data() : _spray_cum[target].data();
    } else {
        assert(target + 1 < _toward_start.size());
        candidates = _toward_ports.data() + _toward_start[target];
        k = _toward_start[target + 1] - _toward_start[target];
        cum = _toward_cum.data() + _toward_start[target];
    }
    if (k == 0) {
        cerr << "GraphSwitch " << _id << ": no next hop toward switch " << target << endl;
        abort();
    }
    uint32_t pick = 0;
    if (k > 1) {
        uint32_t r = freeBSDHash(pkt.flow_id(), pkt.pathid(), _salt) % cum[k - 1];
        pick = std::upper_bound(cum, cum + k, r) - cum;
    }
    return _fabric[candidates[pick]].route;
}

void GraphSwitch::count(const Packet& pkt, uint32_t link) {
    _link_bytes[link] += pkt.size();
    if (trace && (pkt.type() == UECDATA || pkt.type() == ROCE)) {
        auto& counts = (*trace)[(uint64_t)pkt.flow_id() << 32 | link];
        counts[0]++;
        counts[1] += !pkt.header_only();
    }
}
