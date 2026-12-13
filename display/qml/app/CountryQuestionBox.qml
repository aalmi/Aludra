pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The box of the question about the country (CountryQuestion): title and text, the countries to
// choose from with the suggestion first and in bold, and "Anderes Land". Where the countries do
// not fit on the screen, their list scrolls inside the box.
Rectangle {
    id: root

    // Whether the question is open: the box moves in.
    property bool open: false
    // [{code, name}] to choose from, the suggestion first, and its code ("" for none).
    property var offered: []
    property string suggested: ""
    // The height of the screen the box stands on.
    property real roomHeight: 0
    readonly property real answerHeight: Style.lineWidth + Style.dialogButtonHeight
    readonly property real fixedHeight: text.y + text.implicitHeight + Style.dialogPaddingBottom + answerHeight
    readonly property alias choices: choices
    readonly property alias other: other

    signal chosen(country: var)
    signal otherWanted

    // The suggestion takes the focus, the first answer without one.
    function focusSuggestion() {
        const first = column.children.find(child => child.objectName.startsWith("country:"));
        if (first !== undefined)
            first.forceActiveFocus();
    }

    // Only an open box answers: behind the question before a change, the key that confirms
    // that must not choose a country again. Opened, the suggestion takes the focus (once the box
    // is enabled again).
    onOpenChanged: {
        if (open)
            Qt.callLater(focusSuggestion);
    }
    enabled: open
    width: Style.dialogWidth
    height: fixedHeight + choices.height
    radius: Style.radiusDialog
    color: Style.colorDialog
    opacity: open ? 1 : 0
    scale: open ? 1 : Style.dialogOpenScale

    Behavior on opacity {
        enabled: root.open

        NumberAnimation {
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    Behavior on scale {
        enabled: root.open

        NumberAnimation {
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    Label {
        id: title

        x: Style.dialogPaddingSide
        y: Style.dialogPaddingTop
        width: root.width - 2 * Style.dialogPaddingSide
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: Texts.countryQuestion
        textStyle: Style.fontDialogTitle
    }

    Label {
        id: text

        x: Style.dialogPaddingSide
        y: title.y + title.height + Style.dialogTitleGap
        width: title.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: Texts.countryQuestionText
        textStyle: Style.fontDialogText
    }

    Flickable {
        id: choices

        y: text.y + text.implicitHeight + Style.dialogPaddingBottom
        width: root.width
        height: Math.max(0, Math.min(contentHeight, root.roomHeight - 2 * Style.dialogScreenMargin - root.fixedHeight))
        contentWidth: width
        contentHeight: column.height
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Column {
            id: column

            Repeater {
                model: root.offered

                DialogAnswer {
                    required property var modelData

                    objectName: "country:" + modelData.code
                    text: modelData.name
                    textStyle: modelData.code === root.suggested ? Style.fontDialogConfirm : Style.fontDialogButton
                    onTapped: root.chosen(modelData)
                }
            }
        }
    }

    DialogAnswer {
        id: other

        objectName: "otherCountry"
        anchors.top: choices.bottom
        text: Texts.countryOther
        last: true
        onTapped: root.otherWanted()
    }
}
