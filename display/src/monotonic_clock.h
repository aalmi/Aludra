// A clock for durations on the QML side. JavaScript has only the time of day (`Date.now()`),
// which jumps when the clock is set by hand or by the network: a duration measured with it can
// come out negative or an hour long. This clock only goes forward.
#pragma once

#include <QElapsedTimer>
#include <QObject>
#include <QtQmlIntegration>

namespace frame {

// Read through `Device.elapsedMs()` (module Frame), not directly: plugins import Frame only.
class MonotonicClock : public QObject
{
    Q_OBJECT
    QML_ELEMENT
    QML_SINGLETON

public:
    explicit MonotonicClock(QObject *parent = nullptr);

    // Milliseconds since the clock was created. Never smaller than at the call before, and
    // unrelated to the time of day.
    Q_INVOKABLE double elapsedMs() const;

    // Milliseconds since the kernel started (CLOCK_MONOTONIC on Linux, the clock Python's
    // time.monotonic() reads): the bar of the start logo fills with it on both sides.
    Q_INVOKABLE double sinceBootMs() const;

    // True where the system has a monotonic clock (on Linux always).
    static bool isMonotonic();

private:
    QElapsedTimer m_timer;
};

} // namespace frame
