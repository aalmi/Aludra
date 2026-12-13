import QtQuick
import Frame

// Large view "Erde jetzt": the globe as it is lit right now, turned to the place of the frame,
// and below it whether it is day or night there, what lies below the sun, and when the sun next
// rises or sets. Fingers turn and zoom the globe (EarthViewport). After they let go it goes back
// to the place. It stands still otherwise, unless the owner switched on the slow turn.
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
    property bool controls: false

    readonly property EarthLook look: EarthLook {}
    readonly property EarthWords words: EarthWords {}
    readonly property EarthRegions regions: EarthRegions {}
    readonly property EarthModel earth: EarthModel {
        content: root.content
        context: root.context
        now: tick.now
    }
    readonly property alias viewport: viewport
    readonly property alias globe: viewport.globe

    // The border between day and night moves once a minute.
    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    Item {
        id: body

        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft

        Column {
            id: header

            width: parent.width

            Label {
                text: root.words.title
                textStyle: Style.fontLargeTitle
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                visible: text !== ""
                text: root.earth.placeName
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        EarthViewport {
            id: viewport

            y: header.height + root.look.globeTop
            width: parent.width
            height: Math.max(0, lines.y - root.look.globeBottom - y)
            look: root.look
            earth: root.earth
            active: root.active
            drift: root.settings?.turn === true
        }

        Column {
            id: lines

            y: credit.y - root.look.linesBottom - height
            width: parent.width

            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                tabularDigits: false
                text: root.earth.placeKnown ? root.words.stateSentence(root.earth.state) : root.words.noPlace
                textStyle: root.earth.placeKnown ? root.look.fontStateLarge : root.look.fontLineLarge
                color: root.earth.placeKnown ? Style.colorTextPrimary : Style.colorTextSecondary
                visible: text !== ""
            }

            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                tabularDigits: false
                visible: root.earth.sunKnown
                text: root.earth.sunKnown ? root.words.sunAbove(root.regions.regionAt(root.earth.sunLatitude, root.earth.sunLongitude)) : ""
                textStyle: root.look.fontLineLarge
                color: Style.colorTextSecondary
            }

            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                text: root.words.nextSentence(root.earth.nextSunEvent, root.earth.state)
                textStyle: root.look.fontLineLarge
                color: Style.colorTextSecondary
                visible: text !== ""
            }
        }

        Credit {
            id: credit

            anchors.bottom: parent.bottom
            anchors.right: parent.right
            anchors.rightMargin: root.look.creditRightPadding
            width: Math.min(implicitWidth, parent.width - root.look.creditRightPadding)
            text: root.words.credit
        }
    }
}
