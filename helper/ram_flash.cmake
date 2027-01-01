# Pico SDK 2.2.0 omits flash_do_cmd in no_flash builds. Enable only its
# low-level command block in a private copy. Keep the RAM-safe ROM XIP
# restore path, never copy or execute boot2 from the device being probed.
if(PICO_SDK_VERSION_STRING VERSION_EQUAL "2.2.0")
    set(flash_src "${PICO_SDK_PATH}/src/rp2_common/hardware_flash/flash.c")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${flash_src}")
    file(READ "${flash_src}" flash_code)
    set(guard "#if !PICO_NO_FLASH\n// Bitbanging the chip select")
    string(FIND "${flash_code}" "${guard}" guard_pos)
    if(guard_pos LESS 0)
        message(FATAL_ERROR "Unexpected SDK flash command implementation")
    endif()
    string(REPLACE "${guard}" "#if 1\n// Bitbanging the chip select" flash_code "${flash_code}")
    file(CONFIGURE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/reader_flash.c" CONTENT "@flash_code@" @ONLY)
    set_source_files_properties("${flash_src}" PROPERTIES HEADER_FILE_ONLY ON)
    target_sources(${PROJECT_NAME} PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/reader_flash.c")
endif()
