pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The question about a new version of Aludra (docs/updates.md):
// a box in the style of an iOS alert with three
// buttons below each other, "Heute Nacht installieren" (bold, the preferred one), "Jetzt
// installieren" and "Später". It stays until one of them is tapped: a tap beside it does nothing,
// and it has no time limit. The service asks (`device.update.question`) until a choice for that
// version is kept on the data area, so a restart does not ask again, and "Später" is asked about
// again only for the next new version. Only on the frame, never on the page for phone and
// computer, and never on a device of the old layout (the service asks nothing there).
// While the screen rests (night rest, switched off) the box waits under the black cover, like the
// question about place names: it shows when the screen is woken next, and it never wakes it.
Item {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    // True while the black cover of the night rest or of the power button lies over everything.
    property bool resting: false
    readonly property var question: serviceState.device.update?.question ?? null
    readonly property string version: question?.version ?? ""
    // The version answered here: the box closes at once, before the state knows of the answer.
    // An answer the service did not take asks again.
    property string answered: ""
    readonly property bool open: question !== null && answered !== version && !resting
    readonly property alias box: box
    readonly property alias tonightButton: tonightButton
    readonly property alias nowButton: nowButton
    readonly property alias laterButton: laterButton
    readonly property string title: Texts.updateQuestionTitle
    readonly property string text: Texts.updateQuestionText(question)

    function answer(moment: string) {
        const asked = version;
        answered = asked;
        // "now" without the charger is refused with the reason, which the stage shows as a hint:
        // the service has kept the night then, and asks no more.
        actions.post("/api/v2/update", {
            "action": moment
        }, null, () => root.answered = "");
    }

    visible: open

    Rectangle {
        anchors.fill: parent
        color: Style.colorScrim
    }

    // Every touch beside the box is taken and does nothing: only a button closes it.
    MouseArea {
        anchors.fill: parent
    }

    Rectangle {
        id: box

        anchors.centerIn: parent
        width: Style.dialogWidth
        height: text.y + text.implicitHeight + Style.dialogPaddingBottom + buttons.height
        radius: Style.radiusDialog
        color: Style.colorDialog
        opacity: root.open ? 1 : 0
        scale: root.open ? 1 : Style.dialogOpenScale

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
            width: box.width - 2 * Style.dialogPaddingSide
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: root.title
            textStyle: Style.fontDialogTitle
        }

        Label {
            id: text

            x: Style.dialogPaddingSide
            y: title.y + title.height + Style.dialogTitleGap
            width: title.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: root.text
            textStyle: Style.fontDialogText
        }

        Column {
            id: buttons

            anchors.bottom: parent.bottom

            DialogAnswer {
                id: tonightButton

                text: Texts.updateQuestionTonight
                textStyle: Style.fontDialogConfirm
                onTapped: root.answer("tonight")
            }

            DialogAnswer {
                id: nowButton

                text: Texts.updateQuestionNow
                onTapped: root.answer("now")
            }

            DialogAnswer {
                id: laterButton

                text: Texts.updateLater
                last: true
                onTapped: root.answer("later")
            }
        }
    }
}
