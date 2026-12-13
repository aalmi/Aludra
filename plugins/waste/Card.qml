import QtQuick
import Frame

// Small card of the waste collection: the title and the next dates that fit. While no date lies
// ahead, a sentence instead.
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

    readonly property WasteLook look: WasteLook {}
    readonly property WasteWords words: WasteWords {}
    readonly property WasteModel waste: WasteModel {
        content: root.content
        settings: root.settings
        fallbackColor: root.look.colorKindFallback
        unnamedKind: root.words.unnamedKind
        now: tick.now
    }

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    Label {
        id: title

        x: root.look.cardPaddingHorizontal
        y: root.look.cardPaddingVertical
        width: root.width - 2 * root.look.cardPaddingHorizontal
        elide: Text.ElideRight
        text: root.words.title
        textStyle: Style.fontCardLabel
        color: Style.colorTextSecondary
    }

    Label {
        visible: root.waste.pickups.length === 0
        x: root.look.cardPaddingHorizontal
        anchors.top: title.bottom
        anchors.topMargin: root.look.cardHintTop
        width: root.width - 2 * root.look.cardPaddingHorizontal
        // A word longer than a narrow card is wide is broken rather than left hanging out.
        wrapMode: Text.Wrap
        text: root.words.withoutDates(root.waste.delivered)
        textStyle: Style.fontCardHint
        color: Style.colorTextSecondary
    }

    WasteRows {
        x: root.look.cardPaddingHorizontal
        anchors.top: title.bottom
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.look.cardPaddingVertical
        width: root.width - 2 * root.look.cardPaddingHorizontal
        metrics: root.look.rowSmall
        pickups: root.waste.pickups
        now: tick.now
    }
}
