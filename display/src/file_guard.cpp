#include "file_guard.h"

#include <QDir>
#include <QFileInfo>
#include <QLoggingCategory>
#include <QUrl>

using namespace Qt::StringLiterals;

namespace frame {

namespace {

Q_LOGGING_CATEGORY(files, "frame.files")

// Resolves links where the file exists, so that a link out of a plugin directory does not help.
QString resolved(const QString &path)
{
    const QString canonical = QFileInfo(path).canonicalFilePath();
    return canonical.isEmpty() ? QDir::cleanPath(path) : canonical;
}

QStringList rootsOf(const QStringList &directories)
{
    QStringList roots;
    for (const QString &directory : directories)
        roots += resolved(directory) + u'/';
    return roots;
}

bool inside(const QString &path, const QStringList &roots)
{
    const QString target = resolved(path);
    for (const QString &root : roots) {
        if (target.startsWith(root) || target + u'/' == root)
            return true;
    }
    return false;
}

} // namespace

FileGuard::FileGuard(const QStringList &allowedDirectories, const QStringList &pluginDirectories)
    : m_roots(rootsOf(allowedDirectories + pluginDirectories)),
      m_pluginRoots(rootsOf(pluginDirectories))
{
}

bool FileGuard::allows(const QString &path) const
{
    return inside(path, m_roots);
}

QUrl FileGuard::intercept(const QUrl &url, DataType type)
{
    if (!url.isLocalFile())
        return url;
    const QString path = url.toLocalFile();
    // The engine looks for modules in many places that do not exist. There is nothing to refuse.
    if (!QFileInfo::exists(path))
        return url;
    if (!allows(path))
        return refuse(url, "outside the program and plugin directories:");
    if (type == QmldirFile && inside(path, m_pluginRoots))
        return refuse(url, "a plugin directory is no QML module:");
    return url;
}

QUrl FileGuard::refuse(const QUrl &url, const char *reason)
{
    {
        const QMutexLocker locker(&m_mutex);
        if (!m_reported.contains(url.path())) {
            m_reported.insert(url.path());
            qCWarning(files) << "refused:" << reason << url;
        }
    }
    // The network guard refuses this scheme, so the load fails with an error instead of silently.
    QUrl nowhere;
    nowhere.setScheme(u"blocked"_s);
    nowhere.setPath(url.path());
    return nowhere;
}

} // namespace frame
