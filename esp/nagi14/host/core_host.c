/* Offline CLI for the actual embedded model and policy (radio stubs). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nagi_core.h"
#include "lm12.h"
int main(int argc,char **argv){
    if(!nagi_core_init())return 2;
    if(argc==2 && strcmp(argv[1],"--dump-replies")==0){
        for(int i=0;i<lm12_nrep();i++)puts(lm12_rep_text(i));
        return 0;
    }
    static char line[4096],out[1400];
    while(fgets(line,sizeof line,stdin)){
        if(!strchr(line,'\n')&&!feof(stdin)){int c;while((c=getchar())!='\n'&&c!=EOF){}puts("invalid input");continue;}
        if(nagi_handle(line,out,sizeof out,NAGI_SRC_USB))fputs(out,stdout);
        memset(line,0,sizeof line);memset(out,0,sizeof out);
    }
    return 0;
}
