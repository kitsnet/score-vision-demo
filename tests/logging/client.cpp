#include "score/mw/log/logging.h"

int main()
{
    score::mw::log::LogInfo("TEST") << "Logging build verification";
    return 0;
}
