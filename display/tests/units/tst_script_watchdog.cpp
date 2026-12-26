// The watchdog of the event loop (src/script_watchdog.cpp): JavaScript that never ends is aborted,
// the QML file it belongs to is named, and JavaScript runs again after.
// The event loop runs as in the display (QEventLoop::exec, which waits for events), not stepped
// by hand (processEvents): the signals of the event dispatcher come at other moments there, and a
// watchdog that relied on them looked fine in a test and never fired in the display.
// In C++ on purpose: a QML test waits from JavaScript, and that waiting JavaScript would be
// aborted with the loop.
#include "script_watchdog.h"

#include <QDir>
#include <QEventLoop>
#include <QFile>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlEngine>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QTest>
#include <QThread>
#include <QTimer>

#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>

using namespace Qt::StringLiterals;

void qml_register_types_Frame_Host();

namespace {

const QUrl partFile = QUrl::fromLocalFile(u"/plugins/blocking/Card.qml"_s);
const QString otherPart = u"file:///plugins/other/"_s;

// A part of a plugin with a timer whose handler runs `body`, and a second timer that only counts.
QByteArray part(const QByteArray &body)
{
    return "import QtQml\nimport Frame.Host\n"
           "QtObject {\n"
           "    id: root\n"
           "    property int turns: 0\n"
           "    property int ticks: 0\n"
           "    property int after: 0\n"
           "    property ScriptWatchdog watchdog: ScriptWatchdog { limitMs: 300 }\n"
           "    property Timer timer: Timer { interval: 50; running: true; repeat: true;\n"
           "        onTriggered: { "_ba
        + body
        + " } }\n"
          "    property Timer ticker: Timer { interval: 20; running: true; repeat: true;\n"
          "        onTriggered: root.ticks += 1 }\n"
          "}\n"_ba;
}

// A building block with a timer of its own that only says that it stepped, and a part that uses
// it and never returns from the step.
const QByteArray steppingBlock =
    "import QtQml\n"
    "QtObject {\n"
    "    id: block\n"
    "    property bool stopped: false\n"
    "    signal stepped\n"
    "    property Timer timer: Timer { interval: 50; running: !block.stopped; repeat: true;\n"
    "        onTriggered: block.stepped() }\n"
    "}\n"_ba;
const QByteArray steppingPart =
    "import QtQml\nimport Frame.Host\nimport \"../blocks\"\n"
    "QtObject {\n"
    "    id: root\n"
    "    property int turns: 0\n"
    "    property bool stopped: false\n"
    "    property url blocks\n"
    "    property ScriptWatchdog watchdog: ScriptWatchdog { limitMs: 300;\n"
    "        buildingBlocks: root.blocks }\n"
    "    property Stepping stepping: Stepping { stopped: root.stopped;\n"
    "        onStepped: { while (root.turns >= 0) root.turns += 1; } }\n"
    "}\n"_ba;

// An abort takes 300 ms of processor time, which on a crowded machine may be many seconds away.
constexpr int patienceMs = 60000;

const QByteArray endless = "while (root.turns >= 0) root.turns += 1;"_ba;

// Runs the event loop as the display does until `done()` holds after an abort, or `timeoutMs`
// have passed. A watchdog that does not fire would leave the loop stuck for good: a thread of the
// test then aborts the JavaScript itself, so the test fails instead of hanging.
void runUntil(QQmlEngine &engine, frame::ScriptWatchdog *watchdog,
              const std::function<bool()> &done, int timeoutMs)
{
    QEventLoop loop;
    QObject::connect(watchdog, &frame::ScriptWatchdog::interrupted, &loop, [&] {
        if (done())
            loop.quit();
    });
    QTimer::singleShot(timeoutMs, &loop, &QEventLoop::quit);
    std::mutex mutex;
    std::condition_variable finished;
    bool over = false;
    std::thread rescue([&] {
        std::unique_lock locker(mutex);
        if (!finished.wait_for(locker, std::chrono::milliseconds(timeoutMs), [&] { return over; }))
            engine.setInterrupted(true);
    });
    loop.exec();
    {
        const std::lock_guard locker(mutex);
        over = true;
    }
    finished.notify_all();
    rescue.join();
    engine.setInterrupted(false);
}

// Holds the thread up without computing, as a machine does that is busy with something else.
class Sleeper : public QObject
{
    Q_OBJECT

public:
    Q_INVOKABLE void sleep(int ms) { QThread::msleep(ms); }
};

} // namespace

