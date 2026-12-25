// Start of the display: opens the window, limits what QML can reach, loads Main.qml.
// Everything visible is QML (display/qml). The state comes from the service.
#include "fonts.h"
#include "frame_stats.h"
#include "host.h"
#include "options.h"
#include "screenshots.h"
#include "stop_signals.h"

#include <QElapsedTimer>
#include <QGuiApplication>
#include <QLoggingCategory>
#include <QQmlApplicationEngine>
#include <QQuickWindow>
#include <QStandardPaths>

using namespace Qt::StringLiterals;

namespace {

Q_LOGGING_CATEGORY(start, "frame.start")

// systemd starts the display again after this. The cause is in the journal.
constexpr int exitCannotStart = 1;

} // namespace

int main(int argc, char *argv[])
{
    QElapsedTimer sinceStart;
    sinceStart.start();

    QGuiApplication application(argc, argv);
    QGuiApplication::setApplicationName(u"aludra-display"_s);
    // After the application: it loads the platform plugin, whose own handlers these replace.
    new frame::StopSignals(&application);

    const frame::Options options = frame::Options::fromEnvironment(
        QProcessEnvironment::systemEnvironment(), QCoreApplication::applicationDirPath());
    frame::prepareApplication();
    frame::logOptions(options);
    frame::loadFonts(options.fontDirectory);

    QQmlApplicationEngine engine;
    frame::prepareEngine(engine, options);
    engine.setInitialProperties({
        {u"service"_s, options.service.toString()},
        {u"windowedWidth"_s, options.windowSize.width()},
        {u"windowedHeight"_s, options.windowSize.height()},
        {u"startTurn"_s, options.startTurn},
        {u"startExpectedMs"_s, options.startExpectedMs},
        {u"abortsFile"_s, options.abortsFile},
    });
    engine.load(QUrl::fromLocalFile(options.qmlDirectory + "/app/Main.qml"_L1));

    auto *window = engine.rootObjects().isEmpty()
        ? nullptr : qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst());
    if (window == nullptr) {
        qCCritical(start) << "Main.qml did not load from" << options.qmlDirectory;
        return exitCannotStart;
    }
    new frame::FrameStats(window, sinceStart, options.stats);
    new frame::Screenshots(window, QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation));
    return QGuiApplication::exec();
}
