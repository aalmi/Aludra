// Start options of the display, read from ALUDRA_* environment variables (display/README.md).
#pragma once

#include <QProcessEnvironment>
#include <QSize>
#include <QString>
#include <QStringList>
#include <QUrl>

namespace frame {

struct Options
{
    // Address of the service. The only address the QML side may talk to.
    QUrl service;
    // Directory with Main.qml and the module `Frame`.
    QString qmlDirectory;
    // Directory with the font files (*.ttf).
    QString fontDirectory;
    // Directories plugins may be loaded from.
    QStringList pluginDirectories;
    // File with the token that names the display to the service.
    QString tokenFile;
    // File the watchdog writes its aborts into, for the display after a crash. Empty: none.
    QString abortsFile;
    // Window size for checks without a display. Empty means full screen.
    QSize windowSize;
    // Turn of the logo that stood on the screen before the start (0, 90, 180 or 270), which the
    // picture keeps until the service has answered.
    int startTurn = 0;
    // How long a start of the device takes until the first photo, as the last starts took. The
    // bar of the start logo fills against it (ALUDRA_START_EXPECTED_MS).
    int startExpectedMs = 20000;
    // Whether the measuring aid logs frame statistics.
    bool stats = false;
    // What is wrong with the environment, one sentence each. Empty when everything is usable.
    QStringList problems;

    static Options fromEnvironment(const QProcessEnvironment &environment,
                                   const QString &programDirectory);
};

} // namespace frame
