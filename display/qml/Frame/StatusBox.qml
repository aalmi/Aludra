import QtQuick

// The centred words of a page that has nothing to list yet: a hint, "nothing found", an error,
// or the waiting sign with a word. Without text it is not there.
Item {
    id: root

    property string title: ""
    property string text: ""
    property bool waiting: false
    property bool failed: false
    readonly property bool present: text !== "" || title !== ""

    implicitHeight: present ? column.height + Style.statusPaddingTop + Style.statusPaddingBottom : 0
    height: implicitHeight
    visible: present

    Column {
        id: column

        x: Style.statusPaddingSide
        y: Style.statusPaddingTop
        width: parent.width - 2 * Style.statusPaddingSide
        spacing: Style.statusSpacing

        Spinner {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: root.waiting
        }

        Label {
            width: parent.width
            visible: root.title !== ""
            text: root.title
            textStyle: Style.fontStatusTitle
            tabularDigits: false
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
        }

        Label {
            width: parent.width
            visible: root.text !== ""
            text: root.text
            textStyle: Style.fontStatus
            tabularDigits: false
            color: root.failed ? Style.colorDestructive : Style.colorTextSecondary
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
        }
    }
}
