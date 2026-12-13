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
    }

    function get(path: string, done: var, owner = null): var {
        return send("GET", path, null, done, owner);
    }

    // A change: the service answers with the new state, which is shown at once, or with
    // `{"ok": true}`, after which the state is asked for.
    function post(path: string, body: var, done: var, owner = null) {
        const asked = serviceState.ticket();
        send("POST", path, body, (problem, answer) => {
            if (problem === null && answer?.api !== undefined)
                root.serviceState.adopt(answer, asked);
            else
                root.serviceState.refresh();
            done(problem, answer);
        }, owner);
    }
}
