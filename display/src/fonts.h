// Loads the fonts of the surface (Inter, Noto Sans Arabic) from a directory.
#pragma once

#include <QString>

namespace frame {

// Registers every *.ttf in `directory`. Returns the number of files loaded. A missing
// directory or an unreadable file is logged and the system font is used instead.
int loadFonts(const QString &directory);

} // namespace frame
