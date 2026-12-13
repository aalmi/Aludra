// Ends the display in order on SIGTERM (systemctl stop) and SIGINT (Ctrl-C), with exit status 0.
#pragma once

#include <QObject>

class QSocketNotifier;

namespace frame {

// Turns SIGTERM and SIGINT into a quit of the event loop, so that the window, the engine and
// the platform plugin are taken down by their destructors and the program returns 0.
//
// Why it is needed: the eglfs platform plugin installs handlers of its own for both signals
// (QFbVtHandler) that restore the console keyboard and leave with _exit(1), and systemd then
// reports every stop as "status=1/FAILURE". These handlers replace them, so they must be
// installed after the QGuiApplication (which loads the platform plugin) has been created.
//
// The handler itself only writes one byte into a socket (async-signal-safe). The event loop
// reads it and quits. If the loop or the teardown does not finish within `stopLimitS` (a scene
// graph that hangs on the driver), an alarm ends the process with _exit(0) and a line on stderr.
class StopSignals : public QObject
{
    Q_OBJECT

public:
    static constexpr unsigned int stopLimitS = 5;

    explicit StopSignals(QObject *parent);

private:
    void quitOnce();

    QSocketNotifier *notifier = nullptr;
};

} // namespace frame
