// What the watchdog aborted, in a file that outlives the display. An abort can crash Qt
// (script_watchdog.h), and the display that starts again would otherwise know nothing: the plugin
// at fault would be loaded again and crash it again, for ever. The watchdog therefore writes down
// whom it suspects before it aborts, and the next display counts that (PluginCatalog.qml).
// Nothing is written where nobody is known to be at fault (README.md, "Not caught" and "not
// counted"): such a loop can still crash one display after the other.
// The file lies in memory (/run): a restart of the device gives every plugin a new chance.
#pragma once

#include <QList>
#include <QMutex>
#include <QString>

namespace frame {

struct Abort
{
    // CLOCK_MONOTONIC, the same for every process since the device started.
    qint64 atMs = 0;
    // The address of the QML file, or of a directory ending in "/".
    QString file;
};

// Its functions may be called from any thread.
class AbortRecord
{
public:
    // An empty path (every check without a device): nothing is written, nothing is found.
    void setPath(const QString &path);

    void add(const QString &file);
    // Oldest first. A line that cannot be read is left out.
    QList<Abort> all() const;
    // Drops what lies in this directory (a local path without "/" at the end).
    void forget(const QString &directory);

    static qint64 nowMs();

private:
    QList<Abort> read() const;
    void write(const QList<Abort> &aborts) const;

    mutable QMutex m_mutex;
    QString m_path;
};

} // namespace frame
