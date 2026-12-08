// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
#ifndef UEC_MP_FLOWLET_H
#define UEC_MP_FLOWLET_H

#include "uec_mp.h"

/*
 * Sender-side flowlets: keep one entropy value while packets go out back to back, and draw a
 * new one when the sender has been idle for longer than the gap. The switch hashes the entropy
 * like any other, so a new entropy is a new path. Feedback is ignored, as in UecMpOblivious.
 */
class UecMpFlowlet : public UecMultipath {
public:
    UecMpFlowlet(simtime_picosec gap, bool debug);
    void processEv(uint16_t path_id, PathFeedback feedback) override {}
    uint16_t nextEntropy(uint64_t seq_sent, uint64_t cur_cwnd_in_pkts) override;
    uint64_t flowlets() const { return _flowlets; }

private:
    simtime_picosec _gap;
    simtime_picosec _last_send;
    uint16_t _entropy;
    uint64_t _flowlets;
};

#endif
