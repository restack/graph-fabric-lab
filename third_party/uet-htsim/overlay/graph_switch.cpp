// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
#include "graph_switch.h"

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
    for (const auto& hops : next_hops) {
        for (uint32_t v : hops) {
            auto it = by_neighbour.find(v);
            if (it == by_neighbour.end()) {
                cerr << "GraphSwitch " << _id << ": next hop " << v << " is not a neighbour" << endl;
                abort();
            }
            _toward_ports.insert(_toward_ports.end(), it->second.begin(), it->second.end());
        }
        _toward_start.push_back(_toward_ports.size());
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
    size_t k;
    if (from_host && _spray_from_hosts) {
        candidates = _all_ports.data();
        k = _all_ports.size();
    } else {
        assert(target + 1 < _toward_start.size());
        candidates = _toward_ports.data() + _toward_start[target];
        k = _toward_start[target + 1] - _toward_start[target];
    }
    if (k == 0) {
        cerr << "GraphSwitch " << _id << ": no next hop toward switch " << target << endl;
        abort();
    }
    uint32_t pick = k == 1 ? 0 : freeBSDHash(pkt.flow_id(), pkt.pathid(), _salt) % k;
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
