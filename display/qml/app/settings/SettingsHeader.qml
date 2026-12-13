import QtQuick
import Frame

// The header above a page of the settings: the way back at the left (named after the page it
// leads to, or "Zurück" if that name has no room), the title in the middle, "Fertig" at the right.
// The sides change in a layout from right to left.
Item {
    id: root

    property string title: ""
    // Title of the page the back button leads to. "" = no way back.
    property string backTitle: ""
    // What is left of the title on either side.
    readonly property real side: (width - 2 * Style.settingsHeaderPadding - label.width) / 2
    readonly property alias backButton: backButton
    readonly property alias doneButton: doneButton
    readonly property alias label: label

    signal backRequested
    signal closeRequested

    height: Style.settingsHeaderHeight

    Label {
        id: label

        anchors.centerIn: parent
        width: Math.min(implicitWidth, parent.width - 2 * (Style.settingsHeaderPadding + doneButton.width))
        text: root.title
        textStyle: Style.fontSettingsTitle
        tabularDigits: false
        elide: Text.ElideRight
    }

    // Measures the name of the page the back button leads to.
    Label {
        id: wanted

        visible: false
        text: root.backTitle
        textStyle: Style.fontSettingsBody
        tabularDigits: false
    }

    TextButton {
        id: backButton

        readonly property real room: root.side - 2 * padding - chevronSpace

        anchors.left: parent.left
        anchors.leftMargin: Style.settingsHeaderPadding
        anchors.verticalCenter: parent.verticalCenter
        visible: root.backTitle !== ""
        backChevron: true
        text: wanted.implicitWidth <= room ? root.backTitle : Texts.back
        onTapped: root.backRequested()
    }

    TextButton {
        id: doneButton

        anchors.right: parent.right
        anchors.rightMargin: Style.settingsHeaderPadding
        anchors.verticalCenter: parent.verticalCenter
        text: Texts.done
        textStyle: Style.fontSettingsTitle
        onTapped: root.closeRequested()
    }
}
