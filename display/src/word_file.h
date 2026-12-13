// Reads the texts of a language for the QML side: one JSON file per language and part
// (display/qml/Frame/texts/<language>.json, <plugin>/texts/<language>.json). The QML engine has
// no way to read a local file at once, and the texts are needed before the first frame.
#pragma once

#include <QObject>
#include <QJsonObject>
#include <QUrl>
#include <QtQmlIntegration>

class QJSEngine;
class QQmlEngine;

namespace frame {

// Read through `Words` and `Texts` (module Frame), not directly: plugins import Frame only.
class WordFile : public QObject
{
    Q_OBJECT
    QML_ELEMENT
    QML_SINGLETON

public:
    static WordFile *create(QQmlEngine *engine, QJSEngine *scriptEngine);

    // The object a JSON file holds. Empty (with a line in the journal) for a file that is
    // missing, too large, no JSON object or outside what the QML side may load (FileGuard).
    // A file that may be missing (a plugin without this language) is asked for with `exists`.
    // A JSON object and not a QVariantMap: the lists in it reach the QML side as real arrays.
    // A QVariantList there is a list type of Qt for which Array.isArray() is false, so that
    // Texts.merged() took a list for a map and made an object of it.
    Q_INVOKABLE QJsonObject read(const QUrl &file) const;

    // True if the file is there and may be loaded.
    Q_INVOKABLE bool exists(const QUrl &file) const;

private:
    explicit WordFile(QQmlEngine *engine);

    // The path of a file the QML side may load, empty otherwise.
    QString allowedPath(const QUrl &file) const;

    QQmlEngine *m_engine;
};

} // namespace frame
