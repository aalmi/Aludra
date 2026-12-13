import QtQuick
import Frame

// A question in a box in the middle of the screen, above everything else:
// title, a large figure if there is one, text, "Abbrechen" on the left
// and the confirmation on the right, the other way round in a layout from right to left (without
// a confirmation "Abbrechen" alone). The dimming
// behind the box takes every touch. A tap beside the box cancels. Appears softly and disappears
// at once. Who uses it decides what the answers do and when it closes.
Item {
    id: root

    property bool open: false
    property string title: ""
    // Empty: nothing between title and text. Otherwise shown large (the pairing code).
    property string figure: ""
    // Shown in the middle under the figure (the countdown of the pairing code). Null: nothing.
    property Component detail: null
    // Empty: no text under the title.
    property string text: ""
    // Empty: no confirmation, "Abbrechen" takes the whole width.
    property string confirmLabel: ""
    // The answer on the left: "Abbrechen", or the "no" of a question that has two answers.
    property string cancelLabel: Texts.cancel
    // For everything that deletes or switches off: the confirmation in the warning colour.
    property bool destructive: false
    // False once there is nothing left to answer: the buttons go and only the title speaks.
    property bool answerable: true
    readonly property alias box: box
    readonly property alias cancelButton: cancelButton
    readonly property alias confirmButton: confirmButton
    readonly property alias detailItem: detailLoader.item
    readonly property bool mirrored: LayoutMirroring.enabled

    signal confirmed
    signal cancelled

    component Appear: NumberAnimation {
        duration: Style.durationCalm
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }

    component AnswerButton: Item {
        id: button

        property string text: ""
        property var textStyle: Style.fontDialogButton
        property color textColor: Style.colorAccent
        property alias bottomLeftRadius: fill.bottomLeftRadius
        property alias bottomRightRadius: fill.bottomRightRadius

        signal tapped

        width: Style.dialogWidth / 2
        height: Style.dialogButtonHeight

        Rectangle {
            id: fill

            anchors.fill: parent
            color: touch.held ? Style.colorOverlayPressed : Style.colorTransparent
        }

        Label {
            anchors.centerIn: parent
            text: button.text
            textStyle: button.textStyle
            color: button.textColor
        }

        TouchArea {
            id: touch

            anchors.fill: parent
            onTapped: button.tapped()
        }
    }

    visible: open

    Rectangle {
        anchors.fill: parent
        color: Style.colorScrim
        opacity: root.open ? 1 : 0

        Behavior on opacity {
            enabled: root.open

            NumberAnimation {
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingOut
            }
        }
    }

    TouchArea {
        anchors.fill: parent
        onTapped: {
            if (root.answerable)
                root.cancelled();
        }
    }

    Rectangle {
        id: box

        anchors.centerIn: parent
        width: Style.dialogWidth
        // The text counts by its natural height: binding its own `height` to it looped in the layout of Text.
        height: text.y + (text.visible ? text.implicitHeight : 0) + Style.dialogPaddingBottom + (root.answerable ? answers.height : 0)
        radius: Style.radiusDialog
        color: Style.colorDialog
        opacity: root.open ? 1 : 0
        scale: root.open ? 1 : Style.dialogOpenScale

        Behavior on opacity {
            enabled: root.open

            Appear {}
        }

        Behavior on scale {
            enabled: root.open

            Appear {}
        }

        // A touch on the box itself is not a tap beside it.
        MouseArea {
            anchors.fill: parent
        }

        Label {
            id: title

            x: Style.dialogPaddingSide
            y: Style.dialogPaddingTop
            width: box.width - 2 * Style.dialogPaddingSide
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: root.title
            textStyle: Style.fontDialogTitle
        }

        Label {
            id: figure

            objectName: "figure"
            x: Style.dialogPaddingSide
            y: title.y + title.height + Style.dialogFigureGap
            width: title.width
            visible: root.figure !== ""
            horizontalAlignment: Text.AlignHCenter
            text: root.figure
            textStyle: Style.fontDialogFigure
        }

        Loader {
            id: detailLoader

            anchors.horizontalCenter: parent.horizontalCenter
            y: figure.y + figure.height + Style.dialogDetailGap
            active: root.detail !== null
            visible: active
            sourceComponent: root.detail
        }

        Label {
            id: text

            x: Style.dialogPaddingSide
            y: detailLoader.visible ? detailLoader.y + detailLoader.height + Style.dialogDetailGap : (figure.visible ? figure.y + figure.height : title.y + title.height) + Style.dialogTitleGap
            width: title.width
            visible: root.text !== ""
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: root.text
            textStyle: Style.fontDialogText
        }

        Item {
            id: answers

            anchors.bottom: parent.bottom
            width: box.width
            height: Style.lineWidth + Style.dialogButtonHeight
            visible: root.answerable

            AnswerButton {
                id: cancelButton

                readonly property bool alone: root.confirmLabel === ""

                anchors.bottom: parent.bottom
                anchors.left: parent.left
                width: alone ? Style.dialogWidth : Style.dialogWidth / 2
                text: root.cancelLabel
                bottomLeftRadius: alone || !root.mirrored ? Style.radiusDialog : 0
                bottomRightRadius: alone || root.mirrored ? Style.radiusDialog : 0
                onTapped: root.cancelled()
            }

            AnswerButton {
                id: confirmButton

                anchors.bottom: parent.bottom
                anchors.right: parent.right
                visible: root.confirmLabel !== ""
                text: root.confirmLabel
                textStyle: Style.fontDialogConfirm
                textColor: root.destructive ? Style.colorDestructive : Style.colorAccent
                bottomLeftRadius: root.mirrored ? Style.radiusDialog : 0
                bottomRightRadius: root.mirrored ? 0 : Style.radiusDialog
                onTapped: root.confirmed()
            }

            Rectangle {
                width: parent.width
                height: Style.lineWidth
                color: Style.colorSeparator
            }

            Rectangle {
                anchors.left: confirmButton.left
                visible: confirmButton.visible
                width: Style.lineWidth
                height: parent.height
                color: Style.colorSeparator
            }
        }
    }
}
