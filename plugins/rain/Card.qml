import QtQuick
import Frame

// Small card of the rain radar: one sentence about the rain of the next hour ("Regen in 12
// Minuten"), how strong it gets, and below it the hour as calm bars. With the setting "only when
// rain is coming" the card is left out while the hour is dry, and it reports itself (`urgent`)
// when rain begins within the time the user set. A narrow card (the bar of the portrait layout)
// sets the sentence smaller. A low one shows the sentence and the bars alone.
Card {
    id: root

    // What the frame hands every display part (docs/plugins.md). It sets them, never the plugin.
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    readonly property RainLook look: RainLook {}
    readonly property RainWords words: RainWords {}
    readonly property RainModel rain: RainModel {
        content: root.content
        settings: root.settings
        look: root.look
        clockMs: tick.now
    }
    readonly property real contentWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property bool narrow: contentWidth <= look.narrowWidth
    readonly property bool roomy: height >= look.roomyHeight
    readonly property bool outdated: rain.state === "outdated"
    // Read by the frame: nothing to show right now, and something that should not wait.
    readonly property bool empty: rain.onlyRain && !rain.expectsRain
    readonly property bool urgent: rain.urgent
    // What a card outside the stack would ask for. In the stack the frame decides.
    readonly property real minimumWidth: look.cardMinWidth

    implicitWidth: look.cardWidth

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    Column {
        id: lines

        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.contentWidth

        Label {
            width: parent.width
            // A word longer than a narrow card is wide is broken rather than left hanging out.
            wrapMode: Text.Wrap
            maximumLineCount: root.look.sentenceMaxLines
            elide: Text.ElideRight
            tabularDigits: false
            text: root.words.sentence(root.rain.state, root.rain.minutes)
            textStyle: root.outdated ? Style.fontCardHint : root.narrow ? root.look.fontSentenceNarrow : root.look.fontSentence
            color: root.outdated ? Style.colorTextSecondary : Style.colorTextPrimary
        }

        Label {
            visible: root.roomy && text !== ""
            width: parent.width
            elide: Text.ElideRight
            text: root.words.strength(root.rain.strength)
            textStyle: root.look.fontDetail
            color: Style.colorTextSecondary
        }
    }

    RainChart {
        id: chart

        look: root.look
        rain: root.rain
        visible: !root.outdated && barsHeight >= root.look.chartMinHeight
        x: Style.cardPaddingHorizontal
        anchors.top: lines.bottom
        anchors.topMargin: root.look.chartTop
        width: root.contentWidth
        // As high as the card has room for, and no higher than bars read well.
        height: Math.min(root.look.chartMaxHeight + axisHeight, root.height - Style.cardPaddingVertical - y)
        withAxis: root.roomy
    }
}
