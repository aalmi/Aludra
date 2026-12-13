#include "stop_signals.h"

#include <QCoreApplication>
#include <QLoggingCategory>
#include <QSocketNotifier>

#include <cerrno>
#include <csignal>
#include <sys/socket.h>
#include <unistd.h>

namespace frame {

namespace {

Q_LOGGING_CATEGORY(stop, "frame.stop")

// [0] is written by the handler, [1] is read by the event loop. One pair per process.
int signalSockets[2] = {-1, -1};

void onStopSignal(int)
{
    // Only async-signal-safe calls here. A second signal while stopping changes nothing. errno is
    // given back: the code the signal interrupted may be about to read it.
    const int interruptedErrno = errno;
    const char byte = 1;
    [[maybe_unused]] const ssize_t written = ::write(signalSockets[0], &byte, 1);
    ::alarm(StopSignals::stopLimitS);
    errno = interruptedErrno;
}

void onStopTooLong(int)
{
    static const char message[] = "frame.stop: did not end in time, leaving without cleanup\n";
    [[maybe_unused]] const ssize_t written = ::write(STDERR_FILENO, message, sizeof message - 1);
    ::_exit(0);
}

void handle(int signal, void (*handler)(int))
{
    struct sigaction action = {};
    action.sa_handler = handler;
    sigemptyset(&action.sa_mask);
    action.sa_flags = SA_RESTART;
    if (::sigaction(signal, &action, nullptr) != 0)
        qCWarning(stop) << "cannot handle signal" << signal << "- a stop may end with a failure";
}

} // namespace

StopSignals::StopSignals(QObject *parent) : QObject(parent)
{
    if (::socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, signalSockets) != 0) {
        qCWarning(stop) << "no socket pair for signals, a stop may end with a failure";
        return;
    }
    notifier = new QSocketNotifier(signalSockets[1], QSocketNotifier::Read, this);
    connect(notifier, &QSocketNotifier::activated, this, &StopSignals::quitOnce);
    handle(SIGALRM, onStopTooLong);
    handle(SIGTERM, onStopSignal);
    handle(SIGINT, onStopSignal);
}

void StopSignals::quitOnce()
{
    char byte = 0;
    if (::read(signalSockets[1], &byte, 1) != 1)
        qCWarning(stop) << "signal socket read failed";
    notifier->setEnabled(false);
    qCInfo(stop) << "asked to stop, ending";
    QCoreApplication::quit();
}

} // namespace frame
