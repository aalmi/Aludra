import QtQuick

// The field of a search page: a filled box with a magnifier and the text, and the word "Suchen"
// next to it. `searchRequested` comes from that word and from the blue key of the keyboard. A
// field that filters while typing (`withButton: false`) has no word, takes the whole width, and
// its blue key says "Fertig".
Item {
    id: root

    property alias placeholder: field.placeholder
    property bool withButton: true
    // What a screen reader calls the field. Without it the placeholder.
    property string label: ""
    readonly property alias text: field.text
    readonly property alias field: field
    readonly property alias button: button

    signal edited
    signal searchRequested

    implicitHeight: Style.searchFieldTop + Style.searchFieldHeight
    height: implicitHeight

    Rectangle {
        anchors.left: parent.left
        y: Style.searchFieldTop
        width: root.withButton ? parent.width - button.width - Style.searchButtonGap : parent.width
        height: Style.searchFieldHeight
        radius: Style.radiusSearchField
        color: Style.colorCardBackground
        border.width: field.active ? Style.searchFieldRing : 0
        border.color: Style.colorAccent

        Icon {
            id: magnifier

            anchors.left: parent.left
            anchors.leftMargin: Style.searchFieldPadding
            anchors.verticalCenter: parent.verticalCenter
            path: Symbols.magnifier
            size: Style.searchFieldIconSize
            color: Style.colorTextSecondary
        }

        InputField {
            id: field

            anchors.left: magnifier.right
            anchors.leftMargin: Style.searchFieldIconGap
            anchors.right: parent.right
            anchors.rightMargin: Style.searchFieldPadding
            anchors.verticalCenter: parent.verticalCenter
            // A field that filters while typing has nothing to send: its blue key only puts
            // the keyboard away.
            actionLabel: root.withButton ? Texts.search : Texts.done
            Accessible.role: Accessible.EditableText
            Accessible.name: root.label === "" ? root.placeholder : root.label
            maximumLength: 80
            onEdited: root.edited()
            onSubmitted: root.searchRequested()
        }
    }

    TextButton {
        id: button

        anchors.right: parent.right
        y: Style.searchFieldTop
        visible: root.withButton
        text: Texts.search
        padding: Style.searchButtonPadding
        onTapped: root.searchRequested()
    }
}
