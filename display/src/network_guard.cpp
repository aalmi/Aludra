#include "network_guard.h"

#include <QLoggingCategory>
#include <QNetworkReply>
#include <QNetworkRequest>
#include <QRegularExpression>

#include <array>
#include <chrono>

using namespace Qt::StringLiterals;

namespace frame {

namespace {

Q_LOGGING_CATEGORY(network, "frame.network")

// The service is on the same device: an answer that takes longer than this will not come.
constexpr int transferTimeoutMs = 10000;

// The routes where the service does more than look something up, and how long the display
// waits for them: the longest the service allows the work, plus a margin. A search, and the check
// of an entry before it is stored (an own feed is fetched once), run the data part of the
// plugin, up to 30 s (TIME_LIMIT_S, service/frame_service/plugins/executor.py). A
// photo of the card is shrunk by the converter first, up to 180 s (TIMEOUT_S,
// service/frame_service/photos/ffmpeg.py). Its colours come from that copy too. A scan of the
// Wi-Fi asks twice with 15 s each (system/wifi.py), the place search the internet with 15 s
// (net.py). Cut at 10 s, a slow but good answer came in vain, and the photo stage's own limit
// (Style.timeoutPhotoLoad) never decided.
struct RouteLimit
{
    QRegularExpression path;
    int limitMs;
};

const std::array<RouteLimit, 4> &routeLimits()
{
    static const std::array<RouteLimit, 4> limits{{
        {QRegularExpression(u"^/api/v2/plugins/[^/]+/(search|check)$"_s), 40000},
        {QRegularExpression(u"^/api/v2/photos/[0-9a-f]+(/image)?$"_s), 200000},
        {QRegularExpression(u"^/api/v2/wifi/networks$"_s), 40000},
        {QRegularExpression(u"^/api/v2/places$"_s), 30000},
    }};
    return limits;
}
constexpr int defaultHttpPort = 80;
constexpr int statusUnauthorized = 401;

// A scheme no network backend knows: the request ends at once with "protocol unknown".
const auto blockedScheme = "blocked"_L1;

} // namespace

ServiceOnlyManager::ServiceOnlyManager(const QUrl &service, std::shared_ptr<DisplayToken> token,
                                       QObject *parent)
    : QNetworkAccessManager(parent), m_service(service), m_token(std::move(token))
{
    // A redirect could lead away from the service. The service never sends one to the display.
    setRedirectPolicy(QNetworkRequest::ManualRedirectPolicy);
    setTransferTimeout(transferTimeoutMs);
}

int ServiceOnlyManager::transferLimitMs(const QString &path)
{
    for (const RouteLimit &route : routeLimits()) {
        if (route.path.match(path).hasMatch())
            return route.limitMs;
    }
    return transferTimeoutMs;
}

bool ServiceOnlyManager::reaches(const QUrl &service, const QUrl &url)
{
    return url.scheme() == service.scheme() && url.host() == service.host()
        && url.port(defaultHttpPort) == service.port(defaultHttpPort);
}

QNetworkReply *ServiceOnlyManager::createRequest(Operation operation,
                                                 const QNetworkRequest &request,
                                                 QIODevice *outgoingData)
{
    if (reaches(m_service, request.url())) {
        QNetworkRequest asking(request);
        // A request with a limit of its own (the event stream) keeps it.
        if (asking.transferTimeoutAsDuration() == std::chrono::milliseconds::zero())
            asking.setTransferTimeout(
                std::chrono::milliseconds(transferLimitMs(request.url().path())));
        const QByteArray authorization = m_token->authorization();
        if (!authorization.isEmpty())
            asking.setRawHeader("Authorization"_ba, authorization);
        QNetworkReply *reply = QNetworkAccessManager::createRequest(operation, asking, outgoingData);
        connect(reply, &QNetworkReply::finished, this, [reply, token = m_token] {
            if (reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt()
                == statusUnauthorized)
                token->forget();
        });
        return reply;
    }

    if (request.url().scheme() != blockedScheme)
        qCWarning(network) << "refused: only the service is reachable, not" << request.url();
    QNetworkRequest refused(request);
    QUrl nowhere;
    nowhere.setScheme(blockedScheme);
    nowhere.setPath(u"/"_s);
    refused.setUrl(nowhere);
    return QNetworkAccessManager::createRequest(GetOperation, refused, nullptr);
}

ServiceOnlyFactory::ServiceOnlyFactory(const QUrl &service, const QString &tokenFile)
    : m_service(service), m_token(std::make_shared<DisplayToken>(tokenFile))
{
}

QNetworkAccessManager *ServiceOnlyFactory::create(QObject *parent)
{
    return new ServiceOnlyManager(m_service, m_token, parent);
}

} // namespace frame
