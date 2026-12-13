#include "event_stream.h"

#include <QLoggingCategory>
#include <QNetworkAccessManager>
#include <QNetworkReply>
#include <QNetworkRequest>
#include <QQmlEngine>

#include <chrono>

using namespace std::chrono_literals;
using namespace Qt::StringLiterals;

namespace frame {

namespace {

Q_LOGGING_CATEGORY(events, "frame.events")

// The service sends a sign of life every 25 s. A stream that is silent for longer than two of
// them is dead (the service was stopped hard, the connection is stuck) and is opened again.
constexpr auto defaultSilenceLimit = 60s;
// The service is on the same device: asking again costs next to nothing.
constexpr auto defaultRetryPause = 2s;
constexpr int statusOk = 200;

} // namespace

EventStream::EventStream(QObject *parent)
    : QObject(parent), m_silenceLimit(defaultSilenceLimit), m_retryPause(defaultRetryPause)
{
    m_retry.setSingleShot(true);
    connect(&m_retry, &QTimer::timeout, this, &EventStream::open);
}

EventStream::~EventStream()
{
    close();
}

void EventStream::setTimings(std::chrono::milliseconds silenceLimit,
                             std::chrono::milliseconds retryPause)
{
    m_silenceLimit = silenceLimit;
    m_retryPause = retryPause;
}

void EventStream::setSource(const QUrl &source)
{
    if (source == m_source)
        return;
    m_source = source;
    emit sourceChanged();
    close();
    m_failing = false;
    // Not at once: while the component is being created the engine is not known yet.
    m_retry.start(0ms);
}

void EventStream::open()
{
    QQmlEngine *engine = qmlEngine(this);
    if (m_source.isEmpty() || engine == nullptr)
        return;
    QNetworkRequest request(m_source);
    request.setRawHeader("Accept"_ba, "text/event-stream"_ba);
    request.setTransferTimeout(m_silenceLimit);
    m_reply = engine->networkAccessManager()->get(request);
    // Open once the head has come: the service writes nothing more until there is an event or
    // a sign of life, up to 25 s later.
    connect(m_reply, &QNetworkReply::metaDataChanged, this, &EventStream::headed);
    connect(m_reply, &QNetworkReply::readyRead, this, &EventStream::read);
    connect(m_reply, &QNetworkReply::finished, this, &EventStream::ended);
}

void EventStream::close()
{
    m_retry.stop();
    if (QNetworkReply *reply = m_reply.data()) {
        m_reply.clear();
        reply->disconnect(this);
        reply->abort();
        reply->deleteLater();
    }
    m_parser.reset();
    setConnected(false);
}

bool EventStream::opened()
{
    const int status = m_reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
    if (status != statusOk)
        return false; // an error answer (too many streams): `ended` reports it
    if (!m_connected) {
        if (m_failing)
            qCInfo(events) << "stream open again";
        m_failing = false;
        setConnected(true);
    }
    return true;
}

void EventStream::headed()
{
    opened();
}

void EventStream::read()
{
    QNetworkReply *const reply = m_reply.data();
    // A listener of `connected` may have closed this stream.
    if (!opened() || m_reply != reply)
        return;
    const QList<EventParser::Event> taken = m_parser.feed(reply->readAll());
    if (m_parser.overflowed()) {
        qCWarning(events) << "a line or an event of the stream does not end, opening it again";
        reply->abort();
        return;
    }
    // Told only now that the bytes are taken: a listener may change the source (which closes this
    // stream) or remove this object, and nothing here may be in use when it does.
    const QPointer<EventStream> alive(this);
    for (const EventParser::Event &event : taken) {
        emit received(event.name, event.data);
        if (alive.isNull() || m_reply != reply)
            return;
    }
}

void EventStream::ended()
{
    if (!m_failing) {
        const int status = m_reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
        const QString reason = status != 0 && status != statusOk
            ? u"status %1"_s.arg(status) : m_reply->errorString();
        qCWarning(events).noquote() << "stream ended (%1), trying again every %2 s"_L1.arg(
            reason, QString::number(std::chrono::duration<double>(m_retryPause).count()));
    }
    close();
    m_failing = true;
    m_retry.start(m_retryPause);
}

void EventStream::setConnected(bool connected)
{
    if (connected == m_connected)
        return;
    m_connected = connected;
    emit connectedChanged();
}

} // namespace frame
