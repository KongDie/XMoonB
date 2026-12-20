// Pair with example/box.py in the full kit, or the Block host in the Game API guide.
#include <nxe/game.h>
#include <stddef.h>
#include <stdlib.h>
typedef struct State { const NXGameV1* api; const NXContext* c; } State;
static int NX_CALL start(const NXContext* c,void** out) {
    if(!c || c->abi!=NX_ABI || c->size<sizeof(NXContext) || !out) return 0;
    State* s=(State*)calloc(1,sizeof(State));
    if(!s) return 0;
    *out=s;s->c=c;
    s->api=(const NXGameV1*)c->find(c->self,NX_GAME,1,sizeof(NXGameV1));
    return s->api!=NULL;
}
static int NX_CALL ready(void* state){
    State* s=state;
    const NXGameV1* api=s->api;
    NXGameId key=0;
    NXGameValue input={0},output={0};
    input.kind=NXG_INT;
    input.data.integer=41;
    if(api->find(api->self,"box",&key)!=NXG_OK) return 0;
    if(api->access(api->self,key,NXG_GET,"level",NULL,0,NXG_INT,&output)!=NXG_OK || output.data.integer!=1) return 0;
    if(api->access(api->self,key,NXG_SET,"level",&input,1,NXG_VOID,&output)!=NXG_OK) return 0;
    if(api->access(api->self,key,NXG_CALL,"advance",NULL,0,NXG_INT,&output)!=NXG_OK || output.data.integer!=42) return 0;
    s->c->log(s->c->self,"level=42");
    return 1;
}
static void NX_CALL stop(void* state) {free(state);}
NX_EXPORT const NXModule* NX_CALL nxe_query_v2(void){
    static const NXModule mod={NX_ABI,sizeof(NXModule),"change.box","Box mod","1.0.0","",start,ready,NULL,NULL,NULL,stop};
    return &mod;
}
