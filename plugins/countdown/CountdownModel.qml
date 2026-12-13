import QtQuick

// Maps `data` of the countdown plugin (README.md) to what card and large view show. Whatever
// arrives is foreign: every field is checked, an entry that is not usable is left out, and a
// missing part gives an empty value instead of an error. Nothing is counted here: how far away
// a day is, the order and what is round all come from the data part.
QtObject {
    id: root

    property var content: null

    readonly property var states: ["today", "until", "since", "past"]
    readonly property var markUnits: ["days", "years"]
    readonly property var spanParts: ["years", "months", "days", "weeks"]
    // Noon of the day the values were counted for, in ms since 1970. NaN if unknown.
    readonly property real todayMs: dayMs(content?.today)
    // [{name, state, days, dateMs, span, mark, due, announced}] in the order of the data part:
    // what is due today first. `span` is {years, months, days, weeks} or null, `mark` the round
    // number reached today as {unit, value} or null, `announced` the round number that comes
    // soon as {unit, value, inDays} or null.
    readonly property var entries: records(content?.entries).map(raw => root.entry(raw)).filter(entry => entry !== null)
    // The round numbers to come, the nearest first: [{name, unit, value, dateMs, inDays}].
    readonly property var marks: records(content?.marks).map(raw => root.namedMark(raw)).filter(mark => mark !== null)
    // The entry the card shows large, null without one.
    readonly property var lead: entries.length > 0 ? entries[0] : null
    // Today an entry reaches its day or a round number.
    readonly property bool dueToday: entries.some(entry => entry.due)

    // Noon of a calendar day "YYYY-MM-DD" at the device, in ms since 1970. NaN for anything else.
    function dayMs(day: var): real {
        return typeof day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(day) ? Date.parse(day + "T12:00:00") : NaN;
    }

    function whole(value: var, least: int): bool {
        return Number.isInteger(value) && value >= least;
    }

    function entry(raw: var): var {
        const dateMs = dayMs(raw.date);
        if (typeof raw.name !== "string" || raw.name === "" || !states.includes(raw.state) || !whole(raw.days, 0) || isNaN(dateMs))
            return null;
        const reached = mark(raw.mark);
        return {
            "name": raw.name,
            "state": raw.state,
            "days": raw.days,
            "dateMs": dateMs,
            "span": span(raw.span),
            "mark": reached,
            "due": raw.state === "today" || reached !== null,
            "announced": raw.soon === true && raw.state === "since" ? comingMark(raw.next) : null
        };
    }

    // {years, months, days, weeks}, null unless every part is a whole number.
    function span(raw: var): var {
        if (raw === null || typeof raw !== "object" || !spanParts.every(part => whole(raw[part], 0)))
            return null;
        return {
            "years": raw.years,
            "months": raw.months,
            "days": raw.days,
            "weeks": raw.weeks
        };
    }

    // {unit, value}, null if it is no mark.
    function mark(raw: var): var {
        if (raw === null || typeof raw !== "object" || !markUnits.includes(raw.unit) || !whole(raw.value, 1))
            return null;
        return {
            "unit": raw.unit,
            "value": raw.value
        };
    }

    // {unit, value, dateMs, inDays} of a round number to come, null if it is none.
    function comingMark(raw: var): var {
        const coming = mark(raw);
        const dateMs = dayMs(raw?.date);
        if (coming === null || !whole(raw.in_days, 1) || isNaN(dateMs))
            return null;
        return Object.assign(coming, {
            "dateMs": dateMs,
            "inDays": raw.in_days
        });
    }

    // The same with the name of its entry, null without one.
    function namedMark(raw: var): var {
        const coming = comingMark(raw);
        return coming === null || typeof raw.name !== "string" || raw.name === "" ? null : Object.assign(coming, {
            "name": raw.name
        });
    }

    // What the service sends is not trusted: anything that is not a list counts as an empty one,
    // and entries that are not objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }
}
