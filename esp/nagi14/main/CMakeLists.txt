if(CONFIG_NAGI_WIRELESS_PREVIEW)
    if(NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/ap_secret.h" OR
       NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tls_cert.pem" OR
       NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tls_key.pem")
        message(FATAL_ERROR "Generate device-local secrets using ../make_secret.sh before configuring wireless.")
    endif()
    idf_component_register(SRCS "app_main.c" "lm12.c" "nagi_core.c" "net_wifi.c" "net_ble.c"
        INCLUDE_DIRS "." EMBED_TXTFILES "tls_cert.pem" "tls_key.pem"
        PRIV_REQUIRES esp_driver_usb_serial_jtag vfs esp_timer esp_wifi esp_netif esp_event esp_https_server bt)
else()
    idf_component_register(SRCS "app_main.c" "lm12.c" "nagi_core.c" "net_disabled.c"
        INCLUDE_DIRS "." PRIV_REQUIRES esp_driver_usb_serial_jtag vfs esp_timer)
endif()
