// Runs the QML tests (tst_*.qml) with the same limits as the display itself: the network
// reaches only the service (here tests/mock_service.py), files only the allowed directories.
#include "fonts.h"
#include "host.h"
#include "options.h"

#include <QCoreApplication>
#include <QProcessEnvironment>
#include <QQmlEngine>
#include <QSurfaceFormat>
#include <QtQuickTest>

using namespace Qt::StringLiterals;

class Setup : public QObject
{
    Q_OBJECT

public slots:
    void applicationAvailable()
    {
        // The headless compositor of the checks would otherwise hand out 16-bit colour.
        QSurfaceFormat format = QSurfaceFormat::defaultFormat();
        format.setRedBufferSize(8);
        format.setGreenBufferSize(8);
        format.setBlueBufferSize(8);
        QSurfaceFormat::setDefaultFormat(format);

        const QProcessEnvironment environment = QProcessEnvironment::systemEnvironment();
        m_options = frame::Options::fromEnvironment(environment,
                                                    QCoreApplication::applicationDirPath());
        m_testDirectory = environment.value(u"ALUDRA_TESTS"_s);
        frame::prepareApplication();
        frame::loadFonts(m_options.fontDirectory);
    }

    void qmlEngineAvailable(QQmlEngine *engine)
    {
        const QStringList directories = m_testDirectory.split(u':', Qt::SkipEmptyParts);
        frame::prepareEngine(*engine, m_options, directories);
        // Tests may import the modules that lie in the test directories (`FrameTest`).
        for (const QString &directory : directories)
            engine->addImportPath(directory);
    }

private:
    frame::Options m_options;
    QString m_testDirectory;
};

QUICK_TEST_MAIN_WITH_SETUP(display, Setup)

#include "main.moc"
