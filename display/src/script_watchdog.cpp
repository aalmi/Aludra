#include "script_watchdog.h"

#include <QAbstractEventDispatcher>
#include <QCoreApplication>
#include <QLoggingCategory>
#include <QQmlContext>
#include <QQmlEngine>

#include <pthread.h>

#include <algorithm>
#include <chrono>

using namespace Qt::StringLiterals;

namespace frame {

namespace {

Q_LOGGING_CATEGORY(watchdog, "frame.watchdog")

// How often the thread looks at the event loop. A blocked delivery that computes without a break
// is noticed between `limitMs` and `limitMs` plus twice this. Looking costs the thread one wake-up
// a second, and the window's thread one probe a second while it has something to do anyway.
constexpr std::chrono::milliseconds lookInterval{1000};

// The QML file an object was declared in, or of the nearest parent that was. A file under
// `blocks` (not empty: a directory ending in "/") is passed over for the file of whoever uses
// that building block. It is named only if nobody outside does.
QString declaredIn(QObject *object, const QString &blocks)
{
    QString block;
    for (QObject *found = object; found != nullptr; found = found->parent()) {
        const QQmlContext *context = qmlContext(found);
        if (context == nullptr)
            continue;
        const QString file = context->baseUrl().toString();
        if (blocks.isEmpty() || !file.startsWith(blocks))
            return file;
        if (block.isEmpty())
            block = file;
    }
    return block;
}

} // namespace

ScriptWatchdog::ScriptWatchdog(QObject *parent) : QObject(parent) {}

ScriptWatchdog::~ScriptWatchdog()
{
    stop();
}

void ScriptWatchdog::setLimitMs(int limitMs)
{
    if (limitMs == m_limitMs.load() || limitMs <= 0)
        return;
    m_limitMs.store(limitMs);
    emit limitMsChanged();
}

void ScriptWatchdog::setBuildingBlocks(const QUrl &directory)
{
    QString blocks = directory.toString();
    if (!blocks.isEmpty() && !blocks.endsWith(u'/'))
        blocks += u'/';
    if (blocks == m_buildingBlocks)
        return;
    m_buildingBlocks = blocks;
    emit buildingBlocksChanged();
}

void ScriptWatchdog::setFrameFiles(const QUrl &directory)
{
    if (directory.toString() == m_frameFiles)
        return;
    m_frameFiles = directory.toString();
    suspectNamed();
    emit frameFilesChanged();
}

void ScriptWatchdog::setCreating(const QString &file)
{
    if (file == m_creating)
        return;
    m_creating = file;
    suspectNamed();
    emit creatingChanged();
}

void ScriptWatchdog::setRecordFile(const QString &path)
{
    if (path == m_recordFile)
        return;
    m_recordFile = path;
    m_record.setPath(path);
    emit recordFileChanged();
}

QString ScriptWatchdog::fileOf(QObject *object) const
{
    return declaredIn(object, m_buildingBlocks);
}

void ScriptWatchdog::runAs(const QString &file, const QJSValue &work)
{
    const QString outer = m_workingFor;
    m_workingFor = file;
    suspectNamed();
    QJSValue(work).call();
    // Aborted: only the work was at fault. Lifted here, the frame's code that called it goes on
    // (the next part handed the same data, the rest of the state taken over).
    if (m_interrupting.load())
        resume();
    m_workingFor = outer;
    suspectNamed();
}

// Whose JavaScript runs now, as far as the window's thread can tell.
QString ScriptWatchdog::named() const
{
    if (!m_workingFor.isEmpty())
        return m_workingFor;
    const QString file = fileOf(m_receiver.data());
    const bool nobodys = file.isEmpty()
        || (!m_frameFiles.isEmpty() && file.startsWith(m_frameFiles));
    return nobodys && !m_creating.isEmpty() ? m_creating : file;
}

void ScriptWatchdog::suspectNamed()
{
    const QString file = named();
    const std::lock_guard locker(m_suspectMutex);
    m_suspect = file;
}

QVariantList ScriptWatchdog::recorded() const
{
    QVariantList found;
    const qint64 now = AbortRecord::nowMs();
    for (const Abort &abort : m_record.all())
        found.append(QVariantMap{{u"file"_s, abort.file}, {u"agoMs"_s, double(now - abort.atMs)}});
    return found;
}

void ScriptWatchdog::componentComplete()
{
    m_engine = qmlEngine(this);
    QAbstractEventDispatcher *dispatcher = QAbstractEventDispatcher::instance(thread());
    if (m_engine == nullptr || dispatcher == nullptr
        || pthread_getcpuclockid(pthread_self(), &m_windowClock) != 0) {
        qCWarning(watchdog) << "no engine, event loop or clock: nothing is watched";
        return;
    }
    // Direct: these come many times a second and mostly only read a flag. They come from the
    // event loop itself, never from inside a delivery: the aborted JavaScript has returned by
    // then, and JavaScript may run again.
    const auto resumeIfAborted = [this] {
        if (m_interrupting.load())
            resume();
    };
    connect(dispatcher, &QAbstractEventDispatcher::awake, this, resumeIfAborted,
            Qt::DirectConnection);
    connect(dispatcher, &QAbstractEventDispatcher::aboutToBlock, this, resumeIfAborted,
            Qt::DirectConnection);
    QCoreApplication::instance()->installEventFilter(this);
    m_thread = std::thread([this] { watch(); });
}

bool ScriptWatchdog::eventFilter(QObject *receiver, QEvent *event)
{
    // The probes are no work of the display: an idle display is left to rest.
    if (receiver != this) {
        m_handled.store(true, std::memory_order_relaxed);
        // After an abort the receiver of the blocking delivery is kept: the rest of that pass of
        // the event loop (other timers) is no suspect. A guarded pointer is made only for
        // another object: most events go to the same few.
        if (!m_interrupting.load() && (receiver != m_lastReceiver || m_receiver.isNull())) {
            m_lastReceiver = receiver;
            m_receiver = receiver;
            if (m_workingFor.isEmpty())
                suspectNamed();
        }
    }
    return QObject::eventFilter(receiver, event);
}

// How long the window's thread has computed so far, in milliseconds, at least 1.
qint64 ScriptWatchdog::windowMs() const
{
    timespec used{};
    clock_gettime(m_windowClock, &used);
    return std::max<qint64>(1, qint64(used.tv_sec) * 1000 + used.tv_nsec / 1000000);
}

void ScriptWatchdog::watch()
{
    std::unique_lock locker(m_mutex);
    while (!m_stopped) {
        m_stopping.wait_for(locker, lookInterval);
        if (m_stopped || m_interrupting.load())
            continue; // aborted already: waits for the window's thread to take up its work
        const qint64 sentAt = m_probeSentAt.load();
        if (sentAt == 0) {
            if (!m_handled.exchange(false))
                continue;
            const quint64 probe = m_probe.load() + 1;
            m_probe.store(probe);
            m_probeSentAt.store(windowMs());
            QMetaObject::invokeMethod(this, [this, probe] { answer(probe); }, Qt::QueuedConnection);
            continue;
        }
        if (windowMs() - sentAt <= m_limitMs.load())
            continue;
        // First of all: the display may not survive the abort.
        {
            const std::lock_guard suspectLocker(m_suspectMutex);
            m_aborted = m_suspect;
        }
        if (!m_aborted.isEmpty())
            m_record.add(m_aborted);
        // The delivery ended while that was written: what runs now is no loop. The entry stays,
        // that delivery did compute for over the limit.
        if (m_probeSentAt.load() != sentAt)
            continue;
        // In this order: the window's thread lifts the abort only after it sees the flag.
        m_engine->setInterrupted(true);
        m_interrupting.store(true);
    }
}

void ScriptWatchdog::answer(quint64 probe)
{
    // An older probe that was given up when an abort was lifted does not count for a newer one.
    if (probe == m_probe.load())
        m_probeSentAt.store(0);
    if (m_interrupting.load())
        resume();
}

void ScriptWatchdog::resume()
{
    m_engine->setInterrupted(false);
    m_probeSentAt.store(0);
    const QString file = m_aborted;
    m_workingFor.clear();
    m_interrupting.store(false);
    qCWarning(watchdog).noquote() << "one delivery of the event loop computed for over"
                                  << m_limitMs.load()
                                  << "ms: JavaScript aborted in"
                                  << (file.isEmpty() ? u"an unknown file"_s : file);
    // Queued: the signal reaches QML from the event loop, not from inside a delivery.
    QMetaObject::invokeMethod(this, [this, file] { emit interrupted(file); },
                              Qt::QueuedConnection);
}

void ScriptWatchdog::stop()
{
    if (!m_thread.joinable())
        return;
    QCoreApplication::instance()->removeEventFilter(this);
    {
        const std::lock_guard locker(m_mutex);
        m_stopped = true;
    }
    m_stopping.notify_all();
    m_thread.join();
    // Gone in the middle of an abort: the engine is not left aborting everything.
    if (m_interrupting.load())
        m_engine->setInterrupted(false);
}

} // namespace frame
