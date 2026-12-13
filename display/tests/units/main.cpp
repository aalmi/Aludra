// Runs the tests of the C++ parts that need no window (tests/units), one class after the other.
#include <QCoreApplication>

int runEventParserTests(int argc, char *argv[]);
int runEventStreamTests(int argc, char *argv[]);
int runFileGuardTests(int argc, char *argv[]);
int runFrameStatsTests(int argc, char *argv[]);
int runHttpTests(int argc, char *argv[]);
int runMonotonicClockTests(int argc, char *argv[]);
int runNetworkGuardTests(int argc, char *argv[]);
int runScreenPowerTests(int argc, char *argv[]);

int main(int argc, char *argv[])
{
    QCoreApplication application(argc, argv);
    int failed = 0;
    for (const auto run : {runEventParserTests, runEventStreamTests, runFileGuardTests,
                           runFrameStatsTests, runHttpTests, runMonotonicClockTests,
                           runNetworkGuardTests, runScreenPowerTests})
        failed += run(argc, argv);
    return failed == 0 ? 0 : 1;
}
