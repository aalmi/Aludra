// The clock for durations of the QML side (src/monotonic_clock.h).
#include "monotonic_clock.h"

#include <QTest>
#include <QThread>

#include <ctime>

using namespace Qt::StringLiterals;

class MonotonicClockTest : public QObject
{
    Q_OBJECT

private slots:
    void isMonotonicOnThisSystem()
    {
        QVERIFY(frame::MonotonicClock::isMonotonic());
    }

    void neverGoesBack()
    {
        const frame::MonotonicClock clock;
        double before = clock.elapsedMs();
        QVERIFY(before >= 0.0);
        for (int read = 0; read < 10000; ++read) {
            const double now = clock.elapsedMs();
            QVERIFY(now >= before);
            before = now;
        }
    }

    void countsMilliseconds()
    {
        const frame::MonotonicClock clock;
        const double start = clock.elapsedMs();
        QThread::msleep(50);
        const double passed = clock.elapsedMs() - start;
        QVERIFY2(passed >= 49.0 && passed < 1000.0, qPrintable(QString::number(passed)));
    }

    // The clock the start logo writes its bar with before the display runs (time.monotonic()
    // of Python, CLOCK_MONOTONIC): the time since the kernel started, as /proc/uptime has it.
    void sinceBootIsTheTimeSinceTheKernelStarted()
    {
        const frame::MonotonicClock clock;
        timespec now{};
        clock_gettime(CLOCK_MONOTONIC, &now);
        const double kernel = double(now.tv_sec) * 1000.0 + double(now.tv_nsec) / 1e6;
        const double read = clock.sinceBootMs();
        QVERIFY2(read >= kernel && read - kernel < 50.0,
                 qPrintable(u"%1 against %2"_s.arg(read).arg(kernel)));
    }
};

int runMonotonicClockTests(int argc, char *argv[])
{
    MonotonicClockTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_monotonic_clock.moc"
