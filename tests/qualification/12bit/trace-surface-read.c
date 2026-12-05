#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>

typedef uint32_t (*read_surface_fn)(const void *, uint32_t, uint32_t,
                                    uint32_t, uint32_t, void *);

static read_surface_fn original;
static pthread_once_t once = PTHREAD_ONCE_INIT;

static void resolve(void)
{
    void *library = dlopen("libnvrm_surface.so", RTLD_NOW | RTLD_NOLOAD);
    if (library)
        original = (read_surface_fn)dlsym(library, "NvRmSurfaceRead");
}

uint32_t NvRmSurfaceRead(const void *surface, uint32_t x, uint32_t y,
                         uint32_t width, uint32_t height, void *destination)
{
    pthread_once(&once, resolve);
    if (!original)
        abort();
    uint32_t result = original(surface, x, y, width, height, destination);
    Dl_info caller;
    void *address = __builtin_return_address(0);
    uintptr_t offset = dladdr(address, &caller)
        ? (uintptr_t)address - (uintptr_t)caller.dli_fbase : 0;
    uint32_t signature = 0;
    if (result == 0 && destination && width >= 64 && height > 0) {
        const unsigned char *bytes = destination;
        for (unsigned i = 0; i < 64; ++i)
            signature = signature * 31 + bytes[i];
    }
    fprintf(stderr, "SURFACE_READ %u %u %u %u result=%#x caller=%#" PRIxPTR
            " sample=%#x\n", x, y, width, height, result, offset, signature);
    return result;
}
