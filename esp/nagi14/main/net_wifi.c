/* Optional wireless preview: WPA2 + HTTPS POST + per-activation bearer token.
 * No plaintext HTTP listener, raw TCP listener, stored conversations, or MAC-derived SSID.
 */
#include <string.h>
#include <stdio.h>
#include <stdint.h>
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_https_server.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "nagi_core.h"
#include "net.h"
#include "ap_secret.h"

extern const uint8_t cert_start[] asm("_binary_tls_cert_pem_start");
extern const uint8_t cert_end[] asm("_binary_tls_cert_pem_end");
extern const uint8_t key_start[] asm("_binary_tls_key_pem_start");
extern const uint8_t key_end[] asm("_binary_tls_key_pem_end");
static const char ssid[]="Nagi-Local";
static char bearer[65];
static volatile int on,clients;
static int inited;
static int64_t last_request;
static httpd_handle_t server;
static esp_netif_t *ap_netif;

int wifi_on(void){return on;}
int wifi_clients(void){return clients;}
const char *wifi_ssid(void){return on?ssid:"off";}
const char *wifi_diag(void){return "HTTPS-only; static client IPv4; no DHCP";}
static void random_token(void){
    uint8_t b[32];esp_fill_random(b,sizeof b);
    static const char hex[]="0123456789abcdef";
    for(unsigned i=0;i<sizeof b;i++){bearer[2*i]=hex[b[i]>>4];bearer[2*i+1]=hex[b[i]&15];}
    bearer[64]=0;memset(b,0,sizeof b);
}
static void evh(void *arg,esp_event_base_t base,int32_t id,void *data){
    (void)arg;(void)base;(void)data;
    if(id==WIFI_EVENT_AP_STACONNECTED){clients=1;nagi_reset_session(NAGI_SRC_HTTP);}
    else if(id==WIFI_EVENT_AP_STADISCONNECTED){clients=0;nagi_reset_session(NAGI_SRC_HTTP);}
}
static void headers(httpd_req_t *r){
    httpd_resp_set_hdr(r,"Cache-Control","no-store");
    httpd_resp_set_hdr(r,"Referrer-Policy","no-referrer");
    httpd_resp_set_hdr(r,"X-Content-Type-Options","nosniff");
    httpd_resp_set_hdr(r,"X-Frame-Options","DENY");
    httpd_resp_set_hdr(r,"Content-Security-Policy",
      "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'");
}
static const char page[]=
"<!doctype html><html lang=ja><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
"<title>Nagi Open</title><style>body{font:16px system-ui;background:#111827;color:#e5e7eb;max-width:36rem;padding:24px;margin:auto}input,button{font:inherit;width:100%;box-sizing:border-box;padding:12px;margin:6px 0}pre{white-space:pre-wrap}</style>"
"<h1>Nagi Open</h1><p>USBに表示された一時トークンで接続します。ページを閉じると履歴は消えます。</p>"
"<label>一時トークン<input id=token type=password autocomplete=off maxlength=64></label>"
"<label>会話<input id=q autocomplete=off maxlength=511></label><button id=b>送信</button><pre id=out></pre>"
"<script>const t=document.getElementById('token'),q=document.getElementById('q'),b=document.getElementById('b'),o=document.getElementById('out');"
"b.onclick=async()=>{if(b.disabled)return;const msg=q.value;const token=t.value.trim();if(!msg||!token)return;b.disabled=true;q.value='';"
"try{const r=await fetch('/talk',{method:'POST',headers:{'Content-Type':'text/plain; charset=utf-8','Authorization':'Bearer '+token},body:msg,cache:'no-store',credentials:'omit',redirect:'error'});"
"o.textContent=r.ok?await r.text():'接続できません ('+r.status+')';}catch(e){o.textContent='通信エラー';}finally{b.disabled=false;}};"
"addEventListener('pagehide',()=>{t.value='';q.value='';o.textContent='';});</script></html>";
static esp_err_t root(httpd_req_t *r){headers(r);httpd_resp_set_type(r,"text/html; charset=utf-8");return httpd_resp_send(r,page,sizeof page-1);}
static esp_err_t reject(httpd_req_t *r,const char *status,const char *msg){headers(r);httpd_resp_set_status(r,status);httpd_resp_set_type(r,"text/plain; charset=utf-8");/* Close connections with unread bodies. */httpd_resp_set_hdr(r,"Connection","close");return httpd_resp_sendstr(r,msg);}
static int authorized(httpd_req_t *r){
    char h[72]={0};int ok=0;
    if(on && bearer[0] && httpd_req_get_hdr_value_len(r,"Authorization")==71 &&
       httpd_req_get_hdr_value_str(r,"Authorization",h,sizeof h)==ESP_OK){
        unsigned diff=0;
        const char prefix[]="Bearer ";
        for(unsigned i=0;i<7;i++)diff|=(unsigned char)h[i]^(unsigned char)prefix[i];
        for(unsigned i=0;i<64;i++)diff|=(unsigned char)h[i+7]^(unsigned char)bearer[i];
        ok=(diff==0);
    }
    memset(h,0,sizeof h);return ok;
}
static esp_err_t talk(httpd_req_t *r){
    /* An httpd instance serializes handlers. Bound rate, body, and timeout. */
    int64_t now=esp_timer_get_time();
    if(last_request && now-last_request<250000)return reject(r,"429 Too Many Requests","slow down\n");
    last_request=now;
    if(!authorized(r))return reject(r,"401 Unauthorized","authorization required\n");
    if(r->content_len==0 || r->content_len>NAGI_MAX_INPUT)return reject(r,"400 Bad Request","invalid input\n");
    char input[NAGI_MAX_INPUT+1],out[1400];size_t n=0;
    while(n<r->content_len){
        int k=httpd_req_recv(r,input+n,r->content_len-n);
        if(k<=0){memset(input,0,sizeof input);return reject(r,"400 Bad Request","invalid body\n");}
        n+=(size_t)k;
    }
    if(memchr(input,0,n)){memset(input,0,sizeof input);return reject(r,"400 Bad Request","invalid input\n");}
    input[n]=0;
    if(!nagi_valid_input(input)){memset(input,0,sizeof input);return reject(r,"400 Bad Request","invalid input\n");}
    int ok=nagi_handle(input,out,sizeof out,NAGI_SRC_HTTP);memset(input,0,sizeof input);
    headers(r);httpd_resp_set_type(r,"text/plain; charset=utf-8");
    esp_err_t res=httpd_resp_sendstr(r,ok?out:"invalid input\n");memset(out,0,sizeof out);return res;
}
void wifi_start_ap(void){
    if(inited)return;
    if(esp_netif_init()!=ESP_OK || esp_event_loop_create_default()!=ESP_OK)return;
    esp_netif_t *ap=esp_netif_create_default_wifi_ap();if(!ap)return;
    /* Disable the DHCP server. A client configures its local IPv4 address
       manually, leaving gateway and DNS blank. No internet forwarding. */
    ap_netif=ap;
    esp_netif_dhcp_status_t status;
    if(esp_netif_dhcps_get_status(ap,&status)!=ESP_OK)return;
    if(status==ESP_NETIF_DHCP_STARTED && esp_netif_dhcps_stop(ap)!=ESP_OK)return;
    esp_netif_ip_info_t ip={0};ip.ip.addr=ESP_IP4TOADDR(192,168,4,1);
    ip.netmask.addr=ESP_IP4TOADDR(255,255,255,0);ip.gw.addr=0;
    if(esp_netif_set_ip_info(ap,&ip)!=ESP_OK)return;
    wifi_init_config_t cfg=WIFI_INIT_CONFIG_DEFAULT();cfg.nvs_enable=0;
    if(esp_wifi_init(&cfg)!=ESP_OK)return;
    if(esp_wifi_set_storage(WIFI_STORAGE_RAM)!=ESP_OK ||
       esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,evh,NULL)!=ESP_OK ||
       esp_wifi_set_mode(WIFI_MODE_AP)!=ESP_OK)return;
    wifi_config_t wc={0};memcpy(wc.ap.ssid,ssid,sizeof ssid-1);wc.ap.ssid_len=sizeof ssid-1;
    const size_t plen=strlen(NAGI_AP_PASS);if(plen<16 || plen>63)return;
    memcpy(wc.ap.password,NAGI_AP_PASS,plen);
    wc.ap.channel=6;wc.ap.max_connection=1;wc.ap.authmode=WIFI_AUTH_WPA2_PSK;wc.ap.pmf_cfg.required=true;
    if(esp_wifi_set_config(WIFI_IF_AP,&wc)!=ESP_OK)return;
    inited=1;
}
void wifi_set(int v){
    if(!v){
        on=0;
        if(server){httpd_ssl_stop(server);server=NULL;}
        if(inited)esp_wifi_stop();
        memset(bearer,0,sizeof bearer);clients=0;last_request=0;
        nagi_reset_session(NAGI_SRC_HTTP);return;
    }
    if(on)return;
    wifi_start_ap();if(!inited)return;
    if(esp_wifi_start()!=ESP_OK)return;
    esp_netif_dhcp_status_t status;
    if(esp_netif_dhcps_get_status(ap_netif,&status)!=ESP_OK ||
       (status==ESP_NETIF_DHCP_STARTED && esp_netif_dhcps_stop(ap_netif)!=ESP_OK) ||
       esp_netif_dhcps_get_status(ap_netif,&status)!=ESP_OK ||
       status==ESP_NETIF_DHCP_STARTED){wifi_set(0);return;}
    random_token();nagi_reset_session(NAGI_SRC_HTTP);last_request=0;
    httpd_ssl_config_t hc=HTTPD_SSL_CONFIG_DEFAULT();
    hc.servercert=cert_start;hc.servercert_len=cert_end-cert_start;
    hc.prvtkey_pem=key_start;hc.prvtkey_len=key_end-key_start;
    hc.port_secure=443;hc.httpd.max_open_sockets=1;hc.httpd.recv_wait_timeout=4;hc.httpd.send_wait_timeout=4;
    hc.httpd.stack_size=12288;
    if(httpd_ssl_start(&server,&hc)!=ESP_OK){wifi_set(0);return;}
    httpd_uri_t a={.uri="/",.method=HTTP_GET,.handler=root},b={.uri="/talk",.method=HTTP_POST,.handler=talk};
    if(httpd_register_uri_handler(server,&a)!=ESP_OK||httpd_register_uri_handler(server,&b)!=ESP_OK){wifi_set(0);return;}
    on=1;
    /* Local physical USB only; never repeat this in HTTP/BLE or log files. */
    printf("HTTPS preview enabled. Session token (USB only): %s\n",bearer);
}
