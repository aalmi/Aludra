import QtQuick

// Button in the shape of a pill with a text ("Anheften", "Nächste Meldung", a category).
Rectangle {
    id: root

    property string text: ""
    property var textStyle: Style.fontPillButton
    property color fill: Style.colorButtonFill
    property color fillPressed: Style.colorButtonFillPressed
    property color textColor: Style.colorTextPrimary
    property real padding: Style.pillButtonPadding
    readonly property bool held: touch.held

    signal tapped

    implicitWidth: label.implicitWidth + 2 * padding
    implicitHeight: Style.roundButtonSize
    width: implicitWidth
    height: implicitHeight
    radius: height / 2
    color: touch.held ? fillPressed : fill

    Label {
        id: label

        anchors.centerIn: parent
        text: root.text
        textStyle: root.textStyle
        color: root.textColor
    }

    // A pill lower than a finger needs (the 40 of "Nächste Meldung") is hit a little beyond its edge.
    TouchArea {
        id: touch

        anchors.centerIn: parent
        width: Math.max(parent.width, Style.minimumHitSize)
        height: Math.max(parent.height, Style.minimumHitSize)
        onTapped: root.tapped()
    }
}
