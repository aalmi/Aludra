import QtQuick

// The slider of the settings: `steps` positions (0 to steps - 1) on a track. The owner says where
// the thumb stands (`position`). Under the finger the thumb follows the finger and `moved` tells
// every new position. A touch that goes up or down belongs to the page (it scrolls), so a finger
// that comes down changes nothing yet: the thumb is taken once the finger has clearly gone
// sideways (the first pixels of any drag), and a tap sets it when the finger lifts. In a layout from
// right to left the track fills from the right.
Item {
    id: root

    property int steps: 2
    property int position: 0
    // True while a finger holds the thumb. What the owner says is not shown then.
    readonly property bool dragging: area.pressed && area.taken
    property int dragPosition: 0
    readonly property int shown: dragging ? dragPosition : position
    readonly property real share: steps > 1 ? shown / (steps - 1) : 0
    readonly property bool mirrored: LayoutMirroring.enabled
    // Distance of the middle of the thumb from the start of the track.
    readonly property real thumbCentre: Style.sliderThumbSize / 2 + (width - Style.sliderThumbSize) * share

    signal moved(position: int)

    function positionAt(x: real): int {
        const fromStart = mirrored ? width - x : x;
        const along = (fromStart - Style.sliderThumbSize / 2) / Math.max(1, width - Style.sliderThumbSize);
        return Math.max(0, Math.min(steps - 1, Math.round(along * (steps - 1))));
    }

    function follow(x: real) {
        const next = positionAt(x);
        if (next === dragPosition)
            return;
        dragPosition = next;
        moved(next);
    }

    implicitHeight: Style.sliderHitHeight

    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        height: Style.sliderTrackHeight
        radius: Style.radiusSliderTrack
        color: Style.colorSliderTrack
    }

    Rectangle {
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        width: root.thumbCentre
        height: Style.sliderTrackHeight
        radius: Style.radiusSliderTrack
        color: Style.colorSliderFill
    }

    Item {
        x: root.mirrored ? root.width - root.thumbCentre - width / 2 : root.thumbCentre - width / 2
        anchors.verticalCenter: parent.verticalCenter
        width: Style.sliderThumbSize
        height: Style.sliderThumbSize

        Shadow {
            anchors.fill: parent
            radius: width / 2
            blur: Style.shadowSliderThumbBlur
            offsetY: Style.shadowSliderThumbOffset
            color: Style.colorShadowSliderThumb
        }

        Rectangle {
            anchors.fill: parent
            radius: width / 2
            color: Style.colorSliderFill
        }
    }

    MouseArea {
        id: area

        property real startX: 0
        property real startY: 0
        // The finger went sideways: the thumb follows it for the rest of the touch.
        property bool taken: false
        // The finger left the spot where it came down: lifting is no tap any more.
        property bool wandered: false

        anchors.fill: parent
        onPressed: mouse => {
            startX = mouse.x;
            startY = mouse.y;
            preventStealing = false;
            taken = false;
            wandered = false;
            root.dragPosition = root.position;
            Device.touched();
        }
        onPositionChanged: mouse => {
            const along = Math.abs(mouse.x - startX) * Device.pixelScale;
            const across = Math.abs(mouse.y - startY) * Device.pixelScale;
            if (Math.max(along, across) >= Style.tapMaxDistancePx)
                wandered = true;
            // Once the finger clearly moves sideways, the page must not take the touch away.
            if (!taken && along >= Style.dragStartDistancePx && along > across) {
                taken = true;
                preventStealing = true;
            }
            if (taken)
                root.follow(mouse.x);
        }
        onReleased: mouse => {
            if (!taken && !wandered)
                root.follow(mouse.x);
        }
    }
}
