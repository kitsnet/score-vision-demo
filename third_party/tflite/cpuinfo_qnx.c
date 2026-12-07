// SPDX-License-Identifier: Apache-2.0
#include <pthread.h>
#include <sys/syspage.h>
#include <stdlib.h>

#include "arm/api.h"
#include "cpuinfo.h"
#include "cpuinfo/internal-api.h"

struct cpuinfo_arm_isa cpuinfo_isa;

static pthread_once_t init_guard = PTHREAD_ONCE_INIT;
static struct cpuinfo_uarch_info uarch;

static void initialize_from_syspage(void)
{
    const unsigned count = _syspage_ptr->num_cpu;
    const unsigned entry_size = SYSPAGE_ELEMENT_SIZE(cpuinfo);
    if (count == 0 || entry_size < sizeof(struct cpuinfo_entry) || count > SYSPAGE_ENTRY_SIZE(cpuinfo) / entry_size)
        return;

    // XNNPACK's AArch64 kernels require SIMD. Check all CPUs on which its threads can run.
    bool cortex_a76 = true;
    for (unsigned index = 0; index < count; ++index)
    {
        const struct cpuinfo_entry* entry = SYSPAGE_ARRAY_IDX(cpuinfo, index);
        if (!(entry->flags & AARCH64_CPU_FLAG_SIMD))
            return;
        // Arm implementer 0x41 and Cortex-A76 part 0xd0b. Ignore revision and variant.
        cortex_a76 &= (entry->cpu & 0xff00fff0u) == 0x4100d0b0u;
    }

    struct cpuinfo_core* cores = calloc(count, sizeof(*cores));
    if (cores == NULL)
        return;

    for (unsigned index = 0; index < count; ++index)
    {
        const struct cpuinfo_entry* entry = SYSPAGE_ARRAY_IDX(cpuinfo, index);
        struct cpuinfo_core* core = &cores[index];
        core->core_id = index;
        core->processor_start = index;
        core->processor_count = 1;
        core->midr = entry->cpu;
        core->frequency = (uint64_t)entry->speed * 1000000;
        cpuinfo_arm_decode_vendor_uarch(core->midr, &core->vendor, &core->uarch);
    }

    // Like upstream cpuinfo's MIDR-based ARM detection, use the identified
    // implementation for extensions beyond the flags provided by the OS.
    // These optional kernels are enabled only on the tested homogeneous A76.
    cpuinfo_isa.fp16arith = cortex_a76;
    cpuinfo_isa.dot = cortex_a76;
    uarch.uarch = cortex_a76 ? cpuinfo_uarch_cortex_a76 : cpuinfo_uarch_unknown;
    uarch.midr = cortex_a76 ? cores[0].midr : 0;
    uarch.core_count = count;
    uarch.processor_count = count;
    cpuinfo_uarchs = &uarch;
    cpuinfo_uarchs_count = 1;
    cpuinfo_cores = cores;
    cpuinfo_cores_count = count;
    cpuinfo_is_initialized = true;
}

bool cpuinfo_initialize(void)
{
    pthread_once(&init_guard, initialize_from_syspage);
    return cpuinfo_is_initialized;
}

void cpuinfo_deinitialize(void) {}
