pragma ComponentBehavior: Bound
import QtQuick

// The one kind of dots that show which of several cards, views or pages is in front: below each
// other (the stack, the large views) or side by side (the pages of a large view). `position` may lie
// between two dots while pages are being moved. The brightness then moves over from one dot to the
// next. With more than `most` dots only that many show, and the dots at an edge with more beyond it
// are smaller. The row slides along as the position moves on.
Item {
    id: root

    property int count: 0
    property int current: -1
    // Where the marker is. Between two dots while pages are being moved.
    property real position: current
    // True while `position` follows a finger or a movement: the dots then change at once.
    property bool live: false
    property bool horizontal: false
    // The pages are a circle: between the last and the first the brightness moves from the last
    // dot to the first.
    property bool circular: false
    property real dotSize: Style.stackDotSize
    property real spacing: dotSize
    // Most dots to show. 0 = all of them.
    property int most: 0

    readonly property int shown: most > 0 ? Math.min(count, most) : count
    readonly property real pitch: dotSize + spacing
    readonly property real length: shown > 0 ? shown * dotSize + (shown - 1) * spacing : 0
    // Index of the first dot that is shown.
    readonly property real first: Math.max(0, Math.min(count - shown, Math.round(position) - Math.floor(shown / 2)))
    // `first` on its way: the row slides when it moves on.
    property real firstShown: first

    // Mixes the two colours of the dots: 0 = inactive, 1 = active.
    function mixed(weight: real): color {
        const from = Style.colorDotInactive;
        const to = Style.colorDotActive;
        return Qt.rgba(from.r + (to.r - from.r) * weight, from.g + (to.g - from.g) * weight, from.b + (to.b - from.b) * weight, from.a + (to.a - from.a) * weight);
    }

    // Size of the dot `along` places into the row: smaller at an edge with more dots beyond it.
    function scaleAt(along: real): real {
        if (along < 0.5 && firstShown > 0.5 || along > shown - 1.5 && firstShown < count - shown - 0.5)
            return Style.pageDotScaleOuter;
        if (along < 1.5 && firstShown > 0.5 || along > shown - 2.5 && firstShown < count - shown - 0.5)
            return Style.pageDotScaleInner;
        return 1;
    }

    // How far dot `index` lies from the marker, in dots. Round the circle if that is nearer.
    function away(index: int): real {
        const apart = Math.abs(index - position);
        return circular && count > 1 ? Math.min(apart, Math.abs(count - apart)) : apart;
    }

    implicitWidth: horizontal ? length : dotSize
    implicitHeight: horizontal ? dotSize : length
    width: implicitWidth
    height: implicitHeight

    Behavior on firstShown {
        NumberAnimation {
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    Repeater {
        model: root.count

        Rectangle {
            required property int index
            readonly property real along: index - root.firstShown

            x: root.horizontal ? along * root.pitch : 0
            y: root.horizontal ? 0 : along * root.pitch
            visible: along > -0.5 && along < root.shown - 0.5
            width: root.dotSize
            height: root.dotSize
            radius: root.dotSize / 2
            scale: root.most > 0 && root.count > root.most ? root.scaleAt(along) : 1
            color: root.mixed(Math.max(0, 1 - root.away(index)))

            Behavior on color {
                enabled: !root.live

                ColorAnimation {
                    duration: Style.durationCalm
                }
            }
        }
    }
}
