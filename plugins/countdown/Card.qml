pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small card of the countdown plugin: the entry that is due today or comes next, large ("Noch 23
// Tage", "Heute 1000 Tage") with its name, and below it as many further entries as fit. On the
// day of an entry and on the day of a round number the card reports itself (`urgent`). A narrow
// card (the bar of the portrait layout) sets the number smaller and stacks what stood side by side.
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

    readonly property CountdownLook look: CountdownLook {}
    readonly property CountdownWords words: CountdownWords {}
    readonly property CountdownModel model: CountdownModel {
        content: root.content
    }
    readonly property real contentWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property bool narrow: contentWidth <= look.narrowWidth
    // {label, count, unit} of the entry shown large, null without one.
    readonly property var lead: model.lead === null ? null : words.lead(model.lead)
    // Read by the stack: today is the day of an entry or of a round number.
    readonly property bool urgent: model.dueToday
    // What a card outside the stack would ask for. In the stack the frame decides.
    readonly property real minimumWidth: look.cardMinWidth

    implicitWidth: look.cardWidth

    Column {
        id: head

        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.contentWidth
        visible: root.lead !== null

        Label {
            visible: text !== ""
            width: parent.width
            elide: Text.ElideRight
            text: root.lead?.label ?? ""
            textStyle: Style.fontCardLabel
            color: Style.colorTextSecondary
        }

        Item {
            width: parent.width
            height: Math.max(count.visible ? count.height : 0, unit.y + unit.height)

            Label {
                id: count

                visible: text !== ""
                anchors.left: parent.left
                text: root.lead?.count ?? ""
                textStyle: root.narrow ? root.look.fontCountNarrow : root.look.fontCount
            }

            Label {
                id: unit

                readonly property bool beside: count.visible && !root.narrow

                // Beside the number: on its baseline. In a narrow card: below it.
                anchors.left: beside ? count.right : parent.left
                anchors.leftMargin: beside ? root.look.unitGap : 0
                anchors.right: parent.right
                y: !count.visible ? 0 : beside ? Style.baseline(count.textStyle) - Style.baseline(textStyle) : count.height
                elide: Text.ElideRight
                text: root.lead?.unit ?? ""
                // Without a number the word takes its place ("Heute", "Morgen").
                textStyle: count.visible ? root.look.fontUnit : root.narrow ? root.look.fontWordNarrow : root.look.fontCount
            }
        }

        Label {
            width: parent.width
            topPadding: root.look.nameTop
            // A narrow card has the room below: the name may take a second line there.
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            maximumLineCount: root.look.nameMaxLines
            elide: Text.ElideRight
            text: root.model.lead?.name ?? ""
            textStyle: root.narrow ? root.look.fontNameNarrow : root.look.fontName
        }
    }

    Separator {
        visible: others.shownCount > 0
        x: others.x
        y: others.y
        width: others.width
    }

    RowList {
        id: others

        objectName: "others"
        x: Style.cardPaddingHorizontal
        anchors.top: head.bottom
        anchors.topMargin: root.look.cardListTop
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Style.cardPaddingVertical
        width: root.contentWidth
        limit: root.look.cardRowsMost

        Repeater {
            model: root.model.entries.slice(1, 1 + root.look.cardRowsMost)

            CountdownRow {
                required property var modelData

                metrics: root.look.rowCard
                stacked: root.narrow
                quietValue: !modelData.due
                title: modelData.name
                value: root.words.distance(modelData)
            }
        }
    }
}
