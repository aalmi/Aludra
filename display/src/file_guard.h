// Local files for the QML side: only the program's own QML, Qt's modules and the plugin
// directories can be loaded. Anything else (a plugin naming /etc/..., a path leading out of the
// plugin directories through ".." or a link) is turned into an address that cannot be loaded.
// The guard does not know which plugin asks: one plugin can load files of another one. That is
// no secret (every plugin directory is readable for everyone on the device) and the reason why a
// display part is trusted code (docs/architecture.md).
// A plugin directory cannot be a QML module: a `qmldir` there is refused, because its `plugin`
// line would make the engine load a native library from the plugin's files. (The QML modules of
// Qt and of the program may have one.)
// What the guard does not see: what Qt's own modules read and write in native code (an image
// saved with grabToImage, for example). The guard narrows what QML reaches by address. It is no
// boundary against a display part that means harm (docs/architecture.md).
#pragma once

#include <QMutex>
#include <QQmlAbstractUrlInterceptor>
#include <QSet>
#include <QStringList>

namespace frame {

class FileGuard : public QQmlAbstractUrlInterceptor
{
public:
    // `pluginDirectories` are allowed as well, but hold no `qmldir`.
    explicit FileGuard(const QStringList &allowedDirectories,
                       const QStringList &pluginDirectories = {});

    QUrl intercept(const QUrl &url, DataType type) override;

    // True if `path` lies inside one of the allowed directories (after resolving links and "..").
    bool allows(const QString &path) const;

private:
    QUrl refuse(const QUrl &url, const char *reason);

    QStringList m_roots;
    QStringList m_pluginRoots;
    // Called from the threads that load QML and pictures.
    QMutex m_mutex;
    QSet<QString> m_reported;
};

} // namespace frame
