// Diagnostic aid: saves pictures of what the display shows, on request. The display runs without a
// window system, so nothing else can take a screenshot. A request is a file `capture` in the runtime
// directory of the display (only root and the display can write there). It may hold
// "<count> <interval in ms>". The pictures land next to it as shot-<n>.png.
#pragma once

#include <QFileSystemWatcher>
#include <QObject>
#include <QString>
#include <QTimer>

class QQuickWindow;

namespace frame {

class Screenshots : public QObject
{
    Q_OBJECT

public:
    // Watches `directory`. Without a directory the aid stays off.
    Screenshots(QQuickWindow *window, const QString &directory);

private:
    void lookForRequest();
    void capture();

    QQuickWindow *const m_window;
    const QString m_directory;
    QFileSystemWatcher m_watcher;
    QTimer m_timer;
    int m_remaining = 0;
    int m_taken = 0;
};

} // namespace frame
