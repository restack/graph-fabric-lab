// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
#ifndef GRAPH_SWITCH_H
#define GRAPH_SWITCH_H

/*
 * A switch on an arbitrary graph, forwarding from tables that rnglab.htsim_export writes.
 *
 * A packet for a host on this switch goes to that host. Otherwise the egress candidates are
 *   - every fabric link of the switch, when the packet came in on a host port and the
 *     routing sprays (Spraypoint's first hop, Routing.first_hop "all_neighbors");
 *   - every link to a next hop of the destination switch, otherwise (Spraypoint pointing,
 *     ECMP shortest path, and the first hop of a routing with first_hop "next_hop").
 * A neighbour behind c parallel links appears c times, once per link.
 *
 * Every candidate link has an integer weight, 1 unless a weights file (graph_topology.h) sets
 * it: per (destination switch) over the spray links, per (destination switch) over the links
 * toward its next hops. The pick is the candidate whose cumulative weight first exceeds
 * hash(flow id, packet entropy, switch salt) mod the total weight, so with every weight 1 it is
 * the hash mod the candidate count. A sender that keeps one entropy pins the connection to one
 * path, one that changes the entropy after an idle gap moves it per flowlet, and one that changes
 * it per packet sprays it, so the switch serves all three transport modes with one rule; the
 * weights set the odds of each link in all three.
 *
 * The ingress kind comes from the pipe that delivered the packet (Packet::previousHop()):
 * every route into a switch is [queue, pipe, switch or LosslessInputQueue]. The same lookup
 * counts what arrived over each link, so a packet trimmed in the queue before it counts at its
 * trimmed size. Host downlinks count at the forwarding decision, before any trim there.
 */

#include <array>
#include <cstdint>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include "switch.h"
#include "callback_pipe.h"

class GraphSwitch : public Switch {
public:
    struct Port {
        uint32_t link;       // directed link id, the index into the byte counters
        uint32_t neighbour;  // switch id at the far end
        Route* route;        // [queue, pipe, far end]
    };

    GraphSwitch(EventList& eventlist, uint32_t id, simtime_picosec delay, uint32_t salt,
                bool spray_from_hosts, const std::vector<uint32_t>& host_switch,
                std::vector<uint64_t>& link_bytes);
    ~GraphSwitch() override;

    void receivePacket(Packet& pkt) override;
    Route* getNextHop(Packet& pkt, BaseQueue* ingress_port) override;
    void addHostPort(int addr, int flowid, PacketSink* transport) override;
    uint32_t getType() override { return 0; }

    // Wiring, called once by GraphTopology before the run.
    void addFabricPort(uint32_t link, uint32_t neighbour, BaseQueue* queue, Pipe* pipe);
    void addIngress(PacketSink* pipe, uint32_t link, bool from_host);
    void addHost(uint32_t addr, BaseQueue* down_queue, Pipe* down_pipe, uint32_t down_link);
    // next_hops[t] lists the switches toward destination switch t; empty for non-destinations.
    void setNextHops(const std::vector<std::vector<uint32_t>>& next_hops);
    // Per-link weights toward destination switch t, keyed by neighbour; after setNextHops. Each
    // link to a neighbour takes the neighbour's weight; a candidate neighbour left out takes 0.
    void setSprayWeights(uint32_t t, const std::vector<std::pair<uint32_t, uint32_t>>& weights);
    void setPointWeights(uint32_t t, const std::vector<std::pair<uint32_t, uint32_t>>& weights);

    const std::vector<Port>& ports() const { return _fabric; }

    // Optional per-(flow, link) data packet counts, keyed by (flow_id << 32 | link): [0] every
    // data packet that crossed the link, trimmed headers included, so counts follow paths;
    // [1] the ones that crossed it untrimmed, the data the link carried.
    static std::unordered_map<uint64_t, std::array<uint64_t, 2>>* trace;

private:
    struct Host {
        BaseQueue* down_queue;
        Pipe* down_pipe;
        uint32_t down_link;
    };
    struct Ingress {
        uint32_t link;
        bool from_host;
    };

    void count(const Packet& pkt, uint32_t link);
    // Cumulative weights over ports[0..k) from per-neighbour weights; false if a neighbour is not
    // among the ports or every weight is 0.
    bool cumulative(const uint32_t* ports, size_t k, const std::vector<std::pair<uint32_t, uint32_t>>& weights,
                    uint32_t* out) const;

    CallbackPipe* _pipe;
    uint32_t _salt;
    bool _spray_from_hosts;
    const std::vector<uint32_t>& _host_switch;  // host address -> switch id
    std::vector<uint64_t>& _link_bytes;         // shared, indexed by directed link id

    std::vector<Port> _fabric;
    std::vector<uint32_t> _all_ports;      // 0 .. _fabric.size()-1, the spray candidates
    std::vector<uint32_t> _all_cum;        // 1 .. _fabric.size(), the spray's weights when unset
    std::vector<std::vector<uint32_t>> _spray_cum;  // per destination switch, empty when unset
    std::vector<uint32_t> _toward_start;   // CSR over destination switch ids
    std::vector<uint32_t> _toward_ports;   // indices into _fabric
    std::vector<uint32_t> _toward_cum;     // cumulative weights, restarting per destination
    std::unordered_map<uint32_t, Host> _hosts;               // address -> downlink
    std::unordered_map<PacketSink*, Ingress> _ingress;       // delivering pipe -> its link
    std::unordered_set<Packet*> _in_pipeline;
};

#endif
