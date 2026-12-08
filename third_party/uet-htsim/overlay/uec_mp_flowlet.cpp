// -*- c-basic-offset: 4; indent-tabs-mode: nil -*-
#include "uec_mp_flowlet.h"

#include <cstdlib>

UecMpFlowlet::UecMpFlowlet(simtime_picosec gap, bool debug)
    : UecMultipath(debug), _gap(gap), _last_send(0), _entropy(rand() & 0xffff), _flowlets(1) {}

uint16_t UecMpFlowlet::nextEntropy(uint64_t, uint64_t) {
    simtime_picosec now = EventList::getTheEventList().now();
    if (now - _last_send > _gap && _last_send != 0) {
        _entropy = rand() & 0xffff;
        _flowlets++;
    }
    _last_send = now;
    return _entropy;
}
