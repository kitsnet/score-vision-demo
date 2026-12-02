// SPDX-License-Identifier: Apache-2.0
#include <secpol/secpol.h>
#include <unistd.h>

#include <cerrno>
#include <cstdio>
#include <cstring>

int main(int argc, char* argv[])
{
    uint32_t policy_id = SECPOL_POLICY_ID_NO_POLICY;
    if (secpol_get_policy_id(&policy_id) != 0 || (policy_id & SECPOL_POLICY_ID_IMMUTABLE) == 0)
    {
        std::fputs("VISION_BOOT no immutable kernel security policy is active\n", stderr);
        return 1;
    }
    if (argc == 1)
    {
        std::printf("VISION_BOOT immutable security policy active (id=%u)\n", policy_id);
        return 0;
    }
    if (argc < 3)
    {
        std::fputs("usage: policy_exec [type program [args...]]\n", stderr);
        return 2;
    }
    if (secpol_transition_type(nullptr, argv[1], SECPOL_TYPE_NAME) != 0)
    {
        std::fprintf(stderr, "VISION_BOOT transition to %s failed: %s\n", argv[1], std::strerror(errno));
        return 1;
    }
    // Preserve the PID that the startup script waits for and reports.
    execv(argv[2], &argv[2]);
    std::perror("VISION_BOOT execv");
    return 1;
}
