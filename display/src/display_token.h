// The token that shows the service a request comes from the display on the device.
// The service writes it to a file only root and the
// user of the display can read. Every request to the service carries it.
#pragma once

#include <QByteArray>
#include <QMutex>
#include <QString>

namespace frame {

class DisplayToken
{
public:
    explicit DisplayToken(QString path);

    // The header value `Bearer <token>`. Empty while the file is missing (the service has not
    // written it yet). Read from the file the first time and after `forget`.
    QByteArray authorization();

    // The service refused the token (it was started anew after a restart of the device):
    // the next request reads the file again.
    void forget();

private:
    QMutex m_mutex; // the managers of the QML engine live in several threads
    const QString m_path;
    QByteArray m_token;
    bool m_warned = false;
};

} // namespace frame
