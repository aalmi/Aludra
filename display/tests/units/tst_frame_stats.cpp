// The figures of the measuring aid (src/frame_stats.cpp) that are worked out, not counted.
#include "frame_stats.h"

#include <QTest>

class FrameStatsTest : public QObject
{
    Q_OBJECT

private slots:
    void percentileOfNothingIsZero()
    {
        QCOMPARE(frame::percentileMs({}, 0.95), 0.0);
    }

    void percentileIsTheNearestRank()
    {
        QList<qint64> times;
        // 1 ms to 100 ms, shuffled.
        for (int step = 0; step < 100; ++step)
            times.append(qint64((step * 37) % 100 + 1) * 1000000);
        QCOMPARE(frame::percentileMs(times, 0.5), 50.0);
        QCOMPARE(frame::percentileMs(times, 0.95), 95.0);
        QCOMPARE(frame::percentileMs(times, 0.99), 99.0);
        QCOMPARE(frame::percentileMs(times, 1.0), 100.0);
        QCOMPARE(frame::percentileMs(times, 0.0), 1.0);
    }

    void oneLongFrameShowsOnlyAtTheTop()
    {
        QList<qint64> times(59, 16700000);
        times.append(75000000);
        QCOMPARE(frame::percentileMs(times, 0.95), 16.7);
        QCOMPARE(frame::percentileMs(times, 1.0), 75.0);
    }

    void steadyFramesDoNotStutter()
    {
        QCOMPARE(frame::stutters({}), 0);
        QCOMPARE(frame::stutters(QList<qint64>(60, 16700000)), 0);
    }

    void steppedMovementDoesNotStutterAMissedStepDoes()
    {
        // 20 steps per second: 50 ms between frames is the pace, not a stutter.
        QList<qint64> times(99, 50000000);
        QCOMPARE(frame::stutters(times), 0);
        times.append(120000000);
        QCOMPARE(frame::stutters(times), 1);
    }

    void atSixtyFramesTwoMissedRoundsStutter()
    {
        QList<qint64> times(58, 16700000);
        times.append(25000000);
        times.append(50000000);
        QCOMPARE(frame::stutters(times), 1);
    }
};

int runFrameStatsTests(int argc, char *argv[])
{
    FrameStatsTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_frame_stats.moc"
