cmake_minimum_required(VERSION 3.16)
project(driver_ftbatterylink LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# ValveSoftware/openvr の headers/ ディレクトリ（openvr_driver.h を含む）を指定する
set(OPENVR_INCLUDE_DIR "" CACHE PATH "Path to OpenVR SDK headers directory containing openvr_driver.h")
if(NOT EXISTS "${OPENVR_INCLUDE_DIR}/openvr_driver.h")
    message(FATAL_ERROR "OPENVR_INCLUDE_DIR must point to a directory containing openvr_driver.h")
endif()

add_library(driver_ftbatterylink SHARED
    src/driver_ftbatterylink.cpp
    src/state_json_parser.h
)

target_include_directories(driver_ftbatterylink PRIVATE
    "${OPENVR_INCLUDE_DIR}"
)

target_compile_definitions(driver_ftbatterylink PRIVATE
    WIN32_LEAN_AND_MEAN
    NOMINMAX
    _CRT_SECURE_NO_WARNINGS
)

if(MSVC)
    target_compile_options(driver_ftbatterylink PRIVATE /W4 /utf-8)
endif()

# OpenVR 規約: driver_<name>.dll
set_target_properties(driver_ftbatterylink PROPERTIES
    PREFIX ""
    OUTPUT_NAME "driver_ftbatterylink"
)
