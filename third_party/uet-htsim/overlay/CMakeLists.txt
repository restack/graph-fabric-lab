# Builds htsim_graph: upstream uet-htsim's libraries plus the GraphSwitch overlay in this folder.
# Upstream stays untouched; build.sh points HTSIM_SIM at its checkout.
cmake_minimum_required(VERSION 3.16)
project(htsim_graph LANGUAGES CXX)

set(HTSIM_SIM "" CACHE PATH "uet-htsim's htsim/sim folder")
if(NOT EXISTS "${HTSIM_SIM}/CMakeLists.txt")
    message(FATAL_ERROR "HTSIM_SIM=${HTSIM_SIM} is not an htsim/sim checkout; run build.sh")
endif()

# Upstream's targets, built only as far as htsim_graph needs them.
add_subdirectory(${HTSIM_SIM} htsim EXCLUDE_FROM_ALL)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
# Same flags as upstream, asserts kept on.
add_executable(htsim_graph main_graph.cpp graph_switch.cpp graph_topology.cpp uec_mp_flowlet.cpp)
target_compile_options(htsim_graph PRIVATE -Wall -Wsign-compare -Wuninitialized -O3 -g)
target_include_directories(htsim_graph PRIVATE ${HTSIM_SIM} ${HTSIM_SIM}/datacenter)
target_link_libraries(htsim_graph PRIVATE htsim_dc htsim)
