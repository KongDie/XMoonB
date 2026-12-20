#ifndef NX_DEMO_ORCHARD_H
#define NX_DEMO_ORCHARD_H
#include <nxe/abi.h>
/* Owned by the demo game. Only the game decides how to apply changes. */
#define ORCHARD_SERVICE "orchard.catalog"
#define ORCHARD_REWARD "orchard.reward"
/* During the callback only. Edit coins, leave fruit intact. */
typedef struct OrchardRewardV1 {
    char fruit[33];
    int32_t coins;
} OrchardRewardV1;
typedef struct OrchardV1 {
    void* self;
    int (NX_CALL *price)(void*,const char* fruit);
    int (NX_CALL *set_price)(void*,const char* fruit,int coins);
    int (NX_CALL *add)(void*,const char* fruit,int coins);
    int (NX_CALL *remove_added)(void*,const char* fruit);
} OrchardV1;
#endif
