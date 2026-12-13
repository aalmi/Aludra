pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Choosing the country of the frame on the page "Land und Region" and in its full list. The
// service says first what the change would switch off (GET /api/v2/countries/<code>/effect):
// nothing, and the country is kept at once, otherwise it asks before. While the service still asks
// for the country (`context.country_ask`), even the country the frame has is sent: that is the
// answer. Of several taps only the answer to the last counts. A failed question is told and
// changes nothing.
QtObject {
    id: root

    required property SettingsHost host
    // The page the answers belong to: they are dropped when it goes.
    required property Item owner
    // The country as the frame has it, with a change on its way.
    readonly property string chosen: host.edits.coreValue("country", host.country)
    readonly property bool asked: host.serviceState.context.country_ask === true
    // Counts the questions for the effect: only the answer to the last one counts.
    property int requestNumber: 0

    // `country` is {code, name} as GET /api/v2/countries lists it. `done()` runs once the country
    // is kept or nothing was to be done, not when the question before it is cancelled.
    function choose(country: var, done = null) {
        const finish = done ?? (() => {});
        requestNumber += 1;
        if (country.code === chosen && !asked) {
            finish();
            return;
        }
        const number = requestNumber;
        host.client.get("/api/v2/countries/" + encodeURIComponent(country.code) + "/effect", (problem, answer) => {
            if (number !== root.requestNumber)
                return;
            if (problem !== null)
                root.host.notify(Texts.countryNotChanged(problem, answer?.error));
            else
                root.decide(country.code, answer, finish);
        }, owner);
    }

    // Drops the question under way: its answer no longer counts.
    function drop() {
        requestNumber += 1;
    }

    function decide(code: string, answer: var, finish: var) {
        // Kept apart from this object: the page may be gone when the answer to the question comes.
        const edits = host.edits;
        const change = () => {
            edits.change({
                "country": code
            }, true);
            finish();
        };
        const stopped = Array.isArray(answer?.would_pause) ? answer.would_pause : [];
        if (stopped.length === 0) {
            change();
            return;
        }
        host.ask({
            "title": Texts.countryChangeTitle,
            "text": Texts.countryChangeFor(answer),
            "confirm": Texts.countryChange,
            "destructive": false
        }, change);
    }
}
