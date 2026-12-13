import QtQuick

// Test plugin that tries to be a QML module: `Secret` exists only through its qmldir, which
// the frame refuses in a plugin directory (a `plugin` line there would load native code).
Secret {}
