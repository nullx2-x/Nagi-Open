/* Optional BLE preview. Explicit USB activation, one authenticated encrypted
 * connection, secure-connections passkey pairing, notify-only TX, no bonding.
 */
#include <string.h>
#include <stdio.h>
#include <stdint.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "host/ble_hs.h"
#include "host/ble_sm.h"
#include "host/util/util.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "nagi_core.h"
#include "net.h"

static const ble_uuid128_t SVC=BLE_UUID128_INIT(0x9e,0xca,0xdc,0x24,0x0e,0xe5,0xa9,0xe0,0x93,0xf3,0xa3,0xb5,0x01,0x00,0x40,0x6e);
static const ble_uuid128_t RXC=BLE_UUID128_INIT(0x9e,0xca,0xdc,0x24,0x0e,0xe5,0xa9,0xe0,0x93,0xf3,0xa3,0xb5,0x02,0x00,0x40,0x6e);
static const ble_uuid128_t TXC=BLE_UUID128_INIT(0x9e,0xca,0xdc,0x24,0x0e,0xe5,0xa9,0xe0,0x93,0xf3,0xa3,0xb5,0x03,0x00,0x40,0x6e);
static const char name[]="Nagi-Local";
static volatile int inited,synced,on,subscribed,mtu=23;
static volatile uint16_t conn=BLE_HS_CONN_HANDLE_NONE;
static volatile uint32_t epoch;
static uint16_t tx_handle;
static int64_t last_rx;
static QueueHandle_t queue;
typedef struct {uint16_t connection;uint32_t generation;char line[NAGI_MAX_INPUT+1];} work_t;

int ble_on(void){return on;}
int ble_connected(void){return conn!=BLE_HS_CONN_HANDLE_NONE;}
int ble_mtu(void){return mtu;}
const char *ble_name(void){return on?name:"off";}
void ble_diag(char *out,int size){snprintf(out,size,"authenticated-only; no reply history");}
static int secure_connection(uint16_t c){
    struct ble_gap_conn_desc d;
    return on && c==conn && ble_gap_conn_find(c,&d)==0 &&
        d.sec_state.encrypted && d.sec_state.authenticated;
}
static int gatt_cb(uint16_t ch,uint16_t ah,struct ble_gatt_access_ctxt *ctxt,void *arg){
    (void)ah;(void)arg;
    if(!secure_connection(ch))return BLE_ATT_ERR_INSUFFICIENT_AUTHEN;
    if(ctxt->op!=BLE_GATT_ACCESS_OP_WRITE_CHR)return BLE_ATT_ERR_UNLIKELY;
    int64_t now=esp_timer_get_time();
    if(last_rx && now-last_rx<250000)return BLE_ATT_ERR_INSUFFICIENT_RES;
    work_t w={.connection=ch,.generation=epoch};uint16_t n=0;
    if(ble_hs_mbuf_to_flat(ctxt->om,w.line,NAGI_MAX_INPUT,&n) || !n || memchr(w.line,0,n))return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    if(n && w.line[n-1]=='\n')n--;
    if(n && w.line[n-1]=='\r')n--;
    w.line[n]=0;
    if(!nagi_valid_input(w.line))return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    last_rx=now;
    BaseType_t result=xQueueSend(queue,&w,0);memset(&w,0,sizeof w);
    return result==pdTRUE?0:BLE_ATT_ERR_INSUFFICIENT_RES;
}
static const struct ble_gatt_svc_def svcs[]={
    {.type=BLE_GATT_SVC_TYPE_PRIMARY,.uuid=&SVC.u,.characteristics=(struct ble_gatt_chr_def[]){
        {.uuid=&RXC.u,.access_cb=gatt_cb,.flags=BLE_GATT_CHR_F_WRITE|BLE_GATT_CHR_F_WRITE_ENC|BLE_GATT_CHR_F_WRITE_AUTHEN},
        {.uuid=&TXC.u,.access_cb=gatt_cb,.val_handle=&tx_handle,.flags=BLE_GATT_CHR_F_NOTIFY},
        {0}}},
    {0}};
