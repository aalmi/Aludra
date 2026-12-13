// Measuring aid: counts the frames that really reached the screen and logs one line every
// five seconds. Without a change nothing is drawn, so a resting display reports fps=0.0.
//
// Two things are measured per frame. The gap between two frames shown: how smooth a movement
// looks. And the work on a frame: the processor time the render thread spends on it from the
// start of the synchronisation with the scene until the frame is shown (`beforeSynchronizing` to
// `frameSwapped`, the driver's work on the drawing included). The rest of that span is waiting
// (`wait`): for the graphics to finish and for the screen's next round. Those two cannot be told
// apart from here, so a GPU that does not keep up shows as long waits, not as work. The work of
// the GUI thread before the synchronisation (animations, bindings) is not in it.
#pragma once

#include <QElapsedTimer>
#include <QList>
#include <QMutex>
#include <QObject>
#include <QTimer>

class QQuickWindow;

namespace frame {

// The time below which `share` (0..1) of the given frame times lie, in ms (nearest rank).
// 0 without any.
double percentileMs(QList<qint64> framesNs, double share);

// The gaps that took more than twice the usual gap (the median) of their period: a movement
// that stepped at its own pace (20 steps per second, say) does not count, a missed step does.
int stutters(const QList<qint64> &gapsNs);

class FrameStats : public QObject
{
    Q_OBJECT

public:
    // `sinceStart` runs since the program started. The first frame is logged against it.
    FrameStats(QQuickWindow *window, const QElapsedTimer &sinceStart, bool periodic);

private:
    // Kept only while lines are logged.
    struct Period
    {
        int frames = 0;
        QList<qint64> gapsNs;
        QList<qint64> workNs;
        QList<qint64> waitNs;
    };

    static void reserve(Period &period);
    // These two run in the render thread.
    void workBegins();
    void frameShown();
    void report();

    const QElapsedTimer m_sinceStart;
    const bool m_periodic;
    QMutex m_mutex;
    Period m_period;
    QElapsedTimer m_sinceLastFrame;
    QElapsedTimer m_work;
    // Processor time of the render thread when the frame on its way began. -1: none on its way.
    qint64 m_workCpuStartNs = -1;
    QElapsedTimer m_sinceReport;
    bool m_firstFrameSeen = false;
    QTimer m_timer;
};

} // namespace frame
