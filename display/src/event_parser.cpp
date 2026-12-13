#include "event_parser.h"

using namespace Qt::StringLiterals;

namespace frame {

namespace {

QByteArrayView fieldValue(QByteArrayView line, qsizetype colon)
{
    QByteArrayView value = line.sliced(colon + 1);
    return value.startsWith(' ') ? value.sliced(1) : value;
}

} // namespace

QList<EventParser::Event> EventParser::feed(QByteArrayView bytes)
{
    QList<Event> events;
    m_buffer += bytes;
    qsizetype start = 0;
    for (qsizetype end = m_buffer.indexOf('\n'); end >= 0; end = m_buffer.indexOf('\n', start)) {
        QByteArrayView line = QByteArrayView(m_buffer).sliced(start, end - start);
        if (line.endsWith('\r'))
            line.chop(1);
        takeLine(line, events);
        start = end + 1;
    }
    m_buffer.remove(0, start);
    return events;
}

void EventParser::reset()
{
    m_buffer.clear();
    m_name.clear();
    m_data.clear();
    m_hasData = false;
}

void EventParser::takeLine(QByteArrayView line, QList<Event> &events)
{
    if (line.isEmpty()) {
        if (m_hasData || !m_name.isEmpty()) {
            events.append({m_name.isEmpty() ? u"message"_s : QString::fromUtf8(m_name),
                           QString::fromUtf8(m_data)});
        }
        m_name.clear();
        m_data.clear();
        m_hasData = false;
        return;
    }
    const qsizetype colon = line.indexOf(':');
    if (colon <= 0)
        return; // a comment (the sign of life) or a field without a value
    const QByteArrayView field = line.first(colon);
    if (field == "event") {
        m_name = fieldValue(line, colon).toByteArray();
    } else if (field == "data") {
        if (m_hasData)
            m_data += '\n';
        m_data.append(fieldValue(line, colon));
        m_hasData = true;
    }
}

} // namespace frame
