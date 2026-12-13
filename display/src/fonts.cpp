#include "fonts.h"

#include <QDir>
#include <QFile>
#include <QFont>
#include <QFontDatabase>
#include <QLoggingCategory>

using namespace Qt::StringLiterals;

namespace frame {

namespace {
Q_LOGGING_CATEGORY(fonts, "frame.fonts")
}

namespace {

// A variable font names its family "Inter Variable", a set of static files "Inter". The surface
// asks for the first. With these aliases either kind of file can be installed.
void aliasVariableFamilies(int fontId)
{
    const auto suffix = " Variable"_L1;
    const QStringList families = QFontDatabase::applicationFontFamilies(fontId);
    for (const QString &family : families) {
        if (family.endsWith(suffix))
            QFont::insertSubstitution(family.chopped(suffix.size()), family);
        else
            QFont::insertSubstitution(family + suffix, family);
    }
}

} // namespace

int loadFonts(const QString &directory)
{
    const QDir folder(directory);
    const QStringList names = folder.entryList({u"*.ttf"_s}, QDir::Files, QDir::Name);
    if (names.isEmpty())
        qCWarning(fonts) << "no fonts in" << directory << "- texts use the system font";

    int loaded = 0;
    for (const QString &name : names) {
        // From the bytes, not by file name: only then does Qt 6.8 register the weights of a
        // variable font (by file name every weight came out as Regular).
        QFile file(folder.filePath(name));
        const int fontId = file.open(QIODevice::ReadOnly)
            ? QFontDatabase::addApplicationFontFromData(file.readAll()) : -1;
        if (fontId < 0) {
            qCWarning(fonts) << "could not load" << folder.filePath(name);
            continue;
        }
        aliasVariableFamilies(fontId);
        ++loaded;
    }
    return loaded;
}

} // namespace frame
