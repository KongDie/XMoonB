#ifndef NXE_PUBLIC_GAME_HOST
#define NXE_PUBLIC_GAME_HOST
#include "host.h"
#include "game.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Host only. One callback per registered member. Remove a node before its
   native owner dies. Never pass these bindings to a mod. */
typedef int (NX_CALL *NXGameBinding)(void*,uint32_t op,const NXGameValue* args,
                                      uint32_t count,NXGameValue* out);
typedef struct NXGameBindingsV1 {
    void* self;
    int (NX_CALL *add)(void*,NXGameId parent,const char* name,const char* type,NXGameId* out);
    int (NX_CALL *bind)(void*,NXGameId,const NXGameMember*,NXGameBinding,void*);
    int (NX_CALL *remove)(void*,NXGameId);
    int (NX_CALL *reset)(void*);
} NXGameBindingsV1;
/* Register the game service before start. The returned table is borrowed until
   nx_host_v2_destroy. Call reset when leaving a scene. */
NX_HOST_API const NXGameBindingsV1* NX_CALL nx_host_v2_game(NXHost*);
#ifdef __cplusplus
}
#endif
#endif
