// C11 example. All state is created and released inside this library.
#include <nxe/abi.h>
#include <stdlib.h>
#include <string.h>
typedef struct Ping {const NXContext* host;} Ping;
static int NX_CALL start(const NXContext* host,void** state) {
    if(!host || !state || host->abi!=NX_ABI || host->size<sizeof(NXContext)) return 0;
    Ping* ping=(Ping*)malloc(sizeof *ping);
    if(!ping) return 0;
    ping->host=host;
    *state=ping;
    return host->command(host->self,"ping","check the public C API");
}
static int NX_CALL run(void* state,const char* command,const char* args) {
    (void)args;
    const NXContext* c=((Ping*)state)->host;
    if(strcmp(command,"ping")==0) c->log(c->self,"pong");
    return 1;
}
static void NX_CALL stop(void* state) {free(state);}
NX_EXPORT const NXModule* NX_CALL nxe_query_v2(void) {
    static const NXModule mod={NX_ABI,sizeof(NXModule),"community.ping","Ping","1.0.0","",
                              start,NULL,NULL,NULL,run,stop};
    return &mod;
}
