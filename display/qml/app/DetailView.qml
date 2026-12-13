pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The large view over the photo area: shows the large display part of one plugin, opens and
// closes with a spring movement, and carries the controls
// every large view has (pin, the settings of this plugin, close), a dot per large view, and for a plugin with several
// pages the pages that follow the finger sideways with a row of dots below them.
Item {
    id: root

    // Entries of the PluginCatalog.
    property var entries: []
    property ServiceState serviceState
    property ServiceActions actions
    property Controls controls
    // Plugin to show. Empty closes the view.
    property string requestedId: ""
    // Plugin that is the permanent content of the large area ("Angeheftet").
    property string pinnedId: ""
    // Plugin whose part is loaded. Stays until the view has faded out.
    property var entry: null
    // Its id: the catalog hands out new entries for the same plugins whenever its list changes.
    readonly property string entryId: entry?.id ?? ""
    // The plugins that have a large view and something to show in it, in order.
    readonly property var openable: entries.filter(candidate => candidate.detail !== null && ["ok", "stale"].includes(serviceState.plugin(candidate.id)?.status))
    readonly property var requested: openable.find(candidate => candidate.id === requestedId) ?? null
    readonly property bool settled: state === "open" && opacity === 1
    // The part that is showing, its pages and their dots (for the tests).
    readonly property alias pageTrack: track
    readonly property alias pageDots: pageDots
    readonly property alias slot: slot
    readonly property alias settingsButton: settingsButton
    readonly property alias pinButton: pinButton
    property real arriveY: 0
    // Room the dock takes at the bottom while it is shown: the content, its buttons and the dots of
    // its pages keep above it. The view itself keeps its size.
    property real dockRoom: 0

    signal closeRequested
    signal switchRequested(id: string)
    // `id` of the plugin to pin, or null to give the large area back to the photos.
    signal pinRequested(id: var)
    // `id` of the plugin whose settings are wanted.
    signal settingsRequested(id: string)

    // Lets the content arrive from above or below (`dy` in layout points).
    function arrive(dy: real) {
        arriveShift.from = dy;
        arriving.restart();
    }

    function switchBy(direction: int) {
        const count = openable.length;
        const at = openable.findIndex(candidate => candidate.id === entry?.id);
        if (count < 2 || at < 0)
            return;
        switchRequested(openable[(at + direction + count) % count].id);
        arrive(Style.largeViewContentOffset * direction);
    }

    // A tap: beside the page dots it turns a page, elsewhere it shows or hides the buttons.
    function tap(x: real, y: real) {
        const point = dotsArea.mapFromItem(touch, x, y);
        if (pageDots.visible && dotsArea.contains(point))
            track.turnBy(point.x < dotsArea.width / 2 ? -1 : 1);
        else
            controls.toggle();
    }

    onRequestedChanged: {
        if (requested !== null)
            entry = requested;
    }
    onEntryIdChanged: track.rest()

    Behavior on dockRoom {
        NumberAnimation {
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    opacity: 0
    scale: Style.largeViewCloseScale
    visible: opacity > 0
    enabled: state === "open"
    state: requested !== null ? "open" : ""

    states: State {
        name: "open"

        PropertyChanges {
            root.opacity: 1
            root.scale: 1
        }
    }

    transitions: [
        Transition {
            to: "open"

            SequentialAnimation {
                PropertyAction {
                    target: root
                    property: "scale"
                    value: Style.largeViewOpenScale
                }
                NumberAnimation {
                    properties: "opacity,scale"
                    duration: Style.durationCalm
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Style.easingSpring
                }
            }
        },
        Transition {
            to: ""

            SequentialAnimation {
                NumberAnimation {
                    properties: "opacity,scale"
                    duration: Style.durationShort
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Style.easingSpring
                }
                ScriptAction {
                    script: root.entry = null
                }
            }
        }
    ]

    Rectangle {
        anchors.fill: parent
        radius: Style.radiusLargeView
        color: Style.colorSurface
    }

    // Lies under the content, so that buttons of the plugin get their touches first.
    TouchArea {
        id: touch

        anchors.fill: parent
        swipeVertical: root.openable.length > 1
        swipeHorizontal: slot.pages > 1
        pagingHorizontal: true
        onTapped: root.tap(startX, startY)
        onSwipedVertically: direction => root.switchBy(direction)
        onPageHeld: track.hold()
        onPageDragged: distance => track.drag(distance)
        onPageLetGo: (distancePx, speedPx) => track.release(distancePx, speedPx)
        onPageDropped: track.drop()
    }

    PageTrack {
        id: track

        target: slot
        span: root.width
    }

    // Whatever moves inside the view (pages sideways, the content up or down) stays inside it: the
    // straight edges clip, the rounded corners are covered (CornerMask, no offscreen layer).
    Item {
        anchors.fill: parent
        clip: true

        PluginSlot {
            id: slot

            anchors.fill: parent
            anchors.bottomMargin: root.dockRoom
            entry: root.entry
            part: root.entry?.detail ?? null
            serviceState: root.serviceState
            actions: root.actions
            // A pinned view stays open all night: behind the night rest and the settings
            // (an item that is not visible) it rests like everything else.
            active: root.state === "open" && root.visible
            controls: root.controls.shown
            pageOffset: track.offset
            transform: Translate {
                y: touch.followY + root.arriveY
            }
        }
    }

    Repeater {
        model: 4

        CornerMask {
            id: mask

            required property int index
            readonly property bool atRight: index % 2 === 1
            readonly property bool atTop: index < 2

            x: atRight ? root.width - width : 0
            y: atTop ? 0 : root.height - height
            radius: Style.radiusLargeView
            mirrored: atRight
            transform: Scale {
                yScale: mask.atTop ? -1 : 1
                origin.y: Style.radiusLargeView / 2
            }
        }
    }

    ParallelAnimation {
        id: arriving

        NumberAnimation {
            target: slot
            property: "opacity"
            from: 0
            to: 1
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }

        NumberAnimation {
            id: arriveShift

            target: root
            property: "arriveY"
            to: 0
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    Dots {
        visible: root.openable.length > 1
        anchors.right: parent.right
        anchors.rightMargin: Style.largeViewDotInset
        anchors.verticalCenter: parent.verticalCenter
        count: root.openable.length
        current: root.openable.findIndex(candidate => candidate.id === root.entry?.id)
        dotSize: Style.largeViewDotSize
    }

    Dots {
        id: pageDots

        visible: track.count > 1
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height - root.dockRoom - Style.pageDotsCenterBottom - height / 2
        horizontal: true
        count: track.count
        position: track.position
        circular: track.circular
        live: track.moving
        dotSize: Style.pageDotSize
        spacing: Style.pageDotSpacing
        most: Style.pageDotsMost
    }

    // Where a tap beside the page dots turns a page (it is the touch below that sees the tap).
    Item {
        id: dotsArea

        anchors.centerIn: pageDots
        width: pageDots.width + 2 * Style.pageDotsTapRoom
        height: Style.pageDotsTapHeight
    }

    Row {
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.margins: Style.largeViewButtonInset
        spacing: Style.largeViewButtonSpacing
        opacity: root.controls.shown ? 1 : 0
        visible: opacity > 0
        enabled: root.controls.shown

        Behavior on opacity {
            NumberAnimation {
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingStandard
            }
        }

        PillButton {
            id: pinButton

            readonly property bool pinned: root.entry !== null && root.entry.id === root.pinnedId

            text: pinned ? Texts.pinned : Texts.pin
            fill: pinned ? Style.colorAccent : Style.colorButtonFill
            fillPressed: pinned ? Style.colorAccentPressed : Style.colorButtonFillPressed
            onTapped: root.pinRequested(pinned ? null : root.entry.id)
        }

        // Beside "×" and not beside the pill, whose width changes with the text: the symbol stands
        // at the same place in every large view.
        RoundButton {
            id: settingsButton

            iconPath: Symbols.settings
            Accessible.role: Accessible.Button
            Accessible.name: Texts.widgetSettings(root.entry?.name ?? "")
            Accessible.onPressAction: settingsButton.tapped()
            onTapped: root.settingsRequested(root.entryId)
        }

        RoundButton {
            glyph: Symbols.closeGlyph
            onTapped: root.closeRequested()
        }
    }
}
