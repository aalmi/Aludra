import QtQuick
import Frame

// A row of a settings group that is a field to type into, with an optional word in front of it.
Item {
    id: root

    property string label: ""
    readonly property alias field: field

    implicitHeight: Math.max(Style.settingsRowMinHeight, field.implicitHeight + 2 * Style.settingsRowPaddingVertical)

    Label {
        id: word

        anchors.left: parent.left
        anchors.leftMargin: Style.settingsRowPaddingHorizontal
        anchors.verticalCenter: parent.verticalCenter
        width: Math.max(Style.inputLabelWidth, implicitWidth)
        visible: root.label !== ""
        text: root.label
        textStyle: Style.fontSettingsBody
        tabularDigits: false
    }

    InputField {
        id: field

        anchors.left: word.visible ? word.right : parent.left
        anchors.leftMargin: word.visible ? Style.settingsRowSpacing : Style.settingsRowPaddingHorizontal
        anchors.right: parent.right
        anchors.rightMargin: Style.settingsRowPaddingHorizontal
        anchors.verticalCenter: parent.verticalCenter
    }
}
