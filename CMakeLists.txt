cmake_minimum_required(VERSION 3.16)
project(score_vision_demo LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Threads REQUIRED)

add_library(vision_interfaces INTERFACE)
target_include_directories(vision_interfaces INTERFACE ${CMAKE_CURRENT_SOURCE_DIR})

add_library(vision_frame_time INTERFACE)
target_include_directories(vision_frame_time INTERFACE ${CMAKE_CURRENT_SOURCE_DIR})

add_library(vision_transport INTERFACE)
target_compile_definitions(vision_transport INTERFACE VISION_DEVELOPMENT_TRANSPORT)
target_link_libraries(vision_transport INTERFACE vision_interfaces)

add_library(vision_application INTERFACE)
target_link_libraries(vision_application INTERFACE vision_interfaces vision_transport)

add_library(vision_image INTERFACE)
target_link_libraries(vision_image INTERFACE vision_interfaces)

add_library(vision_synthetic_scene INTERFACE)
target_link_libraries(vision_synthetic_scene INTERFACE vision_interfaces vision_frame_time)

foreach(app IN ITEMS camera_provider pose_estimator pose_viewer)
  add_executable(${app} apps/${app}/main.cpp)
  target_compile_options(${app} PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(${app} PRIVATE
    vision_application vision_frame_time vision_interfaces vision_transport Threads::Threads)
endforeach()

target_link_libraries(camera_provider PRIVATE vision_synthetic_scene)
target_sources(pose_estimator PRIVATE apps/pose_estimator/movenet.cpp)
target_link_libraries(pose_estimator PRIVATE vision_image vision_synthetic_scene ${CMAKE_DL_LIBS})
target_link_libraries(pose_viewer PRIVATE vision_image)

enable_testing()
find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME development_restart COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/restart.py --bin-dir $<TARGET_FILE_DIR:camera_provider>)
add_executable(unit_tests tests/unit.cpp)
target_link_libraries(unit_tests PRIVATE vision_frame_time vision_interfaces vision_synthetic_scene)
add_test(NAME matcher_unit COMMAND unit_tests)
