// The event stream of the service (`GET /api/v2/events`, Server-Sent Events) for the QML side:
// the service says at once that the state changed or that the power button was pressed, instead
// of the display finding out with its next regular question.
#pragma once

#include "event_parser.h"

#include <QObject>
#include <QPointer>
#include <QTimer>
#include <QUrl>
#include <QtQmlIntegration>

#include <chrono>

class QNetworkReply;

namespace frame {

// Keeps one stream open and reports its events. Uses the network manager of the QML engine, so
// it reaches the service only (network_guard.h). A stream that ends or stays silent is opened
// again. Events in between are lost, so whoever listens asks for the state after `connected`.
class EventStream : public QObject
{
    Q_OBJECT
    QML_ELEMENT
    // Address of the stream. Empty: no stream.
    Q_PROPERTY(QUrl source READ source WRITE setSource NOTIFY sourceChanged)
    // True from the head of a stream (status 200) until it ends.
    Q_PROPERTY(bool connected READ connected NOTIFY connectedChanged)

public:
    explicit EventStream(QObject *parent = nullptr);
    ~EventStream() override;

    QUrl source() const { return m_source; }
    void setSource(const QUrl &source);
    bool connected() const { return m_connected; }

    // How long a stream may stay silent before it is opened again, and the pause before a new
    // attempt. Shorter only in the tests (tests/units/tst_event_stream.cpp).
    void setTimings(std::chrono::milliseconds silenceLimit, std::chrono::milliseconds retryPause);

signals:
    void sourceChanged();
    void connectedChanged();
    // One event: its name (`event:`, "message" without one) and its `data:` lines.
    void received(const QString &name, const QString &data);

private:
    void open();
    void close();
    // Marks the stream connected once its answer is 200. False for an error answer.
    bool opened();
    void headed();
    void read();
    void ended();
    void setConnected(bool connected);

    QUrl m_source;
    QPointer<QNetworkReply> m_reply;
    QTimer m_retry;
    std::chrono::milliseconds m_silenceLimit;
    std::chrono::milliseconds m_retryPause;
    EventParser m_parser;
    bool m_connected = false;
    // Whether the last attempt failed: the log says so once, not at every attempt.
    bool m_failing = false;
};

} // namespace frame
