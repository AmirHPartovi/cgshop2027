cmake_minimum_required(VERSION 3.16)
project(cgshop2027_solver LANGUAGES CXX)

option(CGSHOP_ENABLE_ROOTED_FLOW_SCIP "Enable the optional native SCIP rooted-flow backend" OFF)
set(SCIP_ROOT "" CACHE PATH "Path to an official SCIP SDK installation")

find_program(KONT_CMD_EXECUTABLE
    NAMES kont_cmd
    PATHS /Applications/kont72/bin
)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(MSVC)
    add_compile_options(/W4 /WX)
else()
    add_compile_options(-Wall -Wextra -Wpedantic -Werror)
endif()

set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)

set(CORE_SOURCES
    src/core/Point.cpp
    src/core/Polyomino.cpp
    src/core/GeometryUtils.cpp
    src/core/Problem.cpp
    src/core/Solution.cpp
    src/core/SolverResult.cpp
    src/core/RuntimeConfig.cpp
    src/core/ExecutionControl.cpp
    src/io/InstanceReader.cpp
    src/io/SolutionReader.cpp
    src/io/SolutionWriter.cpp
)
set(UTIL_SOURCES src/utils/Logger.cpp)
set(ALGORITHM_SOURCES
    src/algorithms/BaseAlgorithm.cpp
    src/algorithms/TourConstruction.cpp
    src/algorithms/StripAlgorithm.cpp
    src/algorithms/PartitioningAlgorithm.cpp
    src/algorithms/LocalSearch.cpp
    src/algorithms/AnchorCoverAlgorithm.cpp
    src/algorithms/BalancedGreedyRouteAlgorithm.cpp
    src/algorithms/BoustrophedonAlgorithm.cpp
    src/algorithms/StcAlgorithm.cpp
    src/algorithms/TspCovAlgorithm.cpp
    src/algorithms/FredericksonSplitAlgorithm.cpp
    src/algorithms/MstcAlgorithm.cpp
    src/algorithms/RegionPartitionAssignAlgorithm.cpp
    src/algorithms/IlpAlgorithm.cpp
    src/algorithms/ColumnGenerationAlgorithm.cpp
    src/algorithms/LnsMultiCutterAlgorithm.cpp
    src/algorithms/HybridSolver.cpp
    src/algorithms/RegionPartitioner.cpp
    src/algorithms/LocalSubproblemSolver.cpp
    src/algorithms/MergeSolver.cpp
    src/algorithms/DecomposeSolver.cpp
)

add_library(cgshop_core ${CORE_SOURCES} ${UTIL_SOURCES} ${ALGORITHM_SOURCES})
target_include_directories(cgshop_core PUBLIC src)
target_compile_definitions(cgshop_core PUBLIC
    CGSHOP_PROJECT_SOURCE_DIR="${CMAKE_SOURCE_DIR}"
    CGSHOP_DEFAULT_CONFIG="${CMAKE_SOURCE_DIR}/config/default.json"
    CGSHOP_SOLVER_MODES_CONFIG="${CMAKE_SOURCE_DIR}/config/solver_modes.json"
)
if(KONT_CMD_EXECUTABLE)
    target_compile_definitions(cgshop_core PRIVATE
        CGSHOP_KONT_CMD="${KONT_CMD_EXECUTABLE}"
    )
endif()

add_executable(solver src/main.cpp)
target_link_libraries(solver PRIVATE cgshop_core)

if(CGSHOP_ENABLE_ROOTED_FLOW_SCIP)
    if(NOT SCIP_ROOT)
        message(FATAL_ERROR "CGSHOP_ENABLE_ROOTED_FLOW_SCIP requires SCIP_ROOT")
    endif()
    if(NOT EXISTS "${SCIP_ROOT}/include/scip/scip.h")
        message(FATAL_ERROR "SCIP SDK headers not found under SCIP_ROOT=${SCIP_ROOT}")
    endif()

    set(SCIP_LIBRARY "${SCIP_ROOT}/lib/libscip.10.1.0.dylib")
    set(SCIP_GMP_LIBRARY "${SCIP_ROOT}/lib/libgmp.10.dylib")
    set(SCIP_GMPXX_LIBRARY "${SCIP_ROOT}/lib/libgmpxx.4.dylib")
    set(SCIP_MPFR_LIBRARY "${SCIP_ROOT}/lib/libmpfr.6.dylib")
    set(SCIP_TBB_LIBRARY "${SCIP_ROOT}/lib/libtbb.12.dylib")
    foreach(SCIP_DEPENDENCY
        "${SCIP_LIBRARY}"
        "${SCIP_GMP_LIBRARY}"
        "${SCIP_GMPXX_LIBRARY}"
        "${SCIP_MPFR_LIBRARY}"
        "${SCIP_TBB_LIBRARY}"
    )
        if(NOT EXISTS "${SCIP_DEPENDENCY}")
            message(FATAL_ERROR "SCIP SDK dependency not found: ${SCIP_DEPENDENCY}")
        endif()
    endforeach()

    add_library(rooted_flow_scip
        src/solvers/scip/Json.cpp
        src/solvers/scip/LinearModel.cpp
        src/solvers/scip/NativeMemoryTrace.cpp
        src/solvers/scip/RootedFlowBuilder.cpp
        src/solvers/scip/RootedFlowDecoder.cpp
        src/solvers/scip/OfficialSolutionSerializer.cpp
        src/solvers/scip/OfficialInput.cpp
        src/solvers/scip/ScipBackend.cpp
    )
    target_include_directories(rooted_flow_scip
        PUBLIC
            ${CMAKE_CURRENT_SOURCE_DIR}/src
            ${SCIP_ROOT}/include
    )
    if(NOT MSVC)
        target_compile_options(rooted_flow_scip PRIVATE -Wno-unused-parameter)
    endif()
    target_link_libraries(rooted_flow_scip PUBLIC
        "${SCIP_LIBRARY}"
        "${SCIP_GMP_LIBRARY}"
        "${SCIP_GMPXX_LIBRARY}"
        "${SCIP_MPFR_LIBRARY}"
        "${SCIP_TBB_LIBRARY}"
    )
    if(APPLE)
        set_target_properties(rooted_flow_scip PROPERTIES
            BUILD_RPATH "${SCIP_ROOT}/lib"
            INSTALL_RPATH "@loader_path"
        )
    endif()

    add_executable(scip_ir_solver src/solvers/scip/scip_ir_solver.cpp)
    target_link_libraries(scip_ir_solver PRIVATE rooted_flow_scip)
    add_executable(scip_p1b_solver src/solvers/scip/scip_p1b_solver.cpp)
    target_link_libraries(scip_p1b_solver PRIVATE rooted_flow_scip)
    if(APPLE)
        set_target_properties(scip_ir_solver PROPERTIES
            BUILD_RPATH "${SCIP_ROOT}/lib"
        )
        set_target_properties(scip_p1b_solver PROPERTIES
            BUILD_RPATH "${SCIP_ROOT}/lib"
        )
    endif()
endif()

enable_testing()
add_subdirectory(tests)
