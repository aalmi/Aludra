// The format of the event stream of the service (src/event_parser.h).
#include "event_parser.h"

#include <QTest>

using namespace Qt::StringLiterals;

namespace {

using Events = QList<frame::EventParser::Event>;

} // namespace

class EventParserTest : public QObject
{
    Q_OBJECT

private slots:
    void eventInOnePiece()
    {
        frame::EventParser parser;
        QCOMPARE(parser.feed("event: state\ndata: {\"revision\": 7}\n\n"),
                 Events({{u"state"_s, u"{\"revision\": 7}"_s}}));
    }

    void linesCutAnywhereGiveTheSameEvents()
    {
        const QByteArray stream = "event: state\r\ndata: 1\r\n\r\n: alive\n\nevent: shutdown\ndata:\n\n";
        const Events expected = {{u"state"_s, u"1"_s}, {u"shutdown"_s, QString()}};
        for (qsizetype piece = 1; piece <= stream.size(); ++piece) {
            frame::EventParser parser;
            Events found;
            for (qsizetype at = 0; at < stream.size(); at += piece)
                found += parser.feed(QByteArrayView(stream).sliced(at, qMin(piece, stream.size() - at)));
            QCOMPARE(found, expected);
        }
    }

    void commentsAndEmptyEventsAreNoEvents()
    {
        frame::EventParser parser;
        QCOMPARE(parser.feed(": sign of life\n\n\n:\n\n"), Events());
    }

    void eventWithoutNameIsAMessage()
    {
        frame::EventParser parser;
        QCOMPARE(parser.feed("data:x\n\n"), Events({{u"message"_s, u"x"_s}}));
    }

    void dataLinesAreJoined()
    {
        frame::EventParser parser;
        QCOMPARE(parser.feed("event: e\ndata: one\ndata:  two\n\n"),
                 Events({{u"e"_s, u"one\n two"_s}}));
    }

    void unknownFieldsAndLinesWithoutColonAreLeftOut()
    {
        frame::EventParser parser;
        QCOMPARE(parser.feed("id: 5\nretry: 10\ndata\nevent: e\ndata: d\n\n"),
                 Events({{u"e"_s, u"d"_s}}));
    }

    void textIsUtf8()
    {
        frame::EventParser parser;
        QCOMPARE(parser.feed("data: Gr\xc3\xbc\xc3\x9f" "e\n\n"), Events({{u"message"_s, u"Grüße"_s}}));
    }

    void endlessLineOverflows()
    {
        frame::EventParser parser;
        parser.feed("data: ");
        parser.feed(QByteArray(frame::EventParser::maxPendingBytes, 'x'));
        QVERIFY(parser.overflowed());
        parser.reset();
        QVERIFY(!parser.overflowed());
        QCOMPARE(parser.feed("data: after\n\n"), Events({{u"message"_s, u"after"_s}}));
    }

    void endlessEventOverflows()
    {
        frame::EventParser parser;
        for (int line = 0; line < 600; ++line)
            parser.feed("data: " + QByteArray(100, 'y') + '\n');
        QVERIFY(!parser.overflowed());
        for (int line = 0; line < 100; ++line)
            parser.feed("data: " + QByteArray(100, 'y') + '\n');
        QVERIFY(parser.overflowed());
    }

    void manyEventsDoNotOverflow()
    {
        frame::EventParser parser;
        for (int event = 0; event < 2000; ++event)
            QCOMPARE(parser.feed("event: state\ndata: " + QByteArray(100, 'z') + "\n\n").size(), 1);
        QVERIFY(!parser.overflowed());
    }

    void resetDropsAHalfEvent()
    {
        frame::EventParser parser;
        parser.feed("event: state\ndata: old\n");
        parser.reset();
        QCOMPARE(parser.feed("data: new\n\n"), Events({{u"message"_s, u"new"_s}}));
    }
};

int runEventParserTests(int argc, char *argv[])
{
    EventParserTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_event_parser.moc"
