pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The choice of the language at the first start: a box
// like the question about a new version, with one answer per language, each named in its own
// words, so that whoever reads none of the others finds theirs. The service asks
// (`language.ask`) until a language has been chosen once, here, on the page for phone and
// computer or in the settings. A tap beside the box does nothing.
// While the screen rests (night rest, switched off) the box waits under the black cover.
Item {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    // True while the black cover of the night rest or of the power button lies over everything.
    property bool resting: false
    readonly property bool asked: serviceState.language?.ask === true
    readonly property var languages: serviceState.language?.available ?? []
    // Answered here: closed at once, before the state says that nobody is asked any more. An
    // answer the service did not take asks again.
    property bool answered: false
    readonly property bool open: asked && !answered && !resting && languages.length > 0
    readonly property alias box: box

    function answer(code: string) {
        answered = true;
        actions.post("/api/v2/settings", {
            "language": code
        }, null, () => root.answered = false);
    }

    onAskedChanged: {
        if (!asked)
            answered = false;
    }

    visible: open

    Rectangle {
        anchors.fill: parent
        color: Style.colorScrim
    }

    // Every touch beside the box is taken and does nothing: only a language closes it.
    MouseArea {
        anchors.fill: parent
    }

    Rectangle {
        id: box

        anchors.centerIn: parent
        width: Style.dialogWidth
        height: text.y + text.implicitHeight + Style.dialogPaddingBottom + answers.height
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
            text: Texts.languageQuestionTitle
            textStyle: Style.fontDialogTitle
        }

        Label {
            id: text

            x: Style.dialogPaddingSide
            y: title.y + title.height + Style.dialogTitleGap
            width: title.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: Texts.languageQuestionText
            textStyle: Style.fontDialogText
        }

        Column {
            id: answers

            anchors.bottom: parent.bottom

            Repeater {
                model: root.languages

                DialogAnswer {
                    required property var modelData
                    required property int index

                    objectName: "language:" + modelData.code
                    text: modelData.name
                    textStyle: modelData.code === Texts.language ? Style.fontDialogConfirm : Style.fontDialogButton
                    last: index === root.languages.length - 1
                    onTapped: root.answer(modelData.code)
                }
            }
        }
    }
}
