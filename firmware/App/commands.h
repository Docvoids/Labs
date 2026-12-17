#ifndef COMMANDS_H
#define COMMANDS_H
#include <stdint.h>
#include <string.h>
typedef enum  {
    CMD_NONE,CMD_HELP,CMD_STATUS,CMD_STATS,CMD_RESET,CMD_DUMP,CMD_S1,CMD_S2,CMD_S3,CMD_TASKS,CMD_QSTAT,CMD_NACK,CMD_UNKNOWN
}
Cmd;
typedef struct { char buf[24];uint8_t n,overflow; } Parser;
static inline Cmd parse_byte(Parser *p,int c) {
    if(c<0)return CMD_NONE;
    if(c=='\r'||c=='\n') {
        if(!p->n&&!p->overflow)return CMD_NONE;
        p->buf[p->n]=0;
        Cmd r=CMD_UNKNOWN;
        static const char *const names[]= {
            "","HELP","STATUS","STATS","RESET","DUMP","S1","S2","S3","TASKS","QSTAT","NACK"
        };
        if(!p->overflow)for(unsigned i=1;i<sizeof names/sizeof names[0];i++)if(!strcmp(p->buf,names[i]))r=(Cmd)i;
        p->n=p->overflow=0;
        return r;
    }
    if(p->n<sizeof p->buf-1)p->buf[p->n++]=(char)c;
    else p->overflow=1;
    return CMD_NONE;
}
#endif
