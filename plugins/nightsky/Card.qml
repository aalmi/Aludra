pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small card of the plugin: what the coming night promises (a meteor shower, aurora or both),
// each with its name and one sentence saying when and where to look. On most days of the year
// there is nothing, and the card is left out (`empty`). When something is ahead it is there from
// the afternoon before, and it reports itself (`urgent`) shortly before it begins, earlier where
// the frame would be resting by then. A narrow card (the bar of the portrait layout) uses short
// names and short sentences.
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

    readonly property NightskyLook look: NightskyLook {}
    readonly property NightskyWords words: NightskyWords {}
    readonly property NightskyModel sky: NightskyModel {
        content: root.content
        clockMs: tick.now
    }
    readonly property real contentWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property bool narrow: contentWidth <= look.narrowWidth
    // Two announcements in a low card: the heading goes and every sentence keeps to one line.
    readonly property bool tight: height < look.roomyHeight && sky.events.length > 1
    // Read by the frame: nothing to show right now, and something that should not wait.
    readonly property bool empty: !sky.shown
    readonly property bool urgent: sky.urgent
    // What a card outside the stack would ask for. In the stack the frame decides.
    readonly property real minimumWidth: look.cardMinWidth

    implicitWidth: look.cardWidth

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    Column {
        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.contentWidth
        spacing: root.look.labelBottom

        Label {
            visible: !root.tight
            width: parent.width
            elide: Text.ElideRight
            text: root.words.tonight
            textStyle: Style.fontCardLabel
            color: Style.colorTextSecondary
        }

        Column {
            width: parent.width
            spacing: root.look.eventGap

            Repeater {
                model: root.sky.shown ? root.sky.events : []

                Column {
                    id: entry

                    required property var modelData
                    readonly property bool running: root.sky.running(modelData)

                    width: root.contentWidth

                    Label {
                        width: parent.width
                        // A word longer than a narrow card is wide is broken rather than left hanging out.
                        wrapMode: Text.Wrap
                        maximumLineCount: root.tight ? 1 : root.look.nameMaxLines
                        elide: Text.ElideRight
                        tabularDigits: false
                        text: root.narrow ? root.words.shortName(entry.modelData) : root.words.name(entry.modelData)
                        textStyle: root.narrow ? root.look.fontNameNarrow : root.look.fontName
                    }

                    Label {
                        width: parent.width
                        wrapMode: Text.Wrap
                        maximumLineCount: root.tight ? 1 : root.look.sentenceMaxLines
                        elide: Text.ElideRight
                        tabularDigits: false
                        text: root.narrow ? root.words.narrowSentence(entry.modelData, entry.running) : root.tight ? root.words.shortSentence(entry.modelData, entry.running) : root.words.sentence(entry.modelData, entry.running)
                        textStyle: root.look.fontSentence
                        color: Style.colorTextSecondary
                    }
                }
            }
        }
    }
}
