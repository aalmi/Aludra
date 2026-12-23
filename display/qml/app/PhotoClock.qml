import QtQuick
import Frame

// The time over the photo while the photos use the whole screen. Changes once a minute and rests
// while it is not to be seen.
Item {
    id: root

    readonly property alias text: time.text
    readonly property alias tick: tick

    width: face.width
    height: face.height

    Tick {
        id: tick

        period: Style.msPerMinute
        active: root.visible
    }

    // A clock reads the same in every language, also where the frame is mirrored.
    Item {
        LayoutMirroring.enabled: false
        LayoutMirroring.childrenInherit: true
        anchors.fill: parent

        TextShadow {
            source: face
            color: Style.colorPhotoClockGlow
        }

        TextShadow {
            source: face
            blur: Style.captionShadowBlur
            offsetY: Style.captionShadowOffset
            color: Style.colorCaptionShadow
        }

        Item {
            id: face

            width: halfOfDay.visible ? halfOfDay.x + halfOfDay.width : time.width
            height: time.height

            Label {
                id: time

                text: Texts.clockDigits(tick.now)
                textStyle: Style.fontPhotoClock
                style: Device.shadersAvailable ? Text.Normal : Text.Raised
                styleColor: Style.colorCaptionShadow
            }

            Label {
                id: halfOfDay

                visible: text !== ""
                x: time.width + Style.photoClockHalfGap
                anchors.baseline: time.baseline
                text: Texts.dayPeriod(tick.now)
                textStyle: Style.fontPhotoClockHalf
                style: Device.shadersAvailable ? Text.Normal : Text.Raised
                styleColor: Style.colorCaptionShadow
            }
        }
    }
}
