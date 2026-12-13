import QtQuick
import Frame

// One answer of a question box whose answers stand below each other, in the style of an iOS
// alert: a line above, the text in the accent colour, the lower corners round on the last one
// (UpdateQuestion, LanguageQuestion, CountryQuestion). It takes the focus of the keyboard and of a
// screen reader like a button.
Item {
    id: button

    property string text: ""
    property var textStyle: Style.fontDialogButton
    property bool last: false

    signal tapped

    width: Style.dialogWidth
    height: Style.lineWidth + Style.dialogButtonHeight
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: tapped()
    Keys.onReturnPressed: tapped()
    Keys.onSpacePressed: tapped()

    Rectangle {
        width: parent.width
        height: Style.lineWidth
        color: Style.colorSeparator
    }

    Rectangle {
        y: Style.lineWidth
        width: parent.width
        height: Style.dialogButtonHeight
        color: touch.held ? Style.colorOverlayPressed : Style.colorTransparent
        bottomLeftRadius: button.last ? Style.radiusDialog : 0
        bottomRightRadius: button.last ? Style.radiusDialog : 0
    }

    Label {
        objectName: "answerText"
        anchors.centerIn: parent
        anchors.verticalCenterOffset: Style.lineWidth / 2
        text: button.text
        textStyle: button.textStyle
        color: Style.colorAccent
    }

    TouchArea {
        id: touch

        anchors.fill: parent
        onTapped: button.tapped()
    }
}
