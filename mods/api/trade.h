#ifndef EXAMPLE_TRADE_H
#define EXAMPLE_TRADE_H
#include <nxe/abi.h>
/* Published by the orchard.trade mod, not by the game or NXE Core. */
typedef struct TradeV1 {
    const void* self;
    int (NX_CALL *rate)(const void*);
} TradeV1;
#endif
