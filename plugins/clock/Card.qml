import QtQuick
import Frame

// The plain clock of the widget bar: date, time and small seconds (and above them the half of the
// day where the country counts twelve hours), no card behind it. At the top
// of a bar beside the photo it stands centred. Where the cards stand side by side (`inRow`) it is
// smaller, stands at the left at half height, and is as wide as time and seconds need.
// Changes once per second and rests while it is not in view. The seconds always show: the plain
// clock with small seconds is by design, not a setting.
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
    property bool inRow: false

    // A clock reads the same in every language: the seconds stay right of the time, also where
    // the frame is mirrored for a language written from right to left.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    // The clock stands in front of the cards of the bar, without a card of its own.
    readonly property string placement: "header"
    readonly property ClockLook look: ClockLook {}
    // The time with its letter spacing evened out, so that the date stands centred above it.
    readonly property real timeBox: time.width + (inRow ? look.timeRightPaddingInRow : look.timeRightPadding)
    readonly property real secondsRoom: look.secondsLeft + Math.max(secondsLabel.width, halfOfDay.visible ? halfOfDay.width : 0)
    // In a row a date wider than the time begins at the left edge, and the time stands centred below it.
    readonly property real timeLeftInRow: Math.max(0, (date.width - timeBox) / 2)

    implicitHeight: look.topPadding + block.height
    implicitWidth: timeLeftInRow + timeBox + secondsRoom

    Tick {
        id: tick

        period: root.look.msPerSecond
        active: root.active
    }

    Item {
        id: block

        // In a row the seconds stand inside the clock's own room. Otherwise they hang out to
        // the right so that the time stands centred.
        x: root.inRow ? root.timeLeftInRow : (root.width - root.timeBox) / 2
        y: root.inRow ? (root.height - height) / 2 : root.look.topPadding
        width: root.timeBox
        height: date.height + root.look.timeTop + time.height

        Label {
            id: date

            anchors.horizontalCenter: parent.horizontalCenter
            text: Texts.longDate(tick.now)
            textStyle: root.look.fontDate
        }

        Label {
            id: time

            anchors.top: date.bottom
            anchors.topMargin: root.look.timeTop
            text: Texts.clockDigits(tick.now)
            textStyle: root.inRow ? root.look.fontTimeInRow : root.look.fontTime
        }

        Label {
            id: halfOfDay

            visible: text !== ""
            anchors.left: parent.right
            anchors.leftMargin: root.look.secondsLeft
            anchors.bottom: secondsLabel.top
            text: Texts.dayPeriod(tick.now)
            textStyle: root.look.fontSeconds
            color: Style.colorTextSecondary
        }

        Label {
            id: secondsLabel

            anchors.left: parent.right
            anchors.leftMargin: root.look.secondsLeft
            anchors.bottom: time.bottom
            anchors.bottomMargin: root.look.secondsBottom
            text: Texts.clockSeconds(tick.now)
            textStyle: root.look.fontSeconds
            color: Style.colorTextSecondary
        }
    }
}
