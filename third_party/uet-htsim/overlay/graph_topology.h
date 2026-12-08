// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
#ifndef GRAPH_TOPOLOGY_H
#define GRAPH_TOPOLOGY_H

/*
 * The switch graph, hosts and next-hop tables that rnglab.htsim_export writes (format 1):
 *
 *   htsim-graph 1
 *   switches <n>
 *   first_hop all_neighbors|next_hop
 *   max_switch_hops <k>
 *   links <L>
 *   <u> <v>                      L lines; a parallel link repeats. Link i is directed links
 *                                2i (u->v) and 2i+1 (v->u).
 *   hosts <H>
 *   <switch> <speed>             H lines; host i attaches to <switch> at <speed> link units.
 *                                Its uplink is directed link 2L+2i, its downlink 2L+2i+1.
 *   routes <R>
 *   <t> <u> <v>...               next-hop switches of u toward destination switch t.
 *
 * Lines starting with '#' are comments.
 */

#include <cstdint>
#include <string>
#include <vector>
#include "eventlist.h"
#include "queue.h"
#include "pipe.h"
#include "fat_tree_topology.h"  // queue_type
#include "graph_switch.h"

struct GraphSpec {
    uint32_t switches = 0;
    bool spray_from_hosts = false;
    uint32_t max_switch_hops = 0;
    std::vector<std::pair<uint32_t, uint32_t>> links;
    std::vector<uint32_t> host_switch;
    std::vector<double> host_speed;  // link units
    // next_hops[u][t]: switches toward destination switch t from u.
    std::vector<std::vector<std::vector<uint32_t>>> next_hops;

    static GraphSpec load(const std::string& path);
    uint32_t directed_links() const { return 2 * (links.size() + host_switch.size()); }
};

struct GraphQueues {
    queue_type qt;           // COMPOSITE (trimming, ECN) or LOSSLESS_INPUT (PFC, optional ECN)
    mem_b queuesize;
    bool ecn;                // COMPOSITE: mark between ecn_low and ecn_high
    mem_b ecn_low, ecn_high;
    uint16_t trim_size;
    bool disable_trim;
};

class GraphTopology {
public:
    GraphTopology(const GraphSpec& spec, linkspeed_bps linkspeed, const GraphQueues& queues,
                  simtime_picosec hop_latency, simtime_picosec switch_latency, uint32_t seed,
                  EventList& eventlist);

    // [host queue, host pipe, switch (or its input queue)] for host h.
    Route* hostToSwitch(uint32_t h) const;
    GraphSwitch* switchOf(uint32_t h) const { return _switches[_spec.host_switch[h]]; }
    BaseQueue* hostQueue(uint32_t h) const { return _host_up_queue[h]; }
    linkspeed_bps hostSpeed(uint32_t h) const { return _linkspeed * _spec.host_speed[h]; }
    uint32_t hosts() const { return _spec.host_switch.size(); }

    std::vector<uint64_t> link_bytes;  // per directed link, bytes that arrived over it (see GraphSwitch)

private:
    BaseQueue* allocQueue(linkspeed_bps speed);

    const GraphSpec& _spec;
    linkspeed_bps _linkspeed;
    GraphQueues _queues;
    EventList& _eventlist;
    std::vector<GraphSwitch*> _switches;
    std::vector<BaseQueue*> _host_up_queue;
    std::vector<Pipe*> _host_up_pipe;
};

#endif
