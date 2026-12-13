// Which local files the QML side may load (src/file_guard.h).
#include "file_guard.h"

#include <QDir>
#include <QFile>
#include <QTemporaryDir>
#include <QTest>
#include <QUrl>

using namespace Qt::StringLiterals;

class FileGuardTest : public QObject
{
    Q_OBJECT

private:
    QTemporaryDir m_folder;

    QString path(const QString &name) const { return m_folder.filePath(name); }

    void write(const QString &name)
    {
        QFile file(path(name));
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write("import QtQuick\nItem {}\n");
    }

    QUrl intercepted(frame::FileGuard &guard, const QString &name,
                     QQmlAbstractUrlInterceptor::DataType type = QQmlAbstractUrlInterceptor::QmlFile) const
    {
        return guard.intercept(QUrl::fromLocalFile(path(name)), type);
    }

private slots:
    void initTestCase()
    {
        QVERIFY(m_folder.isValid());
        QVERIFY(QDir(m_folder.path()).mkpath(u"plugins/clock"_s));
        QVERIFY(QDir(m_folder.path()).mkpath(u"plugins-elsewhere"_s));
        QVERIFY(QDir(m_folder.path()).mkpath(u"etc"_s));
        write(u"plugins/clock/Card.qml"_s);
        write(u"plugins-elsewhere/Card.qml"_s);
        write(u"etc/secret.qml"_s);
        write(u"plugins/clock/qmldir"_s);
        QVERIFY(QDir(m_folder.path()).mkpath(u"program/Frame"_s));
        write(u"program/Frame/qmldir"_s);
        QVERIFY(QFile::link(path(u"etc/secret.qml"_s), path(u"plugins/clock/Link.qml"_s)));
    }

    void filesInsideAnAllowedDirectory()
    {
        frame::FileGuard guard({path(u"plugins"_s)});
        QVERIFY(guard.allows(path(u"plugins/clock/Card.qml"_s)));
        QVERIFY(guard.allows(path(u"plugins"_s)));
        QVERIFY(guard.allows(path(u"plugins/clock/../clock/Card.qml"_s)));
    }

    void nothingOutside()
    {
        frame::FileGuard guard({path(u"plugins"_s)});
        QVERIFY(!guard.allows(path(u"etc/secret.qml"_s)));
        QVERIFY2(!guard.allows(path(u"plugins/../etc/secret.qml"_s)), "not through ..");
        QVERIFY2(!guard.allows(path(u"plugins/clock/Link.qml"_s)), "not through a link");
        QVERIFY2(!guard.allows(path(u"plugins-elsewhere/Card.qml"_s)),
                 "a directory that only begins with the same name is another one");
    }

    void refusedFileBecomesAnAddressThatCannotBeLoaded()
    {
        frame::FileGuard guard({path(u"plugins"_s)});
        QCOMPARE(intercepted(guard, u"plugins/clock/Card.qml"_s),
                 QUrl::fromLocalFile(path(u"plugins/clock/Card.qml"_s)));
        const QUrl refused = intercepted(guard, u"plugins/clock/Link.qml"_s);
        QCOMPARE(refused.scheme(), u"blocked"_s);
        QVERIFY(!refused.isLocalFile());
    }

    void pluginDirectoryIsNoModule()
    {
        // Its `plugin` line would load a native library from the plugin's files.
        frame::FileGuard guard({path(u"program"_s)}, {path(u"plugins"_s)});
        QVERIFY(guard.allows(path(u"plugins/clock/qmldir"_s)));
        QCOMPARE(intercepted(guard, u"plugins/clock/qmldir"_s, QQmlAbstractUrlInterceptor::QmldirFile)
                     .scheme(),
                 u"blocked"_s);
        QCOMPARE(intercepted(guard, u"plugins/clock/Card.qml"_s),
                 QUrl::fromLocalFile(path(u"plugins/clock/Card.qml"_s)));
        QCOMPARE(intercepted(guard, u"program/Frame/qmldir"_s, QQmlAbstractUrlInterceptor::QmldirFile),
                 QUrl::fromLocalFile(path(u"program/Frame/qmldir"_s)));
    }

    void missingFileAndOtherSchemesPass()
    {
        // The engine looks for modules in many places that are not there. Nothing to refuse.
        frame::FileGuard guard({path(u"plugins"_s)});
        QCOMPARE(intercepted(guard, u"etc/missing.qml"_s),
                 QUrl::fromLocalFile(path(u"etc/missing.qml"_s)));
        const QUrl service(u"http://127.0.0.1/api/v2/state"_s);
        QCOMPARE(guard.intercept(service, QQmlAbstractUrlInterceptor::UrlString), service);
    }

    void pluginsAreNotKeptApart()
    {
        // What the guard does not do (src/file_guard.h): all plugin directories are allowed.
        frame::FileGuard guard({path(u"plugins/clock"_s), path(u"plugins-elsewhere"_s)});
        QVERIFY(guard.allows(path(u"plugins/clock/../../plugins-elsewhere/Card.qml"_s)));
    }
};

int runFileGuardTests(int argc, char *argv[])
{
    FileGuardTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "tst_file_guard.moc"
