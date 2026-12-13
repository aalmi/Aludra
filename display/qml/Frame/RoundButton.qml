import QtQuick

// Round button with a line drawing (see Symbols) or a single character.
Rectangle {
    id: root

    property string iconPath: ""
    property string glyph: ""
    property real size: Style.roundButtonSize
    property real iconSize: Style.roundButtonIconSize
    property color fill: Style.colorButtonFill
    property color fillPressed: Style.colorButtonFillPressed
    property color iconColor: Style.colorTextPrimary
    property bool iconFilled: false
    // The drawing points along the line and turns with a layout from right to left.
    property bool iconMirrored: false
    readonly property bool held: touch.held

    signal tapped

    width: size
    height: size
    radius: size / 2
    color: touch.held ? fillPressed : fill

    Icon {
        anchors.centerIn: parent
        visible: root.iconPath !== ""
        path: root.iconPath
        size: root.iconSize
        color: root.iconColor
        filled: root.iconFilled
        mirrored: root.iconMirrored
    }

    Label {
        anchors.centerIn: parent
        visible: root.glyph !== ""
        text: root.glyph
        textStyle: Style.fontCloseGlyph
        color: root.iconColor
    }

    TouchArea {
        id: touch

        anchors.fill: parent
        enabled: root.enabled
        onTapped: root.tapped()
    }
}
