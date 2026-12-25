#include "options.h"

#include <QDir>
#include <QRegularExpression>

using namespace Qt::StringLiterals;

namespace frame {

namespace {

const auto defaultService = u"http://127.0.0.1"_s;
const auto defaultPluginDirectories = u"/usr/local/lib/aludra/plugins:/srv/aludra/plugins"_s;
const auto defaultTokenFile = u"/run/aludra/display-token"_s;

QUrl readService(const QProcessEnvironment &environment, QStringList &problems)
{
    const QString text = environment.value(u"ALUDRA_SERVICE"_s, defaultService);
    const QUrl url(text, QUrl::StrictMode);
    if (url.isValid() && url.scheme() == "http"_L1 && !url.host().isEmpty())
        return url.adjusted(QUrl::RemovePath | QUrl::RemoveQuery | QUrl::RemoveFragment);
    problems += u"ALUDRA_SERVICE=\"%1\" is not an http address, using %2"_s.arg(text, defaultService);
    return QUrl(defaultService);
}

QSize readWindowSize(const QProcessEnvironment &environment, QStringList &problems)
{
    const QString text = environment.value(u"ALUDRA_SIZE"_s);
    if (text.isEmpty())
        return {};
    static const QRegularExpression pattern(u"^([1-9][0-9]{1,4})x([1-9][0-9]{1,4})$"_s);
    const QRegularExpressionMatch match = pattern.match(text);
    if (match.hasMatch())
        return {match.captured(1).toInt(), match.captured(2).toInt()};
    problems += u"ALUDRA_SIZE=\"%1\" is not WIDTHxHEIGHT, using the full screen"_s.arg(text);
    return {};
}

int readTurn(const QProcessEnvironment &environment, QStringList &problems)
{
    const QString text = environment.value(u"ALUDRA_TURN"_s);
    if (text.isEmpty())
        return 0;
    for (const int turn : {0, 90, 180, 270}) {
        if (text == QString::number(turn))
            return turn;
    }
    problems += u"ALUDRA_TURN=\"%1\" is not 0, 90, 180 or 270, using 0"_s.arg(text);
    return 0;
}

int readExpected(const QProcessEnvironment &environment, QStringList &problems)
{
    constexpr int fallback = 20000;
    const QString text = environment.value(u"ALUDRA_START_EXPECTED_MS"_s);
    if (text.isEmpty())
        return fallback;
    bool number = false;
    const int value = text.toInt(&number);
    if (number && value >= 1000 && value <= 600000)
        return value;
    problems += u"ALUDRA_START_EXPECTED_MS=\"%1\" is no duration, using %2"_s.arg(text).arg(fallback);
    return fallback;
}

QStringList readDirectories(const QString &list)
{
    QStringList directories;
    for (const QString &entry : list.split(u':', Qt::SkipEmptyParts))
        directories += QDir::cleanPath(QDir(entry).absolutePath());
    return directories;
}

} // namespace

Options Options::fromEnvironment(const QProcessEnvironment &environment,
                                 const QString &programDirectory)
{
    Options options;
    options.service = readService(environment, options.problems);
    options.windowSize = readWindowSize(environment, options.problems);
    options.startTurn = readTurn(environment, options.problems);
    options.startExpectedMs = readExpected(environment, options.problems);
    options.qmlDirectory = QDir::cleanPath(
        environment.value(u"ALUDRA_QML"_s, programDirectory + "/qml"_L1));
    options.fontDirectory = QDir::cleanPath(
        environment.value(u"ALUDRA_FONTS"_s, programDirectory + "/fonts"_L1));
    options.pluginDirectories = readDirectories(
        environment.value(u"ALUDRA_PLUGIN_DIRS"_s, defaultPluginDirectories));
    options.tokenFile = environment.value(u"ALUDRA_TOKEN_FILE"_s, defaultTokenFile);
    options.abortsFile = environment.value(u"ALUDRA_ABORTS_FILE"_s);
    options.stats = environment.value(u"ALUDRA_STATS"_s, u"0"_s) == "1"_L1;
    return options;
}

} // namespace frame
