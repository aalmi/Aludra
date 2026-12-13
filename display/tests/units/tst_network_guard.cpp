// The network of the QML side (src/network_guard.h, src/display_token.h): only the service is
// reached, only the service gets the token of the display, and a token the service refused is
// read again. A second server listens on another port as "somewhere else": a request that got
// through the guard would arrive there, so a refusal cannot be mistaken for a closed port.
#include "network_guard.h"
#include "test_server.h"

#include <QFile>
#include <QNetworkReply>
#include <QRegularExpression>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QTest>

#include <chrono>
#include <memory>

using namespace Qt::StringLiterals;

class NetworkGuardTest : public QObject
{
    Q_OBJECT

private:
    QTemporaryDir m_folder;

    QString tokenFile() const { return m_folder.filePath(u"display-token"_s); }

    void writeToken(const QByteArray &token)
    {
        QFile file(tokenFile());
        QVERIFY(file.open(QIODevice::WriteOnly | QIODevice::Truncate));
        file.write(token + '\n');
    }

    // Sends a GET through the guard and waits for its end. Returns the HTTP status (0: none).
    static int get(QNetworkAccessManager &manager, const QUrl &url)
    {
        QNetworkReply *reply = manager.get(QNetworkRequest(url));
        QSignalSpy finished(reply, &QNetworkReply::finished);
        if (!reply->isFinished() && !finished.wait(5000))
            return -1;
        const int status = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        reply->deleteLater();
        return status;
    }

private slots:
    void init()
    {
        QVERIFY(m_folder.isValid());
        QFile::remove(tokenFile());
    }

    void reachesTheServiceAddressOnly_data()
    {
        QTest::addColumn<QString>("url");
        QTest::addColumn<bool>("reached");
        QTest::newRow("the service") << u"http://127.0.0.1:18042/api/v2/state"_s << true;
        QTest::newRow("another port") << u"http://127.0.0.1:18043/api/v2/state"_s << false;
        QTest::newRow("another name of the host") << u"http://localhost:18042/"_s << false;
        QTest::newRow("another host") << u"http://192.168.0.1:18042/"_s << false;
        QTest::newRow("another scheme") << u"https://127.0.0.1:18042/"_s << false;
        QTest::newRow("a local file") << u"file:///etc/passwd"_s << false;
        QTest::newRow("no port: 80") << u"http://127.0.0.1/"_s << false;
    }

    void reachesTheServiceAddressOnly()
    {
        QFETCH(QString, url);
        QFETCH(bool, reached);
        const QUrl service(u"http://127.0.0.1:18042"_s);
        QCOMPARE(frame::ServiceOnlyManager::reaches(service, QUrl(url)), reached);
        // Port 80 written out or left away is the same address.
        QVERIFY(frame::ServiceOnlyManager::reaches(QUrl(u"http://127.0.0.1"_s),
                                                   QUrl(u"http://127.0.0.1:80/x"_s)));
    }

    void eachRouteHasItsTimeLimit_data()
    {
        QTest::addColumn<QString>("path");
        QTest::addColumn<int>("limitMs");
        QTest::newRow("the state") << u"/api/v2/state"_s << 10000;
        QTest::newRow("the list of photos") << u"/api/v2/photos"_s << 10000;
        QTest::newRow("a caption") << u"/api/v2/photos/caption"_s << 10000;
        // The data part of a plugin may run 30 s for a search.
        QTest::newRow("a search") << u"/api/v2/plugins/weather/search"_s << 40000;
        QTest::newRow("the description") << u"/api/v2/plugins/weather/describe"_s << 10000;
        // The converter may take 180 s for a photo of the card.
        QTest::newRow("a picture") << u"/api/v2/photos/0123456789abcdef01234567/image"_s << 200000;
        QTest::newRow("a photo") << u"/api/v2/photos/0123456789abcdef01234567"_s << 200000;
        QTest::newRow("a scan") << u"/api/v2/wifi/networks"_s << 40000;
        QTest::newRow("a place") << u"/api/v2/places"_s << 30000;
    }

    void eachRouteHasItsTimeLimit()
    {
        QFETCH(QString, path);
        QFETCH(int, limitMs);
        QCOMPARE(frame::ServiceOnlyManager::transferLimitMs(path), limitMs);
    }