class ScriptWatchdogTest : public QObject
{
    Q_OBJECT

private:
    std::unique_ptr<QObject> create(QQmlEngine &engine, const QByteArray &body)
    {
        QQmlComponent component(&engine);
        component.setData(part(body), partFile);
        std::unique_ptr<QObject> root(component.create());
        if (root == nullptr)
            qWarning().noquote() << component.errorString();
        return root;
    }

    static frame::ScriptWatchdog *watchdogOf(QObject *root)
    {
        return root->property("watchdog").value<frame::ScriptWatchdog *>();
    }

private slots:
    void initTestCase() { qml_register_types_Frame_Host(); }

    void endlessLoopIsAbortedAndNamed()
    {
        QQmlEngine engine;
        const std::unique_ptr<QObject> root = create(engine, endless);
        QVERIFY(root != nullptr);
        QSignalSpy aborted(watchdogOf(root.get()), &frame::ScriptWatchdog::interrupted);
        // The timer starts the loop again: aborted again and again.
        runUntil(engine, watchdogOf(root.get()), [&] { return aborted.count() >= 2; }, patienceMs);
        QCOMPARE(aborted.count(), 2);
        QCOMPARE(aborted.at(0).at(0).toString(), partFile.toString());
        QVERIFY(root->property("turns").toInt() > 0);
        root->property("timer").value<QObject *>()->setProperty("running", false);
        // The other timer of the part ran between the aborts: only the loop was stopped.
        const int ticks = root->property("ticks").toInt();
        QVERIFY2(ticks > 0, qPrintable(QString::number(ticks)));
        QTest::qWait(200);
        QVERIFY(root->property("ticks").toInt() > ticks);
        QCOMPARE(engine.evaluate(u"[1, 2].map(value => value * 2).join()"_s).toString(), u"2,4"_s);
    }

    void workOnBehalfOfAPluginIsNamedAfterIt()
    {
        QQmlEngine engine;
        const QByteArray body = "root.watchdog.runAs(\""_ba + otherPart.toUtf8()
            + "\", () => { "_ba + endless + " }); root.after += 1;"_ba;
        const std::unique_ptr<QObject> root = create(engine, body);
        QVERIFY(root != nullptr);
        QSignalSpy aborted(watchdogOf(root.get()), &frame::ScriptWatchdog::interrupted);
        runUntil(engine, watchdogOf(root.get()), [&] { return aborted.count() >= 1; }, patienceMs);
        QCOMPARE(aborted.count(), 1);
        QCOMPARE(aborted.at(0).at(0).toString(), otherPart);
        // The code that called runAs went on after the aborted work.
        QVERIFY(root->property("after").toInt() >= 1);
    }

    void whatRunsWhileAPartIsCreatedIsNamedAfterIt_data()
    {
        QTest::addColumn<QUrl>("frameFiles");
        QTest::addColumn<QString>("creating");
        QTest::addColumn<QString>("named");
        const QUrl directory = partFile.resolved(QUrl(u"."_s));
        const QString file = partFile.toString();
        QTest::newRow("an event of the frame") << directory << otherPart << otherPart;
        QTest::newRow("an event of another plugin") << QUrl() << otherPart << file;
        QTest::newRow("nothing is being created") << directory << QString() << file;
    }

    // Qt creates a part piece by piece in events of the frame or of its own.
    void whatRunsWhileAPartIsCreatedIsNamedAfterIt()
    {
        QFETCH(QUrl, frameFiles);
        QFETCH(QString, creating);
        QQmlEngine engine;
        const std::unique_ptr<QObject> root = create(engine, endless);
        QVERIFY(root != nullptr);
        frame::ScriptWatchdog *watchdog = watchdogOf(root.get());
        watchdog->setFrameFiles(frameFiles);
        watchdog->setCreating(creating);
        QSignalSpy aborted(watchdog, &frame::ScriptWatchdog::interrupted);
        runUntil(engine, watchdog, [&] { return aborted.count() >= 1; }, patienceMs);
        QVERIFY(aborted.count() >= 1);
        QTEST(aborted.at(0).at(0).toString(), "named");
    }

