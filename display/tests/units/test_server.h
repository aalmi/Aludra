// A small HTTP server on 127.0.0.1 for the tests of the network parts (tests/units): it notes
// every request it gets and answers each with the next of the answers it was given, the last one
// again once they run out. An answer without Content-Length stays open (an event stream). `send`
// adds bytes to the connection that came last.
#pragma once

#include <QByteArray>
#include <QHostAddress>
#include <QList>
#include <QPointer>
#include <QString>
#include <QTcpServer>
#include <QTcpSocket>
#include <QUrl>

class TestServer
{
public:
    TestServer()
    {
        QObject::connect(&m_server, &QTcpServer::newConnection, &m_server, [this] { accept(); });
        m_server.listen(QHostAddress::LocalHost);
    }

    bool listening() const { return m_server.isListening(); }
    quint16 port() const { return m_server.serverPort(); }

    QUrl url(const QString &path) const
    {
        return QUrl(QStringLiteral("http://127.0.0.1:%1%2").arg(port()).arg(path));
    }

    void answerWith(const QList<QByteArray> &answers) { m_answers = answers; }

    // The head (request line and header lines) of every request, in order.
    const QList<QByteArray> &requests() const { return m_requests; }
    int connections() const { return m_connections; }

    // The value of a header of the request `index` (empty if it has none).
    QByteArray header(qsizetype index, QByteArrayView name) const
    {
        const QByteArray wanted = name.toByteArray().toLower() + ':';
        for (const QByteArray &line : m_requests.value(index).split('\n')) {
            if (line.toLower().startsWith(wanted))
                return line.mid(wanted.size()).trimmed();
        }
        return {};
    }

    void send(const QByteArray &bytes)
    {
        if (m_last) {
            m_last->write(bytes);
            m_last->flush();
        }
    }

    static QByteArray answer(int status, const QByteArray &body)
    {
        return "HTTP/1.1 " + QByteArray::number(status) + " Test\r\nContent-Type: application/json\r\n"
            "Content-Length: " + QByteArray::number(body.size()) + "\r\n\r\n" + body;
    }

    static QByteArray stream(int status, const QByteArray &start)
    {
        return "HTTP/1.1 " + QByteArray::number(status)
            + " Test\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n" + start;
    }

private:
    void accept()
    {
        while (QTcpSocket *socket = m_server.nextPendingConnection()) {
            ++m_connections;
            m_last = socket;
            QObject::connect(socket, &QTcpSocket::readyRead, socket, [this, socket] { read(socket); });
            QObject::connect(socket, &QTcpSocket::disconnected, socket, &QObject::deleteLater);
        }
    }

    void read(QTcpSocket *socket)
    {
        QByteArray pending = socket->property("pending").toByteArray() + socket->readAll();
        qsizetype end = 0;
        while ((end = pending.indexOf("\r\n\r\n")) >= 0) {
            m_requests.append(pending.left(end));
            pending.remove(0, end + 4);
            const QByteArray reply = m_answers.isEmpty() ? answer(200, "{}")
                : m_answers.size() == 1                 ? m_answers.first()
                                                        : m_answers.takeFirst();
            socket->write(reply);
        }
        socket->setProperty("pending", pending);
    }

    QTcpServer m_server;
    QList<QByteArray> m_answers;
    QList<QByteArray> m_requests;
    QPointer<QTcpSocket> m_last;
    int m_connections = 0;
};
