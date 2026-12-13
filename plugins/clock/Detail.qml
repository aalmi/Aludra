import QtQuick
import Frame

// The large clock: time with seconds beside it and the date below, centred in the large view.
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

    // A clock reads the same in every language: the seconds stay right of the time, also where
    // the frame is mirrored for a language written from right to left.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    readonly property ClockLook look: ClockLook {}

    Tick {
        id: tick

        period: root.look.msPerSecond
        active: root.active
    }

    Item {
        anchors.centerIn: parent
        width: parent.width
        height: time.height + root.look.dateTopLarge + date.height

        Label {
            id: time

            x: (parent.width - width - root.look.timeShiftLarge - root.look.timeRightPaddingLarge) / 2
            text: Texts.clockDigits(tick.now)
            textStyle: root.look.fontTimeLarge
        }

        // The half of the day ("AM") where the country counts twelve hours, above the seconds.
        Label {
            visible: text !== ""
            anchors.left: time.right
            anchors.leftMargin: root.look.secondsLeftLarge
            anchors.bottom: secondsLarge.top
            text: Texts.dayPeriod(tick.now)
            textStyle: root.look.fontSecondsLarge
            color: Style.colorTextSecondary
        }

        Label {
            id: secondsLarge

            anchors.left: time.right
            anchors.leftMargin: root.look.secondsLeftLarge
            anchors.bottom: time.bottom
            anchors.bottomMargin: root.look.secondsBottomLarge
            text: Texts.clockSeconds(tick.now)
            textStyle: root.look.fontSecondsLarge
            color: Style.colorTextSecondary
        }

        Label {
            id: date

            anchors.top: time.bottom
            anchors.topMargin: root.look.dateTopLarge
            anchors.horizontalCenter: parent.horizontalCenter
            text: Texts.longDate(tick.now)
            textStyle: root.look.fontDateLarge
        }
    }
}
