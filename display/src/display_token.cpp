#include "display_token.h"

#include <QFile>
#include <QLoggingCategory>
#include <QMutexLocker>

using namespace Qt::StringLiterals;

namespace frame {

namespace {

Q_LOGGING_CATEGORY(token, "frame.token")

// 32 random bytes in URL-safe Base64. Anything longer is not a token of the service.
constexpr qint64 maxTokenBytes = 64;

} // namespace

DisplayToken::DisplayToken(QString path) : m_path(std::move(path)) {}

QByteArray DisplayToken::authorization()
{
    QMutexLocker locker(&m_mutex);
    if (m_token.isEmpty()) {
        // A file of a few dozen bytes in memory (/run): reading it takes microseconds, and it
        // happens once, and again only after the service refused the token.
        QFile file(m_path);
        if (file.open(QIODevice::ReadOnly)) {
            m_token = file.read(maxTokenBytes).trimmed();
        } else if (!m_warned) {
            // Once: until the service has written the file, every request would say it again.
            m_warned = true;
            qCWarning(token) << "cannot read" << m_path << file.errorString();
        }
    }
    return m_token.isEmpty() ? QByteArray() : "Bearer "_ba + m_token;
}

void DisplayToken::forget()
{
    QMutexLocker locker(&m_mutex);
    m_token.clear();
}

} // namespace frame
