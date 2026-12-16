#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "esp_timer.h"
#include "esp_system.h"
#include "esp_heap_caps.h"
#include "lm12.h"
#include "nagi_core.h"
#include "net.h"

typedef struct { int n, gap, first, greedy; uint32_t rng; } session_t;
static session_t sessions[4];
static SemaphoreHandle_t mu;
static float rl[1024], il[32];
static int ram_bytes;

static int valid_src(int src){ return src == NAGI_SRC_USB || src == NAGI_SRC_HTTP || src == NAGI_SRC_BLE; }
static session_t initial(int src){ return (session_t){5, 1, 1, 0, 12345u + (uint32_t)src}; }
int nagi_core_init(void){
    mu = xSemaphoreCreateMutex();
    if (!mu) return 0;
    if (lm12_nrep() > 1024 || lm12_nint() > 32) return 0;
    for (int i=0;i<4;i++) sessions[i]=initial(i);
    ram_bytes=lm12_init();
    return 1;
}
int nagi_heads_ram(void){ return ram_bytes; }
void nagi_reset_session(int src){
    if (!mu || !valid_src(src)) return;
    xSemaphoreTake(mu,portMAX_DELAY); sessions[src]=initial(src); xSemaphoreGive(mu);
}
/* Strict bounded UTF-8; reject invalid sequences, NUL is the C terminator,
   and control characters other than the terminal CR/LF stripped by callers. */
