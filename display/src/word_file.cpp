#include "word_file.h"

#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QLoggingCategory>
#include <QQmlAbstractUrlInterceptor>
#include <QQmlEngine>

namespace frame {

namespace {

Q_LOGGING_CATEGORY(words, "frame.words")

// Far above the texts of any part. A file beyond it is not one of ours.
constexpr qint64 maxBytes = 1024 * 1024;

} // namespace

WordFile::WordFile(QQmlEngine *engine) : QObject(engine), m_engine(engine)
{
}

WordFile *WordFile::create(QQmlEngine *engine, QJSEngine *)
{
    auto *file = new WordFile(engine);
    // The engine owns it through the parent. Without this it would delete it a second time.
    QQmlEngine::setObjectOwnership(file, QQmlEngine::CppOwnership);
    return file;
}

QString WordFile::allowedPath(const QUrl &file) const
{
    const QUrl allowed = m_engine->interceptUrl(file, QQmlAbstractUrlInterceptor::UrlString);
    return allowed.isLocalFile() ? allowed.toLocalFile() : QString();
}

bool WordFile::exists(const QUrl &file) const
{
    const QString path = allowedPath(file);
    return !path.isEmpty() && QFileInfo(path).isFile();
}

QJsonObject WordFile::read(const QUrl &file) const
{
    const QString path = allowedPath(file);
    QFile source(path);
    if (path.isEmpty() || !source.open(QIODevice::ReadOnly) || source.size() > maxBytes) {
        qCWarning(words) << "cannot read" << file;
        return {};
    }
    QJsonParseError fault;
    const QJsonDocument document = QJsonDocument::fromJson(source.readAll(), &fault);
    if (!document.isObject()) {
        qCWarning(words) << "no JSON object:" << file << fault.errorString();
        return {};
    }
    return document.object();
}

} // namespace frame
