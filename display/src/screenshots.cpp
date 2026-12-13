#include "screenshots.h"

#include <QDir>
#include <QFile>
#include <QImage>
#include <QLoggingCategory>
#include <QQuickWindow>

#include <algorithm>

using namespace Qt::StringLiterals;

namespace frame {

namespace {

Q_LOGGING_CATEGORY(shots, "frame.shots")

constexpr int maxCount = 60;
constexpr int maxIntervalMs = 5000;

} // namespace

Screenshots::Screenshots(QQuickWindow *window, const QString &directory)
    : QObject(window), m_window(window), m_directory(directory)
{
    if (directory.isEmpty() || !QDir(directory).exists())
        return;
    m_watcher.addPath(directory);
    connect(&m_watcher, &QFileSystemWatcher::directoryChanged, this, &Screenshots::lookForRequest);
    connect(&m_timer, &QTimer::timeout, this, &Screenshots::capture);
}

void Screenshots::lookForRequest()
{
    QFile request(m_directory + "/capture"_L1);
    if (m_remaining > 0 || !request.open(QIODevice::ReadOnly))
        return;
    const QList<QByteArray> words = request.readAll().simplified().split(' ');
    request.remove();
    m_remaining = std::clamp(words.value(0).toInt(), 1, maxCount);
    m_taken = 0;
    m_timer.start(std::clamp(words.value(1).toInt(), 0, maxIntervalMs));
    capture();
}

void Screenshots::capture()
{
    const QString name = u"%1/shot-%2.png"_s.arg(m_directory).arg(++m_taken, 2, 10, QChar(u'0'));
    if (!m_window->grabWindow().save(name))
        qCWarning(shots).noquote() << "could not save" << name;
    if (--m_remaining > 0)
        return;
    m_timer.stop();
    qCInfo(shots) << m_taken << "pictures saved to" << m_directory;
}

} // namespace frame
