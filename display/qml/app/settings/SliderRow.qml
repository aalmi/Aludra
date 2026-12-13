import QtQuick
import Frame

// A row of a settings group that is a slider, with a word or a sun at either end.
Item {
    id: root

    property alias steps: slider.steps
    property alias position: slider.position
    readonly property alias slider: slider
    property string lowText: ""
    property string highText: ""
    // Suns instead of words (brightness).
    property bool suns: false

    // False: the row is left out of its list.
    property bool present: true

    signal moved(position: int)

    implicitHeight: !present ? 0 : Math.max(Style.settingsRowMinHeight, slider.implicitHeight + 2 * Style.settingsRowPaddingVertical)

    Item {
        id: low

        anchors.left: parent.left
        anchors.leftMargin: Style.settingsRowPaddingHorizontal
        anchors.verticalCenter: parent.verticalCenter
        width: root.suns ? Style.sliderEndIconSmall : lowLabel.implicitWidth
        height: parent.height

        Label {
            id: lowLabel

            anchors.centerIn: parent
            visible: !root.suns
            text: root.lowText
            textStyle: Style.fontSettingsSecondary
            color: Style.colorTextSecondary
        }

        Icon {
            anchors.centerIn: parent
            visible: root.suns
            path: Symbols.sunSmall
            size: Style.sliderEndIconSmall
            strokeWidth: Style.settingsSymbolStroke
            color: Style.colorTextSecondary
        }
    }

    Slider {
        id: slider

        anchors.left: low.right
        anchors.leftMargin: Style.settingsRowSpacing
        anchors.right: high.left
        anchors.rightMargin: Style.settingsRowSpacing
        anchors.verticalCenter: parent.verticalCenter
        height: implicitHeight
        onMoved: position => root.moved(position)
    }

    Item {
        id: high

        anchors.right: parent.right
        anchors.rightMargin: Style.settingsRowPaddingHorizontal
        anchors.verticalCenter: parent.verticalCenter
        width: root.suns ? Style.sliderEndIconLarge : highLabel.implicitWidth
        height: parent.height

        Label {
            id: highLabel

            anchors.centerIn: parent
            visible: !root.suns
            text: root.highText
            textStyle: Style.fontSettingsSecondary
            color: Style.colorTextSecondary
        }

        Icon {
            anchors.centerIn: parent
            visible: root.suns
            path: Symbols.sunLarge
            size: Style.sliderEndIconLarge
            strokeWidth: Style.settingsSymbolStroke
            color: Style.colorTextSecondary
        }
    }
}
