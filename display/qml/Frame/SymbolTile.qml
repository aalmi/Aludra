import QtQuick

// The coloured tile with a white line drawing in front of a row of the settings, and larger in the
// head of the page of a plugin.
Rectangle {
    id: root

    property string path: ""
    property real size: Style.settingsSymbolTileSize
    property real iconSize: Style.settingsSymbolIconSize

    width: size
    height: size
    radius: Style.radiusSymbolTile
    color: Style.colorTileNeutral

    Icon {
        anchors.centerIn: parent
        path: root.path
        size: root.iconSize
        strokeWidth: Style.settingsSymbolStroke
    }
}
