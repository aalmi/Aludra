import QtQuick

// The small grey words around a settings group: a heading above it (`heading: true`, optionally
// with the waiting sign next to it) or a footnote below it (red as an error). Without text it is
// not there. The distance to what stands above is part of it.
Item {
    id: root

    property string text: ""
    property bool heading: false
    property bool failed: false
    property bool waiting: false
    readonly property bool present: text !== ""
    readonly property real above: heading ? Style.settingsGroupSpacing : Style.settingsNoteSpacing
    readonly property real below: heading ? Style.settingsNoteSpacing : 0

    implicitHeight: present ? above + Math.max(label.height, heading ? Style.settingsHeadingMinHeight : 0) + below : 0
    height: implicitHeight
    visible: present

    Label {
        id: label

        anchors.left: parent.left
        anchors.leftMargin: Style.settingsNoteInset
        y: root.above + (root.heading ? Math.max(0, Style.settingsHeadingMinHeight - height) / 2 : 0)
        width: Math.min(implicitWidth, root.width - 2 * Style.settingsNoteInset - (root.waiting ? spinner.width + Style.settingsHeadingGap : 0))
        text: root.text
        textStyle: root.heading ? Style.fontSettingsSecondary : Style.fontSettingsNote
        tabularDigits: false
        color: root.failed ? Style.colorDestructive : Style.colorTextSecondary
        wrapMode: Text.Wrap
    }

    Spinner {
        id: spinner

        objectName: "spinner"
        anchors.left: label.right
        anchors.leftMargin: Style.settingsHeadingGap
        anchors.verticalCenter: label.verticalCenter
        visible: root.waiting && root.present
    }
}
