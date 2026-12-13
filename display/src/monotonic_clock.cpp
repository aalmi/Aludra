#include "monotonic_clock.h"

#include <QDeadlineTimer>

namespace frame {

MonotonicClock::MonotonicClock(QObject *parent) : QObject(parent)
{
    m_timer.start();
}

double MonotonicClock::elapsedMs() const
{
    return double(m_timer.nsecsElapsed()) / 1e6;
}

double MonotonicClock::sinceBootMs() const
{
    return double(QDeadlineTimer::current(Qt::PreciseTimer).deadlineNSecs()) / 1e6;
}

bool MonotonicClock::isMonotonic()
{
    return QElapsedTimer::isMonotonic();
}

} // namespace frame
