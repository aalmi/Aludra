import QtQuick
import Frame

// Large view of the waste collection: street and place, and up to seven of the next dates. While
// no date lies ahead, a sentence instead.
Item {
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

    Item {
        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft

        Column {
            id: header

            width: parent.width

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.words.title
                textStyle: Style.fontLargeTitle
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.words.address(root.waste.street, root.waste.place)
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        Label {
            visible: root.waste.pickups.length === 0
            anchors.top: header.bottom
            anchors.topMargin: root.look.listTopLarge
            width: parent.width
            wrapMode: Text.Wrap
            text: root.words.withoutDates(root.waste.delivered)
            textStyle: Style.fontLargeSubtitle
            color: Style.colorTextSecondary
        }

        WasteRows {
            anchors.top: header.bottom
            anchors.topMargin: root.look.listTopLarge
            anchors.bottom: parent.bottom
            width: parent.width
            metrics: root.look.rowLarge
            pickups: root.waste.pickups
            now: tick.now
        }
    }
}
