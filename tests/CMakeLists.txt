add_executable(test_geometry test_geometry.cpp)
target_link_libraries(test_geometry PRIVATE cgshop_core)
target_compile_options(test_geometry PRIVATE -UNDEBUG)
add_test(NAME geometry COMMAND test_geometry)

add_executable(test_algorithms test_algorithms.cpp)
target_link_libraries(test_algorithms PRIVATE cgshop_core)
target_compile_options(test_algorithms PRIVATE -UNDEBUG)
target_compile_definitions(test_algorithms PRIVATE
    CGSHOP_TEST_FIXTURE_DIR="${PROJECT_SOURCE_DIR}/tests/fixtures"
)
add_test(NAME algorithms COMMAND test_algorithms)

add_executable(test_io test_io.cpp)
target_link_libraries(test_io PRIVATE cgshop_core)
target_compile_options(test_io PRIVATE -UNDEBUG)
target_compile_definitions(test_io PRIVATE
    CGSHOP_TEST_FIXTURE_DIR="${PROJECT_SOURCE_DIR}/tests/fixtures"
)
add_test(NAME io COMMAND test_io)

add_executable(test_execution_control test_execution_control.cpp)
target_link_libraries(test_execution_control PRIVATE cgshop_core)
target_compile_options(test_execution_control PRIVATE -UNDEBUG)
add_test(NAME execution_control COMMAND test_execution_control)

add_executable(test_decomposition test_decomposition.cpp)
target_link_libraries(test_decomposition PRIVATE cgshop_core)
target_compile_options(test_decomposition PRIVATE -UNDEBUG)
target_compile_definitions(test_decomposition PRIVATE
    CGSHOP_TEST_FIXTURE_DIR="${PROJECT_SOURCE_DIR}/tests/fixtures"
)
add_test(NAME decomposition COMMAND test_decomposition)

add_executable(internal_solution_check internal_solution_check.cpp)
target_link_libraries(internal_solution_check PRIVATE cgshop_core)
target_compile_options(internal_solution_check PRIVATE -UNDEBUG)

find_package(Python3 COMPONENTS Interpreter)
if(Python3_Interpreter_FOUND)
    add_test(
        NAME rooted_flow
        COMMAND ${Python3_EXECUTABLE} ${PROJECT_SOURCE_DIR}/tests/test_rooted_flow.py
    )
    set_tests_properties(rooted_flow PROPERTIES
        WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
    )
    add_test(
        NAME rooted_flow_official_verifier
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_rooted_flow_official.py
    )
    set_tests_properties(rooted_flow_official_verifier PROPERTIES
        WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
    )
    add_test(
        NAME solution_metrics
        COMMAND ${Python3_EXECUTABLE} ${PROJECT_SOURCE_DIR}/tests/test_solution_metrics.py
    )
    add_test(
        NAME runtime_config
        COMMAND ${Python3_EXECUTABLE} ${PROJECT_SOURCE_DIR}/tests/test_runtime_config.py
    )
    add_test(
        NAME solver_result
        COMMAND ${Python3_EXECUTABLE} ${PROJECT_SOURCE_DIR}/tests/test_solver_result.py
    )
    add_test(
        NAME instance_profiler
        COMMAND ${Python3_EXECUTABLE} ${PROJECT_SOURCE_DIR}/tests/test_instance_profiler.py
    )
    add_test(
        NAME solver_policy
        COMMAND ${Python3_EXECUTABLE} ${PROJECT_SOURCE_DIR}/tests/test_solver_policy.py
    )
    add_test(
        NAME reference_comparison
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_reference_comparison.py
    )
    add_test(
        NAME benchmark_resources
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_benchmark_resources.py
    )
    add_test(
        NAME benchmark_cli
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_benchmark_cli.py
                $<TARGET_FILE:solver>
    )
    add_test(
        NAME benchmark_reports
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_benchmark_reports.py
    )
    add_test(
        NAME visualization
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_visualization.py
                $<TARGET_FILE:internal_solution_check>
    )
    add_test(
        NAME official_pyutils_compat
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_pyutils_compat.py
    )
    add_test(
        NAME decomposition_official
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_decomposition_official.py
                $<TARGET_FILE:test_decomposition>
    )
    add_test(
        NAME contest_instance_classification
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_contest_instance_classification.py
    )
    add_test(
        NAME auto_solve_cli
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_auto_solve_cli.py
                $<TARGET_FILE:solver>
    )
    add_test(
        NAME runtime_config_cli
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_runtime_config_cli.py
                $<TARGET_FILE:solver>
                ${PROJECT_SOURCE_DIR}/tests/fixtures/instances/tiny-square.instance.json
    )
    add_test(
        NAME tier_light_campaign
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_tier_light_campaign.py
    )
endif()

if(CGSHOP_ENABLE_ROOTED_FLOW_SCIP)
    add_executable(test_scip_backend test_scip_backend.cpp)
    target_link_libraries(test_scip_backend PRIVATE rooted_flow_scip)
    target_compile_options(test_scip_backend PRIVATE -UNDEBUG)
    add_test(NAME scip_backend_smoke COMMAND test_scip_backend)
    add_executable(test_rooted_flow_serializer test_rooted_flow_serializer.cpp)
    target_link_libraries(test_rooted_flow_serializer PRIVATE rooted_flow_scip)
    target_compile_options(test_rooted_flow_serializer PRIVATE -UNDEBUG)
    add_test(NAME rooted_flow_native_serializer COMMAND test_rooted_flow_serializer)
    add_test(
        NAME rooted_flow_native_p1b_parity
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_p1b_native_parity.py
                $<TARGET_FILE:scip_p1b_solver>
    )
    add_test(
        NAME rooted_flow_native_official_input
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_official_input_native.py
                $<TARGET_FILE:scip_p1b_solver>
    )
    add_test(
        NAME rooted_flow_native_decode
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_native_decode.py
                $<TARGET_FILE:scip_p1b_solver>
    )
    add_test(
        NAME rooted_flow_native_p4_4_pipeline
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_native_pipeline.py
                $<TARGET_FILE:scip_p1b_solver>
    )
    add_test(
        NAME rooted_flow_native_p4_5_differential
        COMMAND ${Python3_EXECUTABLE}
                ${PROJECT_SOURCE_DIR}/tests/test_p4_5_differential.py
                $<TARGET_FILE:scip_p1b_solver>
    )
    set_tests_properties(rooted_flow_native_p1b_parity PROPERTIES
        WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
    )
    set_tests_properties(rooted_flow_native_official_input PROPERTIES
        WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
    )
    set_tests_properties(rooted_flow_native_decode PROPERTIES
        WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
    )
    set_tests_properties(rooted_flow_native_p4_4_pipeline PROPERTIES
        WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
    )
    set_tests_properties(rooted_flow_native_p4_5_differential PROPERTIES
        WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1"
    )
endif()
