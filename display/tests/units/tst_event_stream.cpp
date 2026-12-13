// The event stream of the service (src/event_stream.h) against a server of the test: events are
// reported, the stream is open from its head on, an error answer is no stream, and a stream that
// stays silent or sends a line that never ends is opened again.
#include "event_stream.h"
#include "test_server.h"

#include <QQmlContext>
#include <QQmlEngine>
#include <QRegularExpression>
#include <QSignalSpy>
#include <QTest>

using namespace Qt::StringLiterals;
using namespace std::chrono_literals;

namespace {

constexpr auto shortSilence = 400ms;
constexpr auto shortPause = 50ms;
constexpr int waitMs = 5000;

} // namespace

class EventStreamTest : public QObject
{
    Q_OBJECT

private:
    // A stream inside an engine (it takes the engine's network manager) with short timings.
    struct Opened
    {
        QQmlEngine engine;
        frame::EventStream stream;

        explicit Opened(const QUrl &source, std::chrono::milliseconds silence = shortSilence)
        {
            QQmlEngine::setContextForObject(&stream, engine.rootContext());
            stream.setTimings(silence, shortPause);
            stream.setSource(source);
        }
    };

private slots:
    void eventsAreReported()
    {
        TestServer server;
        server.answerWith({TestServer::stream(200, "event: state\ndata: {\"revision\":3}\n\n")});
        Opened opened(server.url(u"/api/v2/events"_s));
        QSignalSpy received(&opened.stream, &frame::EventStream::received);
        QVERIFY(received.wait(waitMs));
        QCOMPARE(received.first().at(0).toString(), u"state"_s);
        QCOMPARE(received.first().at(1).toString(), u"{\"revision\":3}"_s);
        QVERIFY(opened.stream.connected());
        QCOMPARE(server.header(0, "Accept"), "text/event-stream"_ba);
    }

    // The service writes the head at once and then nothing until an event or a sign of life
    // (25 s): the stream counts as open from the head on.
    void theHeadOpensTheStream()
    {
        TestServer server;
        server.answerWith({TestServer::stream(200, "")});
        Opened opened(server.url(u"/api/v2/events"_s), 60s);
        QTRY_VERIFY_WITH_TIMEOUT(opened.stream.connected(), waitMs);
    }

    // Too many streams: the service answers 429 with a body. Nothing of it is an event.
    void anErrorAnswerIsNoStream()
    {
        TestServer server;
        server.answerWith({TestServer::answer(429, "event: state\ndata: {}\n\n")});
        QTest::ignoreMessage(QtWarningMsg, QRegularExpression(u"stream ended \\(status 429\\)"_s));
        Opened opened(server.url(u"/api/v2/events"_s));
        QSignalSpy received(&opened.stream, &frame::EventStream::received);
        QSignalSpy connected(&opened.stream, &frame::EventStream::connectedChanged);
        // It tries again after the pause.
        QTRY_VERIFY_WITH_TIMEOUT(server.requests().size() >= 2, waitMs);
        QCOMPARE(received.size(), 0);
        QCOMPARE(connected.size(), 0);
    }

    void aSilentStreamIsOpenedAgain()
    {
        TestServer server;
        server.answerWith({TestServer::stream(200, ": hello\n\n")});
        QTest::ignoreMessage(QtWarningMsg, QRegularExpression(u"^stream ended"_s));
        Opened opened(server.url(u"/api/v2/events"_s));
        QTRY_VERIFY_WITH_TIMEOUT(opened.stream.connected(), waitMs);
        QSignalSpy connected(&opened.stream, &frame::EventStream::connectedChanged);
        // Nothing comes any more, but the connection stands: only the silence limit ends it.
        QTRY_VERIFY_WITH_TIMEOUT(server.requests().size() >= 2, waitMs);
        QVERIFY(connected.size() >= 1);
    }

    // A sign of life within the limit keeps the stream: the limit counts silence, not age.
    void signsOfLifeKeepTheStream()
    {
        TestServer server;
        server.answerWith({TestServer::stream(200, ": hello\n\n")});
        Opened opened(server.url(u"/api/v2/events"_s));
        QTRY_VERIFY_WITH_TIMEOUT(opened.stream.connected(), waitMs);
        for (int beat = 0; beat < 6; ++beat) {
            QTest::qWait(int(shortSilence.count() / 2));
            server.send(": alive\n\n");
        }
        QCOMPARE(server.requests().size(), 1);
        QVERIFY(opened.stream.connected());
    }

    void aLineThatNeverEndsIsCutOff()
    {
        TestServer server;
        server.answerWith({TestServer::stream(200, ": hello\n\n")});
        QTest::ignoreMessage(QtWarningMsg, QRegularExpression(u"does not end, opening it again"_s));
        QTest::ignoreMessage(QtWarningMsg, QRegularExpression(u"^stream ended"_s));
        // A silence limit far beyond the test: only the overflow can end the stream.
        Opened opened(server.url(u"/api/v2/events"_s), 60s);
        QTRY_VERIFY_WITH_TIMEOUT(opened.stream.connected(), waitMs);
        const QByteArray piece(16 * 1024, 'x');
        server.send("data: ");
        for (qsizetype sent = 0; sent <= frame::EventParser::maxPendingBytes; sent += piece.size())
            server.send(piece);
        QTRY_VERIFY_WITH_TIMEOUT(server.requests().size() >= 2, waitMs);
    }
};

int runEventStreamTests(int argc, char *argv[])
{
    EventStreamTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_event_stream.moc"
