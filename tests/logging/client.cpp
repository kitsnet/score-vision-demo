// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "score/mw/log/logging.h"

int main()
{
    score::mw::log::LogInfo("TEST") << "Logging build verification";
    return 0;
}