int nagi_valid_input(const char *s){
    if (!s) return 0;
    size_t n=0;
    while (n<=NAGI_MAX_INPUT && s[n]) n++;
    if (!n || n>NAGI_MAX_INPUT) return 0;
    for(size_t i=0;i<n;){
        unsigned char a=(unsigned char)s[i++];
        if(a<0x80){ if(a<0x20 || a==0x7f) return 0; continue; }
        unsigned k; uint32_t cp, min;
        if(a>=0xc2 && a<=0xdf){k=1;cp=a&31;min=0x80;}
        else if(a>=0xe0 && a<=0xef){k=2;cp=a&15;min=0x800;}
        else if(a>=0xf0 && a<=0xf4){k=3;cp=a&7;min=0x10000;}
        else return 0;
        if(i+k>n)return 0;
        while(k--){unsigned char b=(unsigned char)s[i++];if((b&0xc0)!=0x80)return 0;cp=(cp<<6)|(b&63);}
        if(cp<min || cp>0x10ffff || (cp>=0xd800 && cp<=0xdfff))return 0;
    }
    return 1;
}
static int bounded_int(const char *s,int min,int max,int *v){
    char *end;long x;
    if(!s || *s<'0' || *s>'9')return 0;
    errno=0;x=strtol(s,&end,10);
    if(errno || *end || x<min || x>max)return 0;
    *v=(int)x;return 1;
}
static void heap_line(char *o,int sz){
    snprintf(o,sz,"heap free=%u internal=%u largest_internal=%u min_ever=%u",
        (unsigned)esp_get_free_heap_size(),(unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL),
        (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL),(unsigned)esp_get_minimum_free_heap_size());
}
int nagi_handle(const char *in,char *out,int outsz,int src){
    if(!out || outsz<1)return 0;
    out[0]=0;
    if(!mu || !valid_src(src) || !in)return 0;
    /* Refuse overlong input instead of truncating into another command. */
    char line[NAGI_MAX_INPUT+1]; size_t n=0;
    while(n<=NAGI_MAX_INPUT && in[n] && in[n]!='\r' && in[n]!='\n')n++;
    if(n>NAGI_MAX_INPUT){snprintf(out,outsz,"invalid input\n");return 1;}
    memcpy(line,in,n);line[n]=0;
    if(!n)return 0;
    if(!nagi_valid_input(line)){snprintf(out,outsz,"invalid input\n");return 1;}
    xSemaphoreTake(mu,portMAX_DELAY);
    session_t *s=&sessions[src]; int v;
    if(line[0]=='/'){
        /* Wireless is a chat channel only. No diagnostics, benchmarks, or configuration. */
        if(src!=NAGI_SRC_USB){snprintf(out,outsz,"commands are USB only\n");goto done;}
        if(!strncmp(line,"/n ",3)){
            if(bounded_int(line+3,0,10,&v)){s->n=v;snprintf(out,outsz,"ok n=%d\n",v);}else goto invalid;
        }else if(!strncmp(line,"/gap ",5)){
            if(bounded_int(line+5,0,2,&v)){s->gap=v;snprintf(out,outsz,"ok gap=%d\n",v);}else goto invalid;
        }else if(!strncmp(line,"/first ",7)){
            if(bounded_int(line+7,0,1,&v)){s->first=v;snprintf(out,outsz,"ok first=%d\n",v);}else goto invalid;
        }else if(!strncmp(line,"/greedy ",8)){
            if(bounded_int(line+8,0,1,&v)){s->greedy=v;snprintf(out,outsz,"ok greedy=%d\n",v);}else goto invalid;
        }else if(!strcmp(line,"/reset")){
            *s=initial(src);snprintf(out,outsz,"ok reset\n");
        }else if(!strcmp(line,"/help")){
            snprintf(out,outsz,"USB commands: /n 0-10 | /gap 0-2 | /first 0-1 | /greedy 0-1 | /reset | /net | /bench 1-100 | /wifi 0|1 | /ble 0|1\nWireless preview is disabled by default.\n");
        }else if(!strcmp(line,"/net")){
            char h[160],bd[160];heap_line(h,sizeof h);ble_diag(bd,sizeof bd);
            snprintf(out,outsz,"wifi=%s clients=%d %s | ble=%s connected=%d %s | %s | heads_in_ram=%d\n",wifi_on()?"on":"off",wifi_clients(),wifi_diag(),ble_on()?"on":"off",ble_connected(),bd,h,ram_bytes);
        }else if(!strcmp(line,"/bench") || !strncmp(line,"/bench ",7)){
            int cnt=50;if(line[6] && !bounded_int(line+7,1,100,&cnt))goto invalid;
            uint32_t br=777;long long sum=0;
            for(int k=0;k<cnt;k++){
                int64_t start=esp_timer_get_time();
                lm12_forward(k&1?"今日は寒いね":"つかれた",rl,il);
                (void)lm12_sample(rl,.7f,20,&br);sum+=esp_timer_get_time()-start;
            }
            snprintf(out,outsz,"bench n=%d avg=%lld us\n",cnt,sum/cnt);
        }else if(!strncmp(line,"/wifi ",6)||!strncmp(line,"/ble ",5)){
            int isw=line[1]=='w';if(!bounded_int(line+(isw?6:5),0,1,&v))goto invalid;
            /* Network stop may wait for a handler that uses the same inference mutex. */
            xSemaphoreGive(mu);
            if(isw)wifi_set(v);else ble_set(v);
            snprintf(out,outsz,"%s=%s\n",isw?"wifi":"ble", (isw?wifi_on():ble_on())?"on":"off");
            return 1;
        }else snprintf(out,outsz,"unknown command (try /help)\n");
        goto done;
invalid: snprintf(out,outsz,"invalid argument\n");goto done;
    }
    {
        char reply[1024];int64_t start=esp_timer_get_time();
        int nf=lm12_forward(line,rl,il),low=lm12_low_info(line);
        int it=low?-1:lm12_argmax(il,lm12_nint());
        int r=low?lm12_sample_fallback(rl,s->greedy?0.f:.7f,&s->rng):lm12_sample(rl,s->greedy?0.f:.7f,20,&s->rng);
        lm12_tone(lm12_rep_text(r),s->n,s->gap,s->first,reply,sizeof reply);s->first=0;
        if(src==NAGI_SRC_USB)snprintf(out,outsz,"%s\n(intent=%s reply#%d%s%s feats=%d %lld us)\n",reply,low?"unknown":lm12_intent_name(it),r,lm12_is_fallback(r)?" fallback":"",low?" lowinfo":"",nf,(long long)(esp_timer_get_time()-start));
        else snprintf(out,outsz,"%s\n",reply);
        memset(reply,0,sizeof reply);
    }
done:
    memset(line,0,sizeof line);
    xSemaphoreGive(mu);return 1;
}
