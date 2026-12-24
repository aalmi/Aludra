import QtQuick
import Frame
import ".."
import "../Http.js" as Http

// The requests of the settings to the service. Every answer comes back as
// `done(problem, answer)`: `problem` is null or a sentence for the user (Texts.requestProblem).
Item {
    id: root

    property ServiceState serviceState
    readonly property int maxResponseChars: 1000000
    // Requests under way that belong to someone (a page): [{owner, request}].
    property var owned: []
    // Changes the service has answered while the state shown may still be from before them:
    // [{owner, from, tell}], told once the state of the ticket `from` is shown.
    property var untold: []

    // `owner`: the page that asks, if the answer is of no use once that page is gone.
    function send(method: string, path: string, body: var, done: var, owner = null): var {
        const request = Http.request(method, serviceState.service + path, body, maxResponseChars, (error, answer, status) => {
            // An answer after the sheet and its client are gone (a display built anew, a fresh harness
            // of a check): nobody waits for it any more.
            if (root === null)
                return;
            root.owned = root.owned.filter(entry => entry.request !== request);
            // Without what was asked: a search carries what the user typed (a home town).
            if (error !== null)
                console.warn("service: " + method + " " + path.split("?")[0] + " failed (" + error + ")");
            done(error === null ? null : Texts.requestProblem(status, answer?.error), answer);
        });
        if (owner !== null)
            owned.push({
                "owner": owner,
                "request": request
            });
        return request;
    }

    // Gives up the requests of an owner that is going away. Their answers are not delivered.
    function forget(owner: QtObject) {
        for (const entry of owned.filter(candidate => candidate.owner === owner))
            entry.request.abort();
        owned = owned.filter(entry => entry.owner !== owner);
        untold = untold.filter(entry => entry.owner !== owner);
    }

    function get(path: string, done: var, owner = null): var {
        return send("GET", path, null, done, owner);
    }

    // A change: the service answers with the new state, which is shown at once, or with
    // `{"ok": true}`, after which the state is asked for. An answer with a state is told to
    // `done` once the state shown knows of the change (or cannot be read just now): the value of
    // before the change does not come back in between.
    function post(path: string, body: var, done: var, owner = null) {
        const asked = serviceState.ticket();
        send("POST", path, body, (problem, answer) => {
            if (problem !== null || answer?.api === undefined) {
                root.serviceState.refresh();
                done(problem, answer);
                return;
            }
            const from = root.serviceState.adopt(answer, asked);
            root.untold = root.untold.concat([
                {
                    "owner": owner,
                    "from": from,
                    "tell": () => done(problem, answer)
                }
            ]);
            root.tell(root.serviceState.failures > 0 ? Infinity : root.serviceState.shownTicket);
        }, owner);
    }

    // Tells the changes that the state of the ticket `shown` knows of.
    function tell(shown: double) {
        // One by one: what is told may take back others (`forget`), and must not hold them up.
        for (let due = null; (due = untold.find(entry => entry.from <= shown) ?? null) !== null; ) {
            untold = untold.filter(entry => entry !== due);
            due.tell();
        }
    }

    Connections {
        target: root.serviceState

        function onShownTicketChanged() {
            root.tell(root.serviceState.shownTicket);
        }

        // The state cannot be read just now: nobody is kept waiting for it.
        function onFailuresChanged() {
            if (root.serviceState.failures > 0)
                root.tell(Infinity);
        }
    }
}
