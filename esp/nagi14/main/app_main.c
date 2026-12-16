#include <stdio.h>
#include <string.h>
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include "esp_log.h"
#include "lm12.h"
#include "nagi_core.h"
#include "net.h"
void app_main(void){
    usb_serial_jtag_driver_config_t cfg=USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    if(usb_serial_jtag_driver_install(&cfg)!=ESP_OK)return;
    usb_serial_jtag_vfs_use_driver();
    usb_serial_jtag_vfs_set_rx_line_endings(ESP_LINE_ENDINGS_CR);
    usb_serial_jtag_vfs_set_tx_line_endings(ESP_LINE_ENDINGS_CRLF);
    setvbuf(stdin,NULL,_IONBF,0);setvbuf(stdout,NULL,_IONBF,0);
    esp_log_level_set("*",ESP_LOG_WARN);
    if(!nagi_core_init()){puts("core initialization failed");return;}
    /* No radio is started at boot, even in the optional wireless build. */
    printf("Nagi Open ready (%d replies, %d intents) wireless off. /help\n",lm12_nrep(),lm12_nint());
    static char line[NAGI_MAX_INPUT+2],out[1400];size_t len=0;int dropping=0;
    for(;;){
        int c=getchar();if(c==EOF)continue;
        if(c=='\r'||c=='\n'){
            if(dropping)puts("invalid input");
            else if(len){line[len]=0;if(nagi_handle(line,out,sizeof out,NAGI_SRC_USB))fputs(out,stdout);}
            memset(line,0,sizeof line);memset(out,0,sizeof out);len=0;dropping=0;
        }else if(c==0||len>=NAGI_MAX_INPUT)dropping=1;
        else if(!dropping)line[len++]=(char)c;
    }
}
