import QtQuick
import Frame

// One card of the stack. It is invisible until the stack brings it to the front. The movements
// in and out take their values from Style.
Item {
    id: root

    // Entry of the PluginCatalog.
    property var entry: null
    property ServiceState serviceState
    property ServiceActions actions
    property bool front: false
    // False while the stack is not to be seen. The card then rests.
    property bool live: true
    // How far the finger has shifted the card. Applies only to the card in front.
    property real followY: 0
    // How far the pages of the card stand away from the one that is showing (PageTrack).
    property real pageOffset: 0
    // Set by the stack before `front` changes: +1 the stack moves on (the new card comes from
    // below), -1 back, and how far the finger had already shifted the card that leaves.
    property int direction: 1
    property real leaveOffset: 0
    property real shiftY: 0
    readonly property bool shown: card.shown
    readonly property bool loaded: card.loaded
    readonly property bool opens: card.opens
    readonly property bool ownDwell: card.ownDwell
    readonly property bool urgent: card.urgent
    // The card is on its way in or out.
    readonly property bool moving: entering.running || leaving.running
    readonly property int pages: card.pages
    readonly property int page: card.page
    readonly property bool pagesCircular: card.pagesCircular
    readonly property Item face: card.face
    readonly property string stateText: card.stateText

    signal dwellFinished

    function enter() {
        leaving.stop();
        enterShift.from = Style.stackEnterOffset * direction;
        entering.restart();
    }

    function leave() {
        entering.stop();
        leaveShift.from = leaveOffset;
        leaveShift.to = leaveOffset - Style.stackLeaveOffset * direction;
        leaving.restart();
    }

    // Asks the card for its next (+1) or previous (-1) page. False if it has none there.
    function turnPage(towards: int): bool {
        return card.turnPage(towards);
    }

    opacity: 0
    visible: opacity > 0
    onFrontChanged: front ? enter() : leave()
    Component.onCompleted: {
        if (front)
            enter();
    }
    transform: Translate {
        y: root.shiftY + (root.front ? root.followY : 0)
    }

    PluginCard {
        id: card

        anchors.fill: parent
        entry: root.entry
        serviceState: root.serviceState
        actions: root.actions
        active: root.front && root.live
        pageOffset: root.pageOffset
        onDwellFinished: {
            if (root.front)
                root.dwellFinished();
        }
    }

    ParallelAnimation {
        id: entering

        NumberAnimation {
            target: root
            property: "opacity"
            to: 1
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }

        NumberAnimation {
            id: enterShift

            target: root
            property: "shiftY"
            to: 0
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    ParallelAnimation {
        id: leaving

        NumberAnimation {
            target: root
            property: "opacity"
            to: 0
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }

        NumberAnimation {
            id: leaveShift

            target: root
            property: "shiftY"
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }
}
