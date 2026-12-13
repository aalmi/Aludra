import QtQuick

// The one place that knows the shape of the earth `data` (README.md of this plugin), and the
// one place that moves it on with the clock: the data part says where the sun stood when it
// calculated and lists what happens at the place. Where the sun stands at `now` and which of
// the listed changes have passed follows from the clock, with no new calculation of the sun.
QtObject {
    id: root

    property var content: null
    property var context: ({})
    // The current time in ms since 1970.
    property double now: 0

    // The sun goes once around the earth in a day, to the west.
    readonly property real degreesPerSecond: 360 / 86400
    readonly property real halfTurn: 180
    readonly property int msPerSecond: 1000
    // The state that begins with each kind of event (the same table as in source.py).
    readonly property var stateAfter: ({
            "dawn": "twilight",
            "rise": "day",
            "set": "twilight",
            "dusk": "night"
        })

    readonly property string placeName: typeof context?.place?.name === "string" ? context.place.name : ""
    readonly property bool sunKnown: isNumber(content?.sun?.lat) && isNumber(content?.sun?.lon) && isNumber(content?.computed)
    // The point of the earth above which the sun stands at `now`.
    readonly property real sunLatitude: sunKnown ? content.sun.lat : 0
    readonly property real sunLongitude: sunKnown ? wrapped(content.sun.lon - (now / msPerSecond - content.computed) * degreesPerSecond) : 0
    readonly property bool placeKnown: isNumber(content?.place?.lat) && isNumber(content?.place?.lon)
    readonly property real placeLatitude: placeKnown ? content.place.lat : 0
    readonly property real placeLongitude: placeKnown ? content.place.lon : 0
    // The listed changes at the place that are usable, times in ms: [{at, kind}].
    readonly property var events: listed(content?.events)
    // The same for the two days before `computed`, in order of time.
    readonly property var earlier: listed(content?.earlier)
    // "day", "twilight" or "night" at the place at `now`. "" without a place.
    readonly property string state: placeKnown ? stateAt(now) : ""
    // The next sunrise or sunset at the place: {at, kind}, null if none is listed.
    readonly property var nextSunEvent: events.find(entry => entry.at > now && (entry.kind === "rise" || entry.kind === "set")) ?? null

    // The usable entries of a list of changes, times in ms.
    function listed(entries: var): var {
        return Array.isArray(entries) ? entries.filter(entry => isNumber(entry?.at) && stateAfter[entry?.kind] !== undefined).map(entry => ({
                    "at": entry.at * msPerSecond,
                    "kind": entry.kind
                })) : [];
    }

    // The state at a time: the one of `computed`, moved on by the changes listed since. Before
    // `computed` (the clock was set back after the data part ran) what the last change before
    // that time began, so that the wrong state does not stay until the next run.
    function stateAt(ms: double): string {
        const given = Object.values(stateAfter).includes(content?.state) ? content.state : "";
        const back = isNumber(content?.computed) && ms < content.computed * msPerSecond;
        return (back ? earlier : events).filter(entry => entry.at <= ms).reduce((current, entry) => stateAfter[entry.kind], given);
    }

    function isNumber(value: var): bool {
        return typeof value === "number" && isFinite(value);
    }

    // A longitude brought back to -180 … 180.
    function wrapped(longitude: real): real {
        const turn = 2 * halfTurn;
        return ((longitude + halfTurn) % turn + turn) % turn - halfTurn;
    }
}
