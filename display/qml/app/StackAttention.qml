import QtQuick
import Frame

// What the stack does when a card reports itself (`urgent`). The card comes forward once, not
// again for a while, and is favoured for some time: it stays longer
// and the stack returns to it after every other card. The stack tells this object what it shows
// and asks it which card comes next and how long the one in front stays. The user's own swipes
// never pass through here. Times are read from `Device.elapsedMs()`, the clock that only goes
// forward: the clock of the day set by hand or by the network would end or stretch the pauses.
QtObject {
    id: root

    // Set by the stack: whether it is to be seen, its cards in order, the one in front, and the
    // cards that report themselves right now.
    property bool active: true
    property list<string> shownIds: []
    property string frontId: ""
    property list<string> urgentIds: []

    // When each card last came forward by itself (id -> Device.elapsedMs()).
    property var cameAt: ({})
    // Cards that are to come forward at the next automatic change (a finger was on the stack).
    property list<string> waitingIds: []
    // When a finger last touched the stack (-Infinity: never).
    property double touchedAt: -Infinity
    // The last card in front that was not a favoured one: the round of the others goes on from it.
    property string regularId: ""
    property list<string> knownUrgentIds: []

    // The stack is to bring this card to the front now, with the movement of an automatic change.
    signal forward(id: string)

    // Milliseconds since `since`.
    function elapsed(since: double): double {
        return Device.elapsedMs() - since;
    }

    function favoured(id: string): bool {
        const came = cameAt[id];
        return came !== undefined && urgentIds.includes(id) && elapsed(came) < Style.stackUrgentFavourDuration;
    }

    function touched() {
        touchedAt = Device.elapsedMs();
    }

    // A card begins to report itself (or is found reporting when the stack is to be seen again).
    function announce(id: string) {
        const came = cameAt[id];
        if (!active || (came !== undefined && elapsed(came) < Style.stackUrgentRepeatPause))
            return;
        if (id !== frontId && elapsed(touchedAt) < Style.stackUrgentTouchPause) {
            if (!waitingIds.includes(id))
                waitingIds = waitingIds.concat([id]);
            return;
        }
        arrived(id);
        if (id !== frontId)
            forward(id);
    }

    // Notes that a reporting card comes to the front (or was found there).
    function arrived(id: string) {
        if (frontId !== id && !favoured(frontId))
            regularId = frontId;
        cameAt = Object.assign({}, cameAt, {
            [id]: Device.elapsedMs()
        });
        waitingIds = waitingIds.filter(other => other !== id);
    }

    // The card for the next automatic change: one that waits to come forward. Otherwise, while
    // cards are favoured, these after every other card. Otherwise simply the next.
    function next(): string {
        const waiting = waitingIds.find(id => urgentIds.includes(id) && id !== frontId);
        if (waiting !== undefined) {
            arrived(waiting);
            return waiting;
        }
        const favouredIds = shownIds.filter(id => favoured(id));
        const others = shownIds.filter(id => !favouredIds.includes(id));
        if (favouredIds.length === 0 || others.length === 0)
            return following(frontId, shownIds);
        const at = favouredIds.indexOf(frontId);
        if (at < 0) {
            regularId = frontId;
            return favouredIds[0];
        }
        return at + 1 < favouredIds.length ? favouredIds[at + 1] : following(regularId, others);
    }

    // The first of `among` that follows `id` in the order of the stack (which is a ring).
    function following(id: string, among: list<string>): string {
        const count = shownIds.length;
        const start = shownIds.indexOf(id);
        for (let offset = 1; offset <= count; offset++) {
            const candidate = shownIds[(start + offset + count) % count];
            if (among.includes(candidate))
                return candidate;
        }
        return frontId;
    }

    // How long the card in front stays before the stack moves on by itself.
    function dwell(): int {
        return favoured(frontId) ? Style.intervalStack * Style.stackUrgentDwellFactor : Style.intervalStack;
    }

    onUrgentIdsChanged: {
        const fresh = urgentIds.filter(id => !knownUrgentIds.includes(id));
        knownUrgentIds = urgentIds;
        waitingIds = waitingIds.filter(id => urgentIds.includes(id));
        for (const id of fresh)
            announce(id);
    }
    // While the stack is not to be seen nothing happens. A card that still reports when it is to be
    // seen again counts as reporting anew.
    onActiveChanged: {
        for (const id of active ? urgentIds : [])
            announce(id);
    }
    // The user turned to a waiting card himself: it has arrived.
    onFrontIdChanged: {
        if (waitingIds.includes(frontId))
            arrived(frontId);
    }
}