    // An abort can crash the display: who is at fault has to be on record for the next one.
    void whoIsAbortedIsOnRecordForTheNextDisplay()
    {
        QTemporaryDir directory;
        const QString path = directory.filePath(u"aborts"_s);
        const QString part = u"/plugins/a b/one"_s;
        const QByteArray body = "if (root.watchdog.recorded().length === 0) "_ba
            + "root.watchdog.runAs(\""_ba + QUrl::fromLocalFile(part + u'/').toEncoded()
            + "\", () => { "_ba + endless + " }); else { "_ba + endless + " }"_ba;
        {
            QQmlEngine engine;
            const std::unique_ptr<QObject> root = create(engine, body);
            QVERIFY(root != nullptr);
            watchdogOf(root.get())->setRecordFile(path);
            QSignalSpy aborted(watchdogOf(root.get()), &frame::ScriptWatchdog::interrupted);
            runUntil(engine, watchdogOf(root.get()), [&] { return aborted.count() >= 2; },
                     patienceMs);
            QVERIFY(aborted.count() >= 2);
        }
        frame::ScriptWatchdog next;
        QVERIFY(next.recorded().isEmpty());
        next.setRecordFile(path);
        const QVariantList found = next.recorded();
        QVERIFY(found.size() >= 2);
        // On behalf of a plugin, and then in the timer of the part itself.
        QCOMPARE(QUrl(found.at(0).toMap().value(u"file"_s).toString()).toLocalFile(), part + u'/');
        QCOMPARE(found.at(1).toMap().value(u"file"_s).toString(), partFile.toString());
        const double ago = found.at(0).toMap().value(u"agoMs"_s).toDouble();
        QVERIFY2(ago >= 0 && ago < 2 * patienceMs, qPrintable(QString::number(ago)));
        next.forget(u"/plugins/a"_s);
        QCOMPARE(next.recorded().size(), found.size());
        next.forget(part);
        QCOMPARE(next.recorded().size(), found.size() - 1);
        QFile file(path);
        QVERIFY(file.open(QIODevice::Append) && file.write("no line\n\n7\nx file:///y\n") > 0);
        file.close();
        QCOMPARE(next.recorded().size(), found.size() - 1);
    }

    // A building block of the frame (as `Pace`: a timer inside, a signal out) used by a part: the
    // timer is declared in the block's file, the endless handler in the part's.
    void loopDrivenByABuildingBlockIsNamedAfterItsUser()
    {
        QTemporaryDir directory;
        QVERIFY(directory.isValid());
        const QDir base(directory.path());
        QVERIFY(base.mkpath(u"blocks"_s) && base.mkpath(u"part"_s));
        const auto write = [&](const QString &name, const QByteArray &text) {
            QFile file(base.filePath(name));
            return file.open(QIODevice::WriteOnly) && file.write(text) == text.size();
        };
        QVERIFY(write(u"blocks/Stepping.qml"_s, steppingBlock));
        QVERIFY(write(u"part/Card.qml"_s, steppingPart));
        const QUrl card = QUrl::fromLocalFile(base.filePath(u"part/Card.qml"_s));
        QQmlEngine engine;
        QQmlComponent component(&engine, card);
        const std::unique_ptr<QObject> root(component.createWithInitialProperties(
            {{u"blocks"_s, QUrl::fromLocalFile(base.filePath(u"blocks"_s))}}));
        QVERIFY2(root != nullptr, qPrintable(component.errorString()));
        QSignalSpy aborted(watchdogOf(root.get()), &frame::ScriptWatchdog::interrupted);
        runUntil(engine, watchdogOf(root.get()), [&] { return aborted.count() >= 1; }, patienceMs);
        root->setProperty("stopped", true);
        QVERIFY(aborted.count() >= 1);
        QCOMPARE(aborted.at(0).at(0).toString(), card.toString());
    }

    // Far over the limit by the time of day, but hardly any processor time: no loop, only a
    // crowded machine. An abort would hit harmless code and could crash the display.
    void waitingForTheProcessorIsNoLoop()
    {
        QQmlEngine engine;
        Sleeper sleeper;
        engine.rootContext()->setContextProperty(u"sleeper"_s, &sleeper);
        const std::unique_ptr<QObject> root =
            create(engine, "root.timer.running = false; sleeper.sleep(2600); root.after += 1;"_ba);
        QVERIFY(root != nullptr);
        QSignalSpy aborted(watchdogOf(root.get()), &frame::ScriptWatchdog::interrupted);
        runUntil(engine, watchdogOf(root.get()), [] { return true; }, 5000);
        QCOMPARE(aborted.count(), 0);
        QVERIFY(root->property("after").toInt() >= 1);
    }

    void quickWorkIsLeftAlone()
    {
        QQmlEngine engine;
        const std::unique_ptr<QObject> root = create(engine, "root.turns += 1;"_ba);
        QVERIFY(root != nullptr);
        QSignalSpy aborted(watchdogOf(root.get()), &frame::ScriptWatchdog::interrupted);
        runUntil(engine, watchdogOf(root.get()), [] { return true; }, 1500);
        QCOMPARE(aborted.count(), 0);
        QVERIFY(root->property("turns").toInt() >= 10);
    }
};

QTEST_GUILESS_MAIN(ScriptWatchdogTest)

#include "tst_script_watchdog.moc"
