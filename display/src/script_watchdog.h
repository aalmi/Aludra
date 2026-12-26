// Guard against JavaScript that blocks the display: a loop in a display part would freeze the
// picture until the service restarts the whole display, and the restarted display would load the
// same part again. A thread of its own watches the event loop of the window: once a second, if
// the window's thread has handled anything since the last look, it posts a probe into the event
// loop. A probe that is not answered while the window's thread computed for `limitMs` means the
// loop has been stuck in one delivery that long. The thread then aborts the JavaScript that is
// running (QJSEngine::setInterrupted) and the watchdog says which QML file it belongs to.
//
// Why a probe and not the signals of the event dispatcher (awake, aboutToBlock): in a loop that
// waits (exec), they come before and after the polling, not around the deliveries, so a timer of a
// plugin runs while the dispatcher counts as idle. A posted event is only handled between two
// deliveries, whichever dispatcher runs the loop. An idle display posts nothing: the probe goes out
// only after something was handled, so a resting display wakes up for nobody.
//
// What counts is the processor time of the window's thread, not the time of day: on a crowded
// machine harmless code takes many seconds until its turn comes, and an abort is nothing harmless.
// A binding or a typed function that is aborted returns whatever lay in memory, and Qt goes on with
// it: at best "Unable to assign", at worst a crash (Qt 6.8.2, QV4::coerce). So the file at fault is
// written down before the abort (abort_record.h), for the display that starts after a crash.
//
// Qt aborts silently (no error, no file), so the file is found another way: the frame may run
// work on behalf of a plugin through runAs (the data of a plugin handed to its card). Otherwise it
// is the QML file of the object whose event was being handled (a Timer of a plugin, a touch). An
// application-wide event filter notes that object before every delivery. An object inside one of
// the frame's building blocks (the timer in `Pace`) stands for whoever uses the block: the file
// named is that of the nearest parent declared outside `buildingBlocks`. A loop started from the
// frame's own code is aborted all the same, but is named after the frame's file, and so is no
// plugin's fault.
//
// The abort is lifted where the event loop itself takes over again (awake, aboutToBlock: never
// inside a delivery, unlike the event filter) or when the probe is answered, whichever comes
// first. What the same pass of the loop still delivers after the blocking handler (another timer
// due at that moment, the answer to a request) is aborted with it. The frame's own requests cope
// with that: an answer whose handler was aborted is handed on at the next state sync
// (qml/app/Http.js, deliverLost), and the timers of its reports come again until their work is
// done (qml/app/ServiceActions.qml).
//
// What it cannot stop: work outside JavaScript (a model with millions of rows, a huge picture
// made in the window's thread), or waiting without computing. The service still restarts a display
// that stays silent.
#pragma once

#include "abort_record.h"

#include <QJSValue>
#include <QObject>
#include <QPointer>
#include <QQmlParserStatus>
#include <QString>
#include <QUrl>
#include <QVariantList>
#include <QtQmlIntegration>

#include <atomic>
#include <condition_variable>
#include <ctime>
#include <mutex>
#include <thread>

class QQmlEngine;

namespace frame {

class ScriptWatchdog : public QObject, public QQmlParserStatus
{
    Q_OBJECT
    QML_ELEMENT
    Q_INTERFACES(QQmlParserStatus)
    // How long one delivery of the event loop may compute before running JavaScript is aborted.
    Q_PROPERTY(int limitMs READ limitMs WRITE setLimitMs NOTIFY limitMsChanged)
    // The directory of the frame's building blocks (module `Frame`), which plugins build their
    // parts from. Empty: every file counts for itself.
    Q_PROPERTY(QUrl buildingBlocks READ buildingBlocks WRITE setBuildingBlocks NOTIFY
                   buildingBlocksChanged)
    // The directory of the frame's own QML (ending in "/"), and the file or directory whose part
    // is being created right now (empty: none). A part is created piece by piece from the event
    // loop, in events of the window or of Qt itself: such an event stands for that part.
    Q_PROPERTY(QUrl frameFiles READ frameFiles WRITE setFrameFiles NOTIFY frameFilesChanged)
    Q_PROPERTY(QString creating READ creating WRITE setCreating NOTIFY creatingChanged)
    // The file aborts are written down in. Empty: none. A property, so that it is set before
    // anything is asked of the service (a binding comes before every Component.onCompleted).
    Q_PROPERTY(QString recordFile READ recordFile WRITE setRecordFile NOTIFY recordFileChanged)

public:
    explicit ScriptWatchdog(QObject *parent = nullptr);
    ~ScriptWatchdog() override;