static void clear_session(void){
    epoch++;subscribed=0;mtu=23;last_rx=0;
    if(queue){work_t w;while(xQueueReceive(queue,&w,0)==pdTRUE)memset(&w,0,sizeof w);}
    nagi_reset_session(NAGI_SRC_BLE);
}
static int gap_cb(struct ble_gap_event *e,void *arg);
static int advertise(void){
    struct ble_hs_adv_fields f={0};f.flags=BLE_HS_ADV_F_DISC_GEN|BLE_HS_ADV_F_BREDR_UNSUP;
    f.uuids128=(ble_uuid128_t*)&SVC;f.num_uuids128=1;f.uuids128_is_complete=1;
    struct ble_hs_adv_fields s={0};s.name=(uint8_t*)name;s.name_len=strlen(name);s.name_is_complete=1;
    struct ble_gap_adv_params p={0};p.conn_mode=BLE_GAP_CONN_MODE_UND;p.disc_mode=BLE_GAP_DISC_MODE_GEN;
    if(ble_gap_adv_set_fields(&f)||ble_gap_adv_rsp_set_fields(&s))return 0;
    return ble_gap_adv_start(BLE_OWN_ADDR_RANDOM,NULL,60000,&p,gap_cb,NULL)==0;
}
static int gap_cb(struct ble_gap_event *e,void *arg){
    (void)arg;
    switch(e->type){
    case BLE_GAP_EVENT_CONNECT:
        if(e->connect.status==0 && on){
            clear_session();conn=e->connect.conn_handle;
            if(ble_gap_security_initiate(conn)!=0)ble_gap_terminate(conn,BLE_ERR_REM_USER_CONN_TERM);
        }else {if(e->connect.status==0)ble_gap_terminate(e->connect.conn_handle,BLE_ERR_REM_USER_CONN_TERM);on=0;clear_session();}
        break;
    case BLE_GAP_EVENT_PASSKEY_ACTION:{
        if(!on || e->passkey.conn_handle!=conn || e->passkey.params.action!=BLE_SM_IOACT_DISP){
            ble_gap_terminate(e->passkey.conn_handle,BLE_ERR_REM_USER_CONN_TERM);break;
        }
        struct ble_sm_io io={0};io.action=BLE_SM_IOACT_DISP;
        uint32_t x;do{x=esp_random();}while(x>=4294000000u);
        io.passkey=x%1000000u;
        printf("BLE pairing code (USB only): %06lu\n",(unsigned long)io.passkey);
        if(ble_sm_inject_io(conn,&io)!=0)ble_gap_terminate(conn,BLE_ERR_REM_USER_CONN_TERM);
        break;}
    case BLE_GAP_EVENT_ENC_CHANGE:
        if(e->enc_change.status!=0||!secure_connection(e->enc_change.conn_handle))
            ble_gap_terminate(e->enc_change.conn_handle,BLE_ERR_REM_USER_CONN_TERM);
        break;
    case BLE_GAP_EVENT_DISCONNECT:
        on=0;conn=BLE_HS_CONN_HANDLE_NONE;clear_session();break;
    case BLE_GAP_EVENT_ADV_COMPLETE:
        if(conn==BLE_HS_CONN_HANDLE_NONE)on=0;break;
    case BLE_GAP_EVENT_SUBSCRIBE:
        if(e->subscribe.conn_handle==conn&&e->subscribe.attr_handle==tx_handle)subscribed=e->subscribe.cur_notify;break;
    case BLE_GAP_EVENT_MTU:
        if(e->mtu.conn_handle==conn)mtu=e->mtu.value;break;
    default:break;
    }
    return 0;
}
static void on_sync(void){
    ble_addr_t random_addr;
    /* Do not advertise the device's permanent public MAC address. */
    if(ble_hs_id_gen_rnd(0,&random_addr)||ble_hs_id_set_rnd(random_addr.val))return;
    synced=1;
}
static void on_reset(int reason){
    (void)reason;synced=0;on=0;conn=BLE_HS_CONN_HANDLE_NONE;clear_session();
}
static void host_task(void *p){(void)p;nimble_port_run();nimble_port_freertos_deinit();}
static int still_current(const work_t *w){return w->generation==epoch && subscribed && secure_connection(w->connection);}
static void worker(void *p){
    (void)p;work_t w;char out[1400];
    for(;;){
        if(xQueueReceive(queue,&w,portMAX_DELAY)!=pdTRUE)continue;
        if(still_current(&w)&&nagi_handle(w.line,out,sizeof out,NAGI_SRC_BLE)){
            int len=strlen(out),offset=0;
            while(offset<len && still_current(&w)){
                int limit=mtu-3;if(limit<20)limit=20;if(limit>240)limit=240;
                int n=len-offset<limit?len-offset:limit;
                while(n>0 && offset+n<len && ((unsigned char)out[offset+n]&0xc0)==0x80)n--;
                if(n<=0)break;
                struct os_mbuf *om=ble_hs_mbuf_from_flat(out+offset,n);if(!om)break;
                if(ble_gatts_notify_custom(w.connection,tx_handle,om)!=0)break;
                offset+=n;
            }
        }
        memset(out,0,sizeof out);memset(&w,0,sizeof w);
    }
}
void ble_start(void){
    if(inited)return;
    queue=xQueueCreate(1,sizeof(work_t));if(!queue)return;
    if(nimble_port_init()!=ESP_OK)return;
    ble_hs_cfg.sync_cb=on_sync;ble_hs_cfg.reset_cb=on_reset;
    ble_hs_cfg.sm_io_cap=BLE_SM_IO_CAP_DISP_ONLY;
    ble_hs_cfg.sm_bonding=0;ble_hs_cfg.sm_mitm=1;ble_hs_cfg.sm_sc=1;
    ble_svc_gap_init();ble_svc_gatt_init();
    if(ble_gatts_count_cfg(svcs)||ble_gatts_add_svcs(svcs)||ble_svc_gap_device_name_set(name))return;
    if(xTaskCreate(worker,"nagi_ble",6144,NULL,5,NULL)!=pdPASS)return;
    inited=1;nimble_port_freertos_init(host_task);
    for(int i=0;i<50&&!synced;i++)vTaskDelay(pdMS_TO_TICKS(10));
}
void ble_set(int v){
    if(!v){
        on=0;if(synced){ble_gap_adv_stop();if(conn!=BLE_HS_CONN_HANDLE_NONE)ble_gap_terminate(conn,BLE_ERR_REM_USER_CONN_TERM);}
        clear_session();return;
    }
    if(on||conn!=BLE_HS_CONN_HANDLE_NONE)return;
    ble_start();if(!synced)return;
    clear_session();on=1;if(!advertise())on=0;
}
