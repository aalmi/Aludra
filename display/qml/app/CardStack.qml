pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The stack of plugin cards in the widget bar: one card in view, the others rest invisibly at the
// same place. Moves on by itself, by a swipe up or down, shows a dot per card on the outer side,
// and a tap asks for the large view of the card in front. A card with several pages has them
// turned sideways as a large view has (PageTrack). Cards that
// have a place of their own in the bar can join as `guests` while the bar is short of room. They
// lie in front of the others.
// A card that reports itself (`urgent`) comes forward. The rules for that are StackAttention's.
Item {
    id: root

    // Entries of the PluginCatalog that belong into the stack.
    property var entries: []
    // Entries whose cards are in the stack only for a time. The cards of `entries` stay as they
    // are when guests come or go.
    property var guests: []
    property ServiceState serviceState
    property ServiceActions actions
    // Plugin that is shown large right now and therefore missing here.
    property string excludedId: ""
    // The dots stand on the outer side of the bar.
    property bool dotsLeft: false
    property string frontId: ""
    // How the last change went, for the movement of the cards: +1 on, -1 back, and how far the
    // finger had shifted the card that left.
    property int direction: 1
    property real leaveOffset: 0
    // Ids of the cards that have something to show, in order.
    property list<string> shownIds: []
    readonly property bool present: shownIds.length > 0
    readonly property bool several: shownIds.length > 1
    readonly property StackCard frontCard: cardOf(frontId)
    readonly property real dotsRoom: several ? Style.stackDotSize + Style.stackDotGap : 0
    readonly property alias attention: attention
    // The pages of the card in front (for the tests).
    readonly property alias pageTrack: track
    // The room of the cards, without the dots (for the tests).
    readonly property alias pile: pile
    // A card is on its way in or out (StackCard.moving).
    property bool cardsMoving: false
    // Something moves in the room of the cards: the finger, the pages, a card coming or going.
    readonly property bool moving: cardsMoving || touch.followY !== 0 || track.offset !== 0

    signal opened(id: string)

    // All cards, guests first.
    function cards(): list<StackCard> {
        const all = [];
        for (const slots of [guestSlots, ownSlots]) {
            for (let i = 0; i < slots.count; i++) {
                if (slots.itemAt(i) !== null)
                    all.push(slots.itemAt(i) as StackCard);
            }
        }
        return all;
    }

    function cardOf(id: string): StackCard {
        return cards().find(card => card.entry.id === id) ?? null;
    }

    function measureMoving() {
        cardsMoving = cards().some(card => card.moving);
    }

    function refresh() {
        measureMoving();
        const next = cards().filter(card => card.shown && card.entry.id !== excludedId).map(card => card.entry.id);
        shownIds = next;
        if (!next.includes(frontId))
            bring(next.length > 0 ? next[0] : "", 1, 0);
        const urgent = cards().filter(card => card.urgent && next.includes(card.entry.id)).map(card => card.entry.id);
        if (urgent.join() !== attention.urgentIds.join())
            attention.urgentIds = urgent;
    }

    // A guest that has just joined lies in front: until now it was always to be seen.
    function welcome() {
        refresh();
        const guest = shownIds.find(id => guests.some(entry => entry.id === id));
        if (guest !== undefined && guest !== frontId)
            bring(guest, 1, 0);
    }

    // Brings another card to the front. `offset` is how far the finger had moved the old one.
    function bring(id: string, towards: int, offset: real) {
        direction = towards;
        leaveOffset = offset;
        frontId = id;
        if (turn.running)
            turn.restart();
    }

    function step(towards: int, offset: real) {
        if (!several)
            return;
        const count = shownIds.length;
        bring(shownIds[(shownIds.indexOf(frontId) + towards + count) % count], towards, offset);
    }

    // The change the stack makes by itself. Which card comes is a question of who reports itself.
    function advance() {
        if (several)
            bring(attention.next(), 1, 0);
    }

    onExcludedIdChanged: refresh()
    onFrontIdChanged: track.rest()

    StackAttention {
        id: attention

        active: root.visible
        shownIds: root.shownIds
        frontId: root.frontId
        onForward: id => root.bring(id, 1, 0)
    }

    // Cards that do not report their own dwell time are changed after the usual interval.
    Timer {
        id: turn

        objectName: "turn"
        interval: attention.dwell()
        repeat: true
        running: root.visible && root.several && !(root.frontCard?.ownDwell ?? false)
        onTriggered: root.advance()
    }

    component Slot: StackCard {
        required property var modelData

        anchors.fill: parent
        entry: modelData
        serviceState: root.serviceState
        actions: root.actions
        front: modelData.id === root.frontId
        live: root.visible
        direction: root.direction
        leaveOffset: root.leaveOffset
        followY: touch.followY
        pageOffset: front ? track.offset : 0
        onShownChanged: root.refresh()
        onUrgentChanged: root.refresh()
        onMovingChanged: root.measureMoving()
        onDwellFinished: root.advance()
    }

    // The cards move only inside their room, as through a window with the corners of a card: the
    // straight edges clip, the rounded corners are covered (CornerMask, no offscreen layer). A card
    // that follows the finger, leaves or comes never reaches into the cell beside or the photo. The
    // cards have no shadow. At rest they fill the room and nothing clips: clipping would cut the
    // smoothed edge of a card where it lies between two screen pixels.
    Item {
        id: pile

        x: root.dotsLeft ? root.dotsRoom : 0
        width: root.width - root.dotsRoom
        height: root.height
        clip: root.moving

        TouchArea {
            id: touch

            anchors.fill: parent
            enabled: root.present
            dimTarget: root.frontCard?.face ?? null
            swipeVertical: root.several
            // A circle of one page still gives way like rubber, as a single photo does.
            swipeHorizontal: (root.frontCard?.pages ?? 1) > 1 || (root.frontCard?.pagesCircular ?? false)
            pagingHorizontal: true
            verticalDistancePx: Style.swipeStackDistancePx
            onHeldChanged: {
                if (held)
                    attention.touched();
            }
            onTapped: {
                if (root.frontCard?.opens ?? false)
                    root.opened(root.frontId);
            }
            onSwipedVertically: (direction, offset) => root.step(direction, offset)
            onPageHeld: track.hold()
            onPageDragged: distance => track.drag(distance)
            onPageLetGo: (distancePx, speedPx) => track.release(distancePx, speedPx)
            onPageDropped: track.drop()
        }

        // The pages of a card stand a gap apart, as two photos do.
        PageTrack {
            id: track

            target: root.frontCard
            span: pile.width + Style.photoSwipeGap
        }

        Repeater {
            id: guestSlots

            model: root.guests
            onCountChanged: root.welcome()

            Slot {}
        }

        Repeater {
            id: ownSlots

            model: root.entries
            onCountChanged: root.refresh()

            Slot {}
        }

        Repeater {
            model: 4

            CornerMask {
                id: mask

                required property int index
                readonly property bool atRight: index % 2 === 1
                readonly property bool atTop: index < 2

                x: atRight ? pile.width - width : 0
                y: atTop ? 0 : pile.height - height
                visible: root.moving
                mirrored: atRight
                transform: Scale {
                    yScale: mask.atTop ? -1 : 1
                    origin.y: Style.radiusCard / 2
                }
            }
        }
    }

    Dots {
        visible: root.several
        x: root.dotsLeft ? 0 : root.width - width
        anchors.verticalCenter: parent.verticalCenter
        count: root.shownIds.length
        current: root.shownIds.indexOf(root.frontId)
        dotSize: Style.stackDotSize
    }
}
