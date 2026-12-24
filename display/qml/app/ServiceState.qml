import QtQuick
import Frame
import Frame.Host
import "Http.js" as Http

// Copy of the state of the service (`GET /api/v2/state`). Asks every few
// seconds with the last known revision, so an unchanged state costs neither side anything. The
// call is also the sign of life of the display. The event stream of the service says at once when
// there is a new revision (a change made on a phone or a short press on the power button shows
// without delay) and when the power button is held. Without the stream the regular question
// still finds every change.
// A section (and each plugin) is replaced only when its content changed, so nothing that depends
// on an unchanged section is evaluated again.
Item {
    id: root

    property string service: ""
    // True once the first state has arrived.
    property bool known: false
    // False after several syncs in a row without an answer. The last state stays.
    property bool reachable: true
    property int failures: 0
    // A number of seconds (the service starts from the clock): beyond the range of an int in 2038.
    property double revision: -1
    property var device: ({})
    property var context: ({})
    // Whether the language is still to be chosen, and the languages there are ({ask, available}).
    property var language: ({})
    property var slideshow: ({})
    property var layout: ({})
    // The pairing code the frame shows and the paired devices ({code, expires, remaining_ms, devices}).
    property var pairing: ({})
    // The plugins as the service lists them (enabled or not), in the order of the user.
    property var plugins: []
    // The photo that is showing as the service describes it ({id, taken, place, lat, lon, colors}), or
    // null. Set by CurrentPhoto, and only while a plugin may know it.
    property var shownPhoto: null
    // Known to the display alone: the service has taken a wish to restart or switch off, the
    // device is about to go (the start view shows the logo until the end).
    property bool leaving: false

    property var signatures: ({})
    property var request: null
    // When the question under way was sent (Device.elapsedMs()).
    property double sentAt: -Infinity
    // The answer under way does not do: an event announced a newer state meanwhile, or a change was
    // answered. Ask once more after it.
    property bool askAgain: false
    // Numbers the requests that are answered with a state, in the order they are sent, and the
    // number of the one whose state is shown: an answer to an earlier one is older.
    property int sentTickets: 0
    property int shownTicket: 0
    // The last ticket given out when the answer to a change was shown. What was asked up to then
    // may have been read before the change was made, whichever was sent first.
    property int outdatedTicket: 0
    readonly property alias eventsConnected: events.connected
    readonly property list<string> sections: ["device", "context", "language", "slideshow", "layout", "pairing"]
    readonly property int supportedApi: 2
    readonly property int maxResponseChars: 4000000

    // The power button of the device was held: the question about switching off is wanted.
    signal powerButtonPressed

    // The state of one plugin, or null.
    function plugin(id: string): var {
        return plugins.find(entry => entry.id === id) ?? null;
    }

    function ticket(): int {
        sentTickets += 1;
        return sentTickets;
    }

    function poll() {
        if (request !== null) {
            if (Device.elapsedMs() - sentAt < Style.timeoutStateSync)
                return;
            const stale = request;
            request = null;
            stale.abort();
            noteFailure("no answer within " + Style.timeoutStateSync + " ms");
        }
        sentAt = Device.elapsedMs();
        const asked = ticket();
        const query = revision >= 0 ? "?since=" + revision : "";
        const current = Http.request("GET", service + "/api/v2/state" + query, null, maxResponseChars, (error, object) => {
            if (current !== root.request)
                return;
            root.request = null;
            if (error !== null)
                root.noteFailure(error);
            else if (!root.noteAnswer(object, asked))
                root.askAgain = true;
            if (root.askAgain)
                root.refresh();
        });
        request = current;
    }

    // Takes a state the service sent as the answer to a change (`asked`: the ticket taken when it
    // was sent). Each request may take its own connection, so the order of the answers says
    // nothing about the order in which the service read the state. An answer still under way now
    // is therefore left out when it comes, and if a state asked for later is shown already, this
    // one is. What was left out is made up for by one more question. Returns the ticket from which on
    // (`shownTicket`) the state shown knows of the change.
    function adopt(object: var, asked: int): int {
        // Before the state is shown: that may send the next change, whose answer is newer.
        const sent = sentTickets;
        if (!noteAnswer(object, asked))
            return refresh();
        outdatedTicket = sent;
        return asked;
    }

    // Asks for the state now. If a question is under way, right after its answer (that answer may
    // be older than what caused the call). Returns the ticket of the question asked for it: once
    // `shownTicket` has reached it, the state shown is no older than this call.
    function refresh(): int {
        askAgain = request !== null;
        if (!askAgain)
            poll();
        return askAgain ? sentTickets + 1 : sentTickets;
    }

    function noteEvent(name: string, data: string) {
        if (name === "shutdown") {
            powerButtonPressed();
            return;
        }
        if (name !== "state")
            return;
        let announced = null;
        try {
            announced = JSON.parse(data).revision;
        } catch (error) {
            console.warn("service: event 'state' without a revision (" + error + ")");
        }
        if (announced !== revision)
            refresh();
    }

    function noteFailure(reason: string) {
        if (failures === 0)
            console.warn("service: state not available (" + reason + "), keeping the last state");
        failures += 1;
        if (failures >= Style.stateSyncFailuresBeforeNotice)
            reachable = false;
    }

    // Returns whether the state is shown (an unchanged one counts: nothing was to be shown), or
    // false if it may be older than the one shown. An answer that is no state of this API version
    // counts as a failed question: the frame shows that the service cannot be reached, and asking
    // again at once would not help.
    function noteAnswer(object: var, asked: int): bool {
        if (object !== null && (object.api !== supportedApi || typeof object.revision !== "number")) {
            noteFailure("answer is not a state of API version " + supportedApi);
            return true;
        }
        if (failures > 0)
            console.info("service: state available again");
        failures = 0;
        reachable = true;
        if (asked <= outdatedTicket)
            return false;
        if (object === null) {
            // Unchanged: the state shown is as new as this question.
            shownTicket = Math.max(shownTicket, asked);
            return true;
        }
        if (asked < shownTicket)
            return false;
        // The state first: who waits for a ticket then finds the state that belongs to it.
        merge(object);
        shownTicket = asked;
        return true;
    }

    // Returns `fresh` if it differs from what was stored under `key`, otherwise `kept`.
    function changedOr(key: string, fresh: var, kept: var): var {
        const signature = JSON.stringify(fresh);
        if (signature === signatures[key])
            return kept;
        signatures[key] = signature;
        return fresh;
    }

    function merge(object: var) {
        // The service has set another time zone on the device (`/etc/localtime`): dates of
        // JavaScript follow only when told, and before anything that shows a time is updated.
        const zone = object.device?.time_zone;
        if (zone !== undefined && device.time_zone !== undefined && zone !== device.time_zone)
            Date.timeZoneUpdated();
        for (const section of sections) {
            const next = changedOr(section, object[section] ?? {}, root[section]);
            if (next !== root[section])
                root[section] = next;
        }
        const listed = Array.isArray(object.plugins) ? object.plugins.filter(entry => typeof entry?.id === "string") : [];
        const next = listed.map(entry => changedOr("plugin:" + entry.id, entry, plugin(entry.id) ?? entry));
        if (next.length !== plugins.length || next.some((entry, index) => entry !== plugins[index]))
            plugins = next;
        revision = object.revision;
        known = true;
    }

    // The texts follow the language and the country of the frame.
    Binding {
        target: Texts
        property: "language"
        value: root.context.language ?? Texts.sourceLanguage
        when: root.known
    }

    Binding {
        target: Texts
        property: "country"
        value: root.context.country ?? ""
        when: root.known
    }

    EventStream {
        id: events

        source: root.service === "" ? "" : root.service + "/api/v2/events"
        // Events from before the stream stood are not repeated.
        onConnectedChanged: {
            if (connected)
                root.refresh();
        }
        onReceived: (name, data) => root.noteEvent(name, data)
    }

    Timer {
        interval: Style.intervalStateSync
        repeat: true
        running: root.service !== ""
        triggeredOnStart: true
        onTriggered: {
            // Answers of any request of the display whose handler was aborted (Http.js).
            Http.deliverLost();
            root.poll();
        }
    }
}
