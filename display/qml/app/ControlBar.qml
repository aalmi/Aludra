pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The pill with the buttons of the slideshow: previous, pause, next, pin the photo, whole screen.
// It is only there after a tap on the photo (`shown`). In a layout from right to left the buttons
// run the other way and "previous" and "next" point the other way. Play keeps its direction.
Item {
    id: root

    property Slideshow slideshow
    property bool shown: false
    readonly property bool pinned: slideshow.pinned

    // Any of the buttons was used.
    signal used
    // `id` of the photo to keep standing, or null to let the slideshow run again.
    signal pinRequested(id: var)
    // Whether the photos are to use the whole screen.
    signal fullscreenRequested(on: bool)

    component BarButton: RoundButton {
        size: Style.controlBarButtonSize
        iconSize: Style.controlBarIconSize
        fill: Style.colorTransparent
        fillPressed: Style.colorOverlayPressed
        opacity: enabled ? 1 : Style.opacityControlBarDisabled
        onTapped: root.used()
    }

    width: pill.width
    height: pill.height
    opacity: shown ? 1 : 0
    visible: opacity > 0
    enabled: shown
    transform: Translate {
        y: root.shown ? 0 : Style.controlBarHiddenOffset

        Behavior on y {
            NumberAnimation {
                duration: Style.durationCalm
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }
        }
    }

    Behavior on opacity {
        NumberAnimation {
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingStandard
        }
    }

    Shadow {
        anchors.fill: pill
        radius: pill.radius
    }

    Rectangle {
        id: pill

        width: row.width + 2 * Style.controlBarPadding
        height: row.height + 2 * Style.controlBarPadding
        radius: height / 2
        color: Style.colorControlBar

        // Keeps touches between the buttons from reaching the photo underneath.
        MouseArea {
            anchors.fill: parent
        }

        Row {
            id: row

            x: Style.controlBarPadding
            y: Style.controlBarPadding
            spacing: Style.controlBarSpacing

            BarButton {
                iconPath: Symbols.previous
                iconMirrored: LayoutMirroring.enabled
                enabled: root.slideshow.canStep
                onTapped: root.slideshow.step(-1)
            }

            BarButton {
                iconPath: root.slideshow.paused ? Symbols.play : Symbols.pause
                enabled: !root.pinned
                onTapped: root.slideshow.paused = !root.slideshow.paused
            }

            BarButton {
                iconPath: Symbols.next
                iconMirrored: LayoutMirroring.enabled
                enabled: root.slideshow.canStep
                onTapped: root.slideshow.step(1)
            }

            BarButton {
                iconPath: Symbols.pin
                iconFilled: root.pinned
                fill: root.pinned ? Style.colorAccent : Style.colorTransparent
                fillPressed: root.pinned ? Style.colorAccentPressed : Style.colorOverlayPressed
                enabled: root.slideshow.current !== null
                onTapped: root.pinRequested(root.pinned ? null : root.slideshow.current.id)
            }

            BarButton {
                objectName: "fullscreenButton"
                iconPath: root.slideshow.fullscreen ? Symbols.fullscreenLeave : Symbols.fullscreen
                onTapped: root.fullscreenRequested(!root.slideshow.fullscreen)
            }
        }
    }
}
