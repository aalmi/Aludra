// The requests of the QML side (qml/app/Http.js): an answer whose handler the watchdog of the
// display aborted is handed on by deliverLost(), once, and never one that was given up. In C++
// because the loss is made the way the display suffers it: the engine aborts all JavaScript
// (QJSEngine::setInterrupted) while the answer comes in.
#include "test_server.h"

#include <QQmlComponent>
#include <QQmlEngine>
#include <QTest>

#include <memory>

using namespace Qt::StringLiterals;

namespace {

// A user of Http.js next to it in the app directory, so that the file is imported as there.
const QByteArray asker = "import QtQml\nimport \"Http.js\" as Http\n"
                         "QtObject {\n"
                         "    property int calls: 0\n"
                         "    property var error: \"none yet\"\n"
                         "    property var handle: null\n"
                         "    function ask(url) {\n"
                         "        handle = Http.request(\"GET\", url, null, 1000, (problem, object, status) => {\n"
                         "            calls += 1;\n"
                         "            error = problem;\n"
                         "        });\n"
                         "    }\n"
                         "    function giveUp() { handle.abort(); }\n"
                         "    function deliverLost() { Http.deliverLost(); }\n"
                         "}\n"_ba;

} // namespace

class HttpTest : public QObject
{
    Q_OBJECT

private:
    std::unique_ptr<QObject> create(QQmlEngine &engine)
    {
        QQmlComponent component(&engine);
        component.setData(asker, QUrl::fromLocalFile(QStringLiteral(ALUDRA_QML_DIR)
                                                     + u"/app/LostAnswerCheck.qml"_s));
        std::unique_ptr<QObject> root(component.create());
        if (root == nullptr)
            qWarning().noquote() << component.errorString();
        return root;
    }

    static void call(QObject *root, const char *method, const QString &url = {})
    {
        if (url.isEmpty())
            QVERIFY(QMetaObject::invokeMethod(root, method));
        else
            QVERIFY(QMetaObject::invokeMethod(root, method, Q_ARG(QVariant, QVariant(url))));
    }

    // Asks the server while all JavaScript is aborted, until its answer is surely in.
    static void askWhileAborted(QQmlEngine &engine, QObject *root, TestServer &service)
    {
        call(root, "ask", service.url(u"/api/v2/photos"_s).toString());
        engine.setInterrupted(true);
        QTRY_COMPARE(service.requests().size(), 1);
        QTest::qWait(500);
        engine.setInterrupted(false);
    }

private slots:
    void anAnswerIsDeliveredOnce()
    {
        TestServer service;
        QQmlEngine engine;
        const std::unique_ptr<QObject> root = create(engine);
        QVERIFY(root != nullptr);
        call(root.get(), "ask", service.url(u"/api/v2/photos"_s).toString());
        QTRY_COMPARE(root->property("calls").toInt(), 1);
        QVERIFY(root->property("error").isNull());
        call(root.get(), "deliverLost");
        QCOMPARE(root->property("calls").toInt(), 1);
    }

    void anAnswerWhoseHandlerWasAbortedIsDeliveredLater()
    {
        TestServer service;
        QQmlEngine engine;
        const std::unique_ptr<QObject> root = create(engine);
        QVERIFY(root != nullptr);
        askWhileAborted(engine, root.get(), service);
        QCOMPARE(root->property("calls").toInt(), 0);
        call(root.get(), "deliverLost");
        QCOMPARE(root->property("calls").toInt(), 1);
        QVERIFY(root->property("error").isNull());
        call(root.get(), "deliverLost");
        QCOMPARE(root->property("calls").toInt(), 1);
    }

    void aRequestGivenUpIsNeverDelivered()
    {
        TestServer service;
        QQmlEngine engine;
        const std::unique_ptr<QObject> root = create(engine);
        QVERIFY(root != nullptr);
        askWhileAborted(engine, root.get(), service);
        call(root.get(), "giveUp");
        call(root.get(), "deliverLost");
        QCOMPARE(root->property("calls").toInt(), 0);
    }
};

int runHttpTests(int argc, char *argv[])
{
    HttpTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_http.moc"
