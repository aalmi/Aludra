import QtQuick
import Frame

// Small card "Erde jetzt": the globe as it is lit right now, turned to the place of the frame,
// and beside it whether it is day or night there and when the sun next rises or sets. A narrow
// card shows the globe on top and the words below it. Without a place the globe stays and a
// line says what lies below the sun. Nothing moves: the picture changes once a minute.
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

    readonly property EarthLook look: EarthLook {}
    readonly property EarthWords words: EarthWords {}
    readonly property EarthRegions regions: EarthRegions {}
    readonly property EarthModel earth: EarthModel {
        content: root.content
        context: root.context
        now: tick.now
    }
    readonly property real innerWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property real innerHeight: height - 2 * look.cardPaddingVertical
    readonly property bool narrow: innerWidth < look.narrowBelow
    readonly property real globeSize: Math.max(0, narrow ? Math.min(innerWidth, innerHeight - lines.height - look.narrowGap) : Math.min(innerHeight, innerWidth * look.globeShare))
    // The centred words of the narrow card may come closer to its sides than the globe does.
    readonly property real linesInset: narrow ? look.narrowLinesInset : Style.cardPaddingHorizontal
    readonly property real linesWidth: narrow ? width - 2 * linesInset : innerWidth - globeSize - look.cardColumnGap
    readonly property int alignment: narrow ? Text.AlignHCenter : Text.AlignLeft

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    Column {
        id: lines

        // Anchored, not placed: in a language written from right to left the words stand
        // right and the globe left.
        anchors.left: parent.left
        anchors.leftMargin: root.linesInset
        y: root.narrow ? root.height - root.look.cardPaddingVertical - height : root.look.cardPaddingVertical
        width: root.linesWidth

        Label {
            width: parent.width
            horizontalAlignment: root.alignment
            elide: Text.ElideRight
            visible: !root.narrow
            text: root.words.title
            textStyle: Style.fontCardLabel
            color: Style.colorTextSecondary
        }

        Label {
            width: parent.width
            horizontalAlignment: root.alignment
            elide: Text.ElideRight
            visible: text !== ""
            text: root.words.state(root.earth.state)
            textStyle: root.look.fontState
        }

        Label {
            width: parent.width
            horizontalAlignment: root.alignment
            wrapMode: Text.Wrap
            visible: !root.earth.placeKnown && root.earth.sunKnown
            text: root.earth.sunKnown ? root.words.sunAboveShort(root.regions.regionAt(root.earth.sunLatitude, root.earth.sunLongitude)) : ""
            textStyle: root.look.fontHint
            color: Style.colorTextSecondary
        }

        // The narrow card has no room for the large time: one quiet line instead.
        Label {
            width: parent.width
            horizontalAlignment: root.alignment
            elide: Text.ElideRight
            visible: root.narrow && root.earth.nextSunEvent !== null
            text: root.words.eventLine(root.earth.nextSunEvent)
            textStyle: root.look.fontHint
            color: Style.colorTextSecondary
        }
    }

    Column {
        id: next

        visible: root.earth.nextSunEvent !== null && !root.narrow
        anchors.left: parent.left
        anchors.leftMargin: Style.cardPaddingHorizontal
        y: root.height - root.look.cardPaddingVertical - height
        width: root.linesWidth

        Label {
            width: parent.width
            elide: Text.ElideRight
            text: root.words.eventLabel(root.earth.nextSunEvent)
            textStyle: root.look.fontEventLabel
            color: Style.colorTextSecondary
        }

        Label {
            width: parent.width
            elide: Text.ElideRight
            text: root.words.eventTime(root.earth.nextSunEvent)
            textStyle: root.look.fontEventTime
        }
    }

    EarthGlobe {
        objectName: "globe"
        anchors.horizontalCenter: root.narrow ? parent.horizontalCenter : undefined
        anchors.right: root.narrow ? undefined : parent.right
        anchors.rightMargin: Style.cardPaddingHorizontal
        y: root.narrow ? root.look.cardPaddingVertical + (lines.y - root.look.narrowGap - root.look.cardPaddingVertical - height) / 2 : (root.height - height) / 2
        width: root.globeSize
        height: root.globeSize
        look: root.look
        earth: root.earth
        markSize: root.look.markSizeCard
        mapSourceSize: root.look.mapSmall
    }
}
