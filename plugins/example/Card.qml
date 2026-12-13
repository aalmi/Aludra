import QtQuick
import Frame

// Small card of the example plugin: a heading, the number of days (or weeks) until the chosen
// day, its name and its date. A narrow card (the bar of the portrait layout) sets the number
// smaller. A narrow or a low card leaves the date out.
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

    readonly property ExampleLook look: ExampleLook {}
    readonly property ExampleWords words: ExampleWords {}
    readonly property ExampleModel model: ExampleModel {
        content: root.content
        settings: root.settings
    }
    readonly property real contentWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property bool narrow: contentWidth <= look.narrowWidth
    readonly property bool withDate: !narrow && height >= look.heightWithDate
    readonly property int days: model.chosen?.days ?? 0
    // What a card outside the stack would ask for. In the stack the frame decides.
    readonly property real minimumWidth: look.cardMinWidth

    implicitWidth: look.cardWidth

    Column {
        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.contentWidth
        visible: root.model.chosen !== null

        Label {
            visible: text !== ""
            width: parent.width
            elide: Text.ElideRight
            text: root.model.heading || root.words.heading(root.days)
            textStyle: Style.fontCardLabel
            color: Style.colorTextSecondary
        }

        Row {
            spacing: root.look.unitGap

            Label {
                id: count

                visible: text !== ""
                text: root.words.count(root.days, root.model.unit, root.look.daysPerWeek)
                textStyle: root.narrow ? root.look.fontCountNarrow : root.look.fontCount
            }

            Label {
                // On the baseline of the number next to it.
                y: count.visible ? Style.baseline(count.textStyle) - Style.baseline(textStyle) : 0
                text: root.words.unitWord(root.days, root.model.unit, root.look.daysPerWeek)
                textStyle: count.visible ? root.look.fontUnit : count.textStyle
            }
        }

        Label {
            width: parent.width
            topPadding: root.look.nameTop
            // A narrow card has the room below: the name may take a second line there.
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            maximumLineCount: root.look.nameMaxLines
            elide: Text.ElideRight
            text: root.words.target(root.model.chosen?.name ?? "", root.days)
            textStyle: root.look.fontName
        }

        Label {
            visible: root.withDate
            width: parent.width
            elide: Text.ElideRight
            text: root.model.chosen ? root.words.date(root.model.chosen.dateMs, root.model.withWeekday) : ""
            textStyle: root.look.fontDate
            color: Style.colorTextSecondary
        }
    }
}
