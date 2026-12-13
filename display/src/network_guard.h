// Network access for the QML side: only the address of the service is reachable
// (docs/architecture.md). Everything else fails like an unreachable host. Every
// request to the service carries the token of the display (display_token.h) and a time limit
// that suits its route.
#pragma once

#include "display_token.h"

#include <QNetworkAccessManager>
#include <QQmlNetworkAccessManagerFactory>
#include <QUrl>

#include <memory>

namespace frame {

class ServiceOnlyManager : public QNetworkAccessManager
{
    Q_OBJECT

public:
    ServiceOnlyManager(const QUrl &service, std::shared_ptr<DisplayToken> token, QObject *parent);

    // True if `url` points at the service (same scheme, host and port).
    static bool reaches(const QUrl &service, const QUrl &url);

    // How long a request to `path` of the service may go without an answer, in ms: 10 s, longer
    // on the routes where the service may work longer (network_guard.cpp).
    static int transferLimitMs(const QString &path);

protected:
    QNetworkReply *createRequest(Operation operation, const QNetworkRequest &request,
                                 QIODevice *outgoingData) override;

private:
    const QUrl m_service;
    const std::shared_ptr<DisplayToken> m_token;
};

// Hands the QML engine its network managers (one per thread that loads something).
class ServiceOnlyFactory : public QQmlNetworkAccessManagerFactory
{
public:
    ServiceOnlyFactory(const QUrl &service, const QString &tokenFile);
    QNetworkAccessManager *create(QObject *parent) override;

private:
    const QUrl m_service;
    const std::shared_ptr<DisplayToken> m_token;
};

} // namespace frame
