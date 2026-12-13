import QtQuick

// A button that is only a word in the accent colour ("Fertig", "Suchen", "Entfernen"), with an
// optional back chevron in front. At least as large as a finger needs.
Item {
    id: root

    property string text: ""
    property var textStyle: Style.fontSettingsBody
    property color color: Style.colorAccent
    property bool backChevron: false
    property real padding: Style.settingsHeaderButtonPadding
    // The text is cut off beyond this width. 0 = no limit.
    property real maximumWidth: 0
    readonly property real chevronSpace: backChevron ? Style.settingsBackWidth + Style.settingsBackGap : 0
    readonly property real textLimit: maximumWidth > 0 ? maximumWidth - 2 * padding - chevronSpace : Infinity
    readonly property bool held: touch.held
    // The whole text has room.
    readonly property bool fits: label.implicitWidth <= textLimit

    signal tapped

    implicitWidth: Math.max(Style.minimumHitSize, content.width + 2 * padding)
    implicitHeight: Style.minimumHitSize
    width: implicitWidth
    height: implicitHeight
    opacity: touch.held ? Style.opacityTextButtonPressed : enabled ? 1 : Style.opacityDisabled

    Row {
        id: content

        anchors.centerIn: parent
        spacing: Style.settingsBackGap

        Icon {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.backChevron
            path: Symbols.headerBack
            mirrored: LayoutMirroring.enabled
            size: Style.settingsBackHeight
            viewWidth: Style.settingsBackWidth
            viewHeight: Style.settingsBackHeight
            strokeWidth: Style.settingsBackStroke
            color: root.color
        }

        Label {
            id: label

            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, root.textLimit)
            text: root.text
            textStyle: root.textStyle
            tabularDigits: false
            color: root.color
            elide: Text.ElideRight
        }
    }

    TouchArea {
        id: touch

        anchors.fill: parent
        enabled: root.enabled
        onTapped: root.tapped()
    }
}