    int limitMs() const { return m_limitMs.load(); }
    void setLimitMs(int limitMs);
    QUrl buildingBlocks() const { return QUrl(m_buildingBlocks); }
    void setBuildingBlocks(const QUrl &directory);

    // Calls `work` (a function without arguments). JavaScript of it that is aborted is named
    // after `file` (the address of a file or of a directory ending in "/"), and the abort is
    // lifted as soon as `work` has returned, so the caller goes on.
    Q_INVOKABLE void runAs(const QString &file, const QJSValue &work);
    // The file that is named when JavaScript is aborted while an event of `object` is handled.
    Q_INVOKABLE QString fileOf(QObject *object) const;
    QUrl frameFiles() const { return QUrl(m_frameFiles); }
    void setFrameFiles(const QUrl &directory);
    QString creating() const { return m_creating; }
    void setCreating(const QString &file);
    QString recordFile() const { return m_recordFile; }
    void setRecordFile(const QString &path);
    // What was aborted and not forgotten since the device started, by an earlier display too,
    // oldest first: {file, agoMs}.
    Q_INVOKABLE QVariantList recorded() const;
    // The plugin in this directory has been dealt with: its aborts count no more.
    Q_INVOKABLE void forget(const QString &directory) { m_record.forget(directory); }

    void classBegin() override {}
    void componentComplete() override;

signals:
    void limitMsChanged();
    void buildingBlocksChanged();
    void frameFilesChanged();
    void creatingChanged();
    void recordFileChanged();
    // JavaScript was aborted. `file` is the address of the QML file it belongs to (empty: not
    // known).
    void interrupted(const QString &file);

protected:
    bool eventFilter(QObject *receiver, QEvent *event) override;

private:
    qint64 windowMs() const;
    void watch();
    QString named() const;
    void suspectNamed();
    void answer(quint64 probe);
    void resume();
    void stop();

    QQmlEngine *m_engine = nullptr;
    // The processor time of the window's thread.
    clockid_t m_windowClock{};
    std::atomic<int> m_limitMs{5000};
    // The window's thread handled an event since the last probe went out.
    std::atomic<bool> m_handled{false};
    // The number of the last probe posted, and when (windowMs). 0: none on its way.
    std::atomic<quint64> m_probe{0};
    std::atomic<qint64> m_probeSentAt{0};
    std::atomic<bool> m_interrupting{false};
    // Only used in the window's thread: the object whose event was delivered last, and the file
    // runAs is working for ("": none).
    QPointer<QObject> m_receiver;
    QObject *m_lastReceiver = nullptr;
    QString m_workingFor;
    QString m_buildingBlocks;
    QString m_frameFiles;
    QString m_creating;
    QString m_recordFile;
    AbortRecord m_record;
    // The file to name should the delivery that runs now be aborted: worked out before, as the
    // thread cannot look at objects while the window's thread uses them.
    std::mutex m_suspectMutex;
    QString m_suspect;
    // The suspect at the moment of the abort. Written before m_interrupting is set and read
    // while it is.
    QString m_aborted;
    std::mutex m_mutex;
    std::condition_variable m_stopping;
    bool m_stopped = false;
    std::thread m_thread;
};

} // namespace frame
