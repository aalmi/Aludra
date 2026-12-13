// The format of Server-Sent Events (the event stream of the service), without the network:
// bytes in, events out. Fields `event:` and `data:`. A line starting with a colon is a comment
// (the sign of life of the service). An empty line ends an event.
#pragma once

#include <QByteArray>
#include <QByteArrayView>
#include <QList>
#include <QString>

namespace frame {

class EventParser
{
public:
    struct Event
    {
        // `event:`, or "message" for an event without one.
        QString name;
        // The `data:` lines, joined with a line break.
        QString data;

        bool operator==(const Event &other) const = default;
    };

    // An event of the service is a few dozen bytes. A line or an event that never ends is not one.
    static constexpr qsizetype maxPendingBytes = 64 * 1024;

    // Takes the next bytes of the stream (any piece of it, also a line cut in two) and returns
    // the events they complete, in order.
    QList<Event> feed(QByteArrayView bytes);

    // True once more than `maxPendingBytes` wait for the end of their line or event. The stream
    // is then of no use and has to be opened anew (after reset()).
    bool overflowed() const { return m_buffer.size() + m_data.size() > maxPendingBytes; }

    // Forgets everything taken so far, for a new stream.
    void reset();

private:
    void takeLine(QByteArrayView line, QList<Event> &events);

    QByteArray m_buffer;
    QByteArray m_name;
    QByteArray m_data;
    bool m_hasData = false;
};

} // namespace frame
