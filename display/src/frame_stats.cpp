#include "frame_stats.h"

#include <QLoggingCategory>
#include <QQuickWindow>

#include <algorithm>
#include <cmath>
#include <ctime>
#include <utility>

namespace frame {

namespace {

Q_LOGGING_CATEGORY(stats, "frame.stats")

constexpr int reportIntervalMs = 5000;
constexpr qint64 nsPerMs = 1000000;
// A longer gap between two frames means the display rested. It is not a frame time. Above the
// 100 ms between the steps of the slowest stepped movement (Pace with `stepMs`).
constexpr qint64 idleGapNs = 250 * nsPerMs;
// A frame that misses the 60 Hz rhythm by more than a few milliseconds.
constexpr qint64 slowFrameNs = 20 * nsPerMs;
// A frame that took the time of two frames at 60 Hz or more.
constexpr qint64 missedFrameNs = 33 * nsPerMs;
// Work on a frame that no longer fits one round of a 60 Hz screen.
constexpr qint64 heavyWorkNs = 16 * nsPerMs;
// Room for the frame times of one period at 60 frames per second, with some to spare.
constexpr int expectedFrames = 400;

// Processor time the calling thread has used so far. Waiting (for the graphics, for the screen)
// does not count.
qint64 threadCpuNs()
{
    timespec now{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &now);
    return qint64(now.tv_sec) * 1000 * nsPerMs + now.tv_nsec;
}

double toMs(qint64 ns)
{
    return double(ns) / nsPerMs;
}

double averageMs(const QList<qint64> &timesNs)
{
    if (timesNs.isEmpty())
        return 0.0;
    qint64 total = 0;
    for (const qint64 time : timesNs)
        total += time;
    return toMs(total) / double(timesNs.size());
}

} // namespace

double percentileMs(QList<qint64> framesNs, double share)
{
    if (framesNs.isEmpty())
        return 0.0;
    const auto count = framesNs.size();
    const auto rank = std::clamp<qsizetype>(qsizetype(std::ceil(share * double(count))), 1, count);
    const auto at = framesNs.begin() + (rank - 1);
    std::nth_element(framesNs.begin(), at, framesNs.end());
    return toMs(*at);
}

int stutters(const QList<qint64> &gapsNs)
{
    const double limitMs = 2.0 * percentileMs(gapsNs, 0.5);
    return int(std::count_if(gapsNs.begin(), gapsNs.end(),
                             [limitMs](qint64 gap) { return toMs(gap) > limitMs; }));
}

FrameStats::FrameStats(QQuickWindow *window, const QElapsedTimer &sinceStart, bool periodic)
    : QObject(window), m_sinceStart(sinceStart), m_periodic(periodic)
{
    connect(window, &QQuickWindow::frameSwapped, this, &FrameStats::frameShown,
            Qt::DirectConnection);
    m_sinceReport.start();
    if (!periodic)
        return;
    connect(window, &QQuickWindow::beforeSynchronizing, this, &FrameStats::workBegins,
            Qt::DirectConnection);
    reserve(m_period);
    connect(&m_timer, &QTimer::timeout, this, &FrameStats::report);
    m_timer.start(reportIntervalMs);
}

void FrameStats::reserve(Period &period)
{
    period.gapsNs.reserve(expectedFrames);
    period.workNs.reserve(expectedFrames);
    period.waitNs.reserve(expectedFrames);
}

void FrameStats::workBegins()
{
    const QMutexLocker locker(&m_mutex);
    m_work.start();
    m_workCpuStartNs = threadCpuNs();
}

void FrameStats::frameShown()
{
    const QMutexLocker locker(&m_mutex);
    if (!m_firstFrameSeen) {
        m_firstFrameSeen = true;
        qCInfo(stats, "first frame %lld ms after the start", m_sinceStart.elapsed());
    }
    const qint64 gap = m_sinceLastFrame.isValid() ? m_sinceLastFrame.nsecsElapsed() : idleGapNs + 1;
    m_sinceLastFrame.start();
    ++m_period.frames;
    if (!m_periodic)
        return;
    if (m_workCpuStartNs >= 0) {
        const qint64 work = threadCpuNs() - m_workCpuStartNs;
        m_period.workNs.append(work);
        m_period.waitNs.append(qMax<qint64>(0, m_work.nsecsElapsed() - work));
        m_workCpuStartNs = -1;
    }
    if (gap <= idleGapNs)
        m_period.gapsNs.append(gap);
}

void FrameStats::report()
{
    Period period;
    {
        const QMutexLocker locker(&m_mutex);
        period = std::exchange(m_period, {});
        reserve(m_period);
    }
    const double seconds = qMax<qint64>(1, m_sinceReport.restart()) / 1000.0;
    const auto over = [](const QList<qint64> &times, qint64 limit) {
        return int(std::count_if(times.begin(), times.end(),
                                 [limit](qint64 time) { return time > limit; }));
    };
    qCInfo(stats,
           "fps=%.1f frames=%d seconds=%.1f avg_ms=%.1f max_ms=%.1f over_20ms=%d "
           "p50_ms=%.1f p95_ms=%.1f p99_ms=%.1f over_33ms=%d stutter=%d "
           "work_avg_ms=%.1f work_p95_ms=%.1f work_max_ms=%.1f work_over_16ms=%d wait_avg_ms=%.1f",
           period.frames / seconds, period.frames, seconds, averageMs(period.gapsNs),
           percentileMs(period.gapsNs, 1.0), over(period.gapsNs, slowFrameNs),
           percentileMs(period.gapsNs, 0.5), percentileMs(period.gapsNs, 0.95),
           percentileMs(period.gapsNs, 0.99), over(period.gapsNs, missedFrameNs),
           stutters(period.gapsNs), averageMs(period.workNs), percentileMs(period.workNs, 0.95),
           percentileMs(period.workNs, 1.0), over(period.workNs, heavyWorkNs),
           averageMs(period.waitNs));
}

} // namespace frame