    void requestsCarryTheLimitOfTheirRoute()
    {
        TestServer service;
        writeToken("secret-token");
        frame::ServiceOnlyFactory factory(service.url(u""_s), tokenFile());
        std::unique_ptr<QNetworkAccessManager> manager(factory.create(nullptr));
        const auto limitOf = [&](const QNetworkRequest &request) {
            std::unique_ptr<QNetworkReply> reply(manager->get(request));
            return reply->request().transferTimeoutAsDuration().count();
        };
        QCOMPARE(limitOf(QNetworkRequest(service.url(u"/api/v2/plugins/a/search?q=x"_s))), 40000);
        QCOMPARE(limitOf(QNetworkRequest(service.url(u"/api/v2/state?since=1"_s))), 10000);
        // A request with a limit of its own (the event stream) keeps it.
        QNetworkRequest stream(service.url(u"/api/v2/events"_s));
        stream.setTransferTimeout(std::chrono::milliseconds(60000));
        QCOMPARE(limitOf(stream), 60000);
    }

    void anotherAddressIsNeverContacted()
    {
        TestServer service;
        TestServer elsewhere;
        QVERIFY(service.listening() && elsewhere.listening());
        writeToken("secret-token");
        frame::ServiceOnlyFactory factory(service.url(u""_s), tokenFile());
        std::unique_ptr<QNetworkAccessManager> manager(factory.create(nullptr));

        QTest::ignoreMessage(QtWarningMsg,
                             QRegularExpression(u"^refused: only the service is reachable"_s));
        QCOMPARE(get(*manager, elsewhere.url(u"/api/v2/state"_s)), 0);
        QCOMPARE(get(*manager, service.url(u"/api/v2/state"_s)), 200);
        QCOMPARE(elsewhere.connections(), 0);
        QCOMPARE(service.requests().size(), 1);
    }

    void theTokenGoesToTheServiceOnly()
    {
        TestServer service;
        writeToken("secret-token");
        frame::ServiceOnlyFactory factory(service.url(u""_s), tokenFile());
        std::unique_ptr<QNetworkAccessManager> manager(factory.create(nullptr));
        QCOMPARE(get(*manager, service.url(u"/api/v2/state"_s)), 200);
        QCOMPARE(service.header(0, "Authorization"), "Bearer secret-token"_ba);
    }

    void aRefusedTokenIsReadAgain()
    {
        TestServer service;
        service.answerWith({TestServer::answer(200, "{}"), TestServer::answer(401, "{}"),
                            TestServer::answer(200, "{}")});
        writeToken("first");
        frame::ServiceOnlyFactory factory(service.url(u""_s), tokenFile());
        std::unique_ptr<QNetworkAccessManager> manager(factory.create(nullptr));
        QCOMPARE(get(*manager, service.url(u"/a"_s)), 200);
        // The service was started anew and wrote another token. Until it refuses the old one,
        // the file is not read again (no file access for each request).
        writeToken("second");
        QCOMPARE(get(*manager, service.url(u"/b"_s)), 401);
        QCOMPARE(get(*manager, service.url(u"/c"_s)), 200);
        QCOMPARE(service.header(0, "Authorization"), "Bearer first"_ba);
        QCOMPARE(service.header(1, "Authorization"), "Bearer first"_ba);
        QCOMPARE(service.header(2, "Authorization"), "Bearer second"_ba);
    }

    void withoutAFileNoToken()
    {
        TestServer service;
        frame::ServiceOnlyFactory factory(service.url(u""_s), tokenFile());
        std::unique_ptr<QNetworkAccessManager> manager(factory.create(nullptr));
        QTest::ignoreMessage(QtWarningMsg, QRegularExpression(u"^cannot read"_s));
        QCOMPARE(get(*manager, service.url(u"/a"_s)), 200);
        QCOMPARE(service.header(0, "Authorization"), QByteArray());
        // Written by the service a moment later: the next request carries it.
        writeToken("late");
        QCOMPARE(get(*manager, service.url(u"/b"_s)), 200);
        QCOMPARE(service.header(1, "Authorization"), "Bearer late"_ba);
    }
};

int runNetworkGuardTests(int argc, char *argv[])
{
    NetworkGuardTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_network_guard.moc"
