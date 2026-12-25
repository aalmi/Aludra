#include "abort_record.h"

#include <QDeadlineTimer>
#include <QFile>
#include <QLoggingCategory>
#include <QMutexLocker>
#include <QSaveFile>
#include <QUrl>

using namespace Qt::StringLiterals;

namespace frame {

namespace {

Q_LOGGING_CATEGORY(aborts, "frame.aborts")

// The newest ones are kept. Two of one plugin are enough to switch it off.
constexpr qsizetype maxCount = 40;
constexpr qint64 maxBytes = 256 * 1024;

} // namespace

qint64 AbortRecord::nowMs()
{
    return QDeadlineTimer::current().deadline();
}

void AbortRecord::setPath(const QString &path)
{
    const QMutexLocker locker(&m_mutex);
    m_path = path;
}

void AbortRecord::add(const QString &file)
{
    const QMutexLocker locker(&m_mutex);
    if (m_path.isEmpty())
        return;
    QList<Abort> kept = read();
    kept.append({nowMs(), file});
    write(kept.last(qMin(kept.size(), maxCount)));
}

QList<Abort> AbortRecord::all() const
{
    const QMutexLocker locker(&m_mutex);
    return read();
}

void AbortRecord::forget(const QString &directory)
{
    const QMutexLocker locker(&m_mutex);
    QList<Abort> kept = read();
    const auto within = [&](const Abort &abort) {
        return QUrl(abort.file).toLocalFile().startsWith(directory + u'/');
    };
    if (kept.removeIf(within) > 0)
        write(kept);
}

// One line each: the time, a blank, the address in its encoded form (no blank, no line end).
QList<Abort> AbortRecord::read() const
{
    QList<Abort> found;
    QFile file(m_path);
    if (m_path.isEmpty() || !file.open(QIODevice::ReadOnly))
        return found;
    const QList<QByteArray> lines = file.read(maxBytes).split('\n');
    for (const QByteArray &line : lines) {
        const qsizetype blank = line.indexOf(' ');
        bool number = false;
        const qint64 atMs = line.first(qMax(blank, 0)).toLongLong(&number);
        if (number && blank + 1 < line.size())
            found.append({atMs, QUrl::fromEncoded(line.sliced(blank + 1)).toString()});
    }
    return found;
}

void AbortRecord::write(const QList<Abort> &aborted) const
{
    QByteArray text;
    for (const Abort &abort : aborted)
        text += QByteArray::number(abort.atMs) + ' ' + QUrl(abort.file).toEncoded() + '\n';
    // All or nothing: the display may be about to crash.
    QSaveFile file(m_path);
    if (!file.open(QIODevice::WriteOnly) || file.write(text) != text.size() || !file.commit())
        qCWarning(aborts).noquote() << "cannot write" << m_path << file.errorString();
}

} // namespace frame
