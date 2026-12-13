#include "host.h"

#include "file_guard.h"
#include "network_guard.h"

#include <QGuiApplication>
#include <QLibraryInfo>
#include <QLoggingCategory>
#include <QQmlEngine>
#include <QStyleHints>

#include <memory>

// Registers the types of the module `Frame.Host` (generated from the classes marked QML_ELEMENT,
// see CMakeLists.txt). It runs by itself when the program starts.
void qml_register_types_Frame_Host();

namespace frame {

namespace {

Q_LOGGING_CATEGORY(host, "frame.host")

// Keeps the guards alive exactly as long as the engine that uses them.
class Guards : public QObject
{
public:
    Guards(QQmlEngine &engine, const Options &options, const QStringList &directories)
        : QObject(&engine), network(options.service, options.tokenFile),
          files(directories, options.pluginDirectories)
    {
    }

    ServiceOnlyFactory network;
    FileGuard files;
};

} // namespace

void prepareEngine(QQmlEngine &engine, const Options &options,
                   const QStringList &extraDirectories)
{
    QStringList directories = extraDirectories;
    directories += options.qmlDirectory;
    directories += QLibraryInfo::path(QLibraryInfo::QmlImportsPath);

    auto *guards = new Guards(engine, options, directories);
    engine.setNetworkAccessManagerFactory(&guards->network);
    engine.addUrlInterceptor(&guards->files);
    engine.addImportPath(options.qmlDirectory);

    // Without this reference the linker would leave the registration of `Frame.Host` out of the
    // program: it lies in the static library and nothing else names it.
    volatile auto hostTypes = &qml_register_types_Frame_Host;
    Q_UNUSED(hostTypes)
}

void prepareApplication()
{
    // Two quick taps are two taps. With an interval Qt would turn the second into a double click,
    // which the touch areas of the surface do not take as a press.
    QGuiApplication::styleHints()->setMouseDoubleClickInterval(0);
}

void logOptions(const Options &options)
{
    for (const QString &problem : options.problems)
        qCWarning(host).noquote() << problem;
    qCInfo(host).noquote() << "service" << options.service.toString() << "- qml"
                           << options.qmlDirectory << "- plugins"
                           << options.pluginDirectories.join(u':');
}

} // namespace frame
