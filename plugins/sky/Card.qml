pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small card "Sonne und Mond": the four times on the left, the turning moon on the right. A
// narrow card shows the moon on top and below it sunrise and sunset in one line. The times of the
// moon are then left to the large view. Without a place, or on a day the sun does not rise or set
// (polar day and night), a sentence stands instead of the times, and the moon stays.
Card {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    readonly property SkyLook look: SkyLook {}
    readonly property SkyWords words: SkyWords {}
    readonly property SkyModel sky: SkyModel {
        content: root.content
        context: root.context
    }
    readonly property real innerWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property real innerHeight: height - 2 * look.cardPaddingVertical
    readonly property bool narrow: innerWidth < look.narrowBelow
    readonly property var rows: [row(words.sunrise, sky.sunrise, false), row(words.sunset, sky.sunset, false), row(words.moonrise, sky.moon.rise, true), row(words.moonset, sky.moon.set, false)]
    // The column of the names fits the longest one of the language, from its usual width up to
    // a share of the card. A name longer than that is cut short.
    readonly property real labelColumn: Math.min(innerWidth * look.labelShareMax, Math.max(look.labelWidth, Math.ceil(labelSizes.widest)))
    readonly property real rowBox: look.fontValue.size * look.fontValue.lineHeight
    readonly property real dividerBox: look.dividerPadding + Style.lineWidth
    // What stands beside the moon, or below it in the narrow card: the times, or the sentence
    // without a place.
    readonly property Item companion: !sky.sunKnown ? hint : narrow ? sun : times

    function row(label: string, time: real, divider: bool): var {
        return {
            "label": label,
            "value": words.time(time),
            "divider": divider
        };
    }

    // The names of the rows once more, unseen: their widths give the width of their column.
    Item {
        id: labelSizes

        readonly property real widest: {
            let found = 0;
            for (const child of children)
                found = Math.max(found, child.implicitWidth);
            return found;
        }

        visible: false

        Repeater {
            model: root.rows

            Label {
                required property var modelData

                text: modelData.label
                textStyle: root.look.fontLabel
            }
        }
    }

    Column {
        id: times

        visible: root.sky.sunKnown && !root.narrow
        // Anchored, not placed: in a language written from right to left the times stand
        // right and the moon left.
        anchors.left: parent.left
        anchors.leftMargin: Style.cardPaddingHorizontal
        y: root.look.cardPaddingVertical
        height: root.innerHeight
        spacing: (height - root.rows.length * root.rowBox - root.dividerBox) / (root.rows.length - 1)

        Repeater {
            model: root.rows

            Item {
                id: line

                required property var modelData

                width: root.labelColumn + root.look.rowGap + value.implicitWidth
                height: root.rowBox + (modelData.divider ? root.dividerBox : 0)

                Separator {
                    visible: line.modelData.divider
                    width: times.width
                }

                Label {
                    anchors.left: parent.left
                    anchors.baseline: value.baseline
                    width: root.labelColumn
                    elide: Text.ElideRight
                    text: line.modelData.label
                    textStyle: root.look.fontLabel
                    color: Style.colorTextSecondary
                }

                Label {
                    id: value

                    anchors.left: parent.left
                    anchors.leftMargin: root.labelColumn + root.look.rowGap
                    anchors.bottom: parent.bottom
                    text: line.modelData.value
                    textStyle: root.look.fontValue
                }
            }
        }
    }

    Column {
        id: sun

        visible: root.sky.sunKnown && root.narrow
        x: Style.cardPaddingHorizontal
        y: root.height - root.look.cardPaddingVertical - height
        width: root.innerWidth

        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.words.sun
            textStyle: root.look.fontLabel
            color: Style.colorTextSecondary
        }

        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.words.fromTo(root.sky.sunrise, root.sky.sunset)
            textStyle: root.look.fontValueNarrow
        }
    }

    Label {
        id: hint

        visible: !root.sky.sunKnown
        anchors.left: parent.left
        anchors.leftMargin: Style.cardPaddingHorizontal
        y: root.narrow ? root.height - root.look.cardPaddingVertical - height : root.look.cardPaddingVertical
        width: root.narrow ? root.innerWidth : (root.innerWidth - root.look.cardColumnGap) / 2
        // A word longer than a narrow card is wide is broken rather than left hanging out.
        wrapMode: Text.Wrap
        text: root.words.withoutSunTimes(root.sky.placeKnown, root.sky.polar)
        textStyle: Style.fontCardHint
        color: Style.colorTextSecondary
    }

    Separator {
        visible: root.narrow
        x: Style.cardPaddingHorizontal
        y: root.companion.y - root.dividerBox
        width: root.innerWidth
    }

    Item {
        id: moonColumn

        // Below the moon in a narrow card the sentence leaves no room for the name of the phase.
        readonly property bool labelled: !root.narrow || root.sky.sunKnown
        readonly property real labelsHeight: labelled ? root.look.moonBottomGap + phase.height + percent.height : 0
        readonly property real discSize: Math.max(0, Math.min(width, height - labelsHeight))

        anchors.right: parent.right
        anchors.rightMargin: Style.cardPaddingHorizontal
        y: root.look.cardPaddingVertical
        width: root.narrow ? root.innerWidth : root.innerWidth - root.companion.width - root.look.cardColumnGap
        height: root.narrow ? root.companion.y - root.dividerBox - root.look.dividerPadding - y : root.innerHeight

        Column {
            anchors.centerIn: parent
            width: parent.width

            MoonSphere {
                objectName: "moonSphere"
                anchors.horizontalCenter: parent.horizontalCenter
                width: moonColumn.discSize
                height: moonColumn.discSize
                look: root.look
                phaseDegrees: root.sky.moon.phaseAngle
                southern: root.sky.southern
                turning: root.active
                stepMs: root.look.moonStepCardMs
            }

            Item {
                visible: moonColumn.labelled
                width: parent.width
                height: root.look.moonBottomGap
            }

            Label {
                id: phase

                visible: moonColumn.labelled
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: root.words.phase(root.sky.moon.phaseAngle)
                textStyle: root.look.fontPhase
            }

            Label {
                id: percent

                visible: moonColumn.labelled
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: root.words.percent(root.sky.moon.illumination)
                textStyle: root.look.fontPercent
                color: Style.colorTextSecondary
            }
        }
    }
}
