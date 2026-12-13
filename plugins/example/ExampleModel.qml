import QtQuick

// Maps `data` of the example plugin (README.md) and its settings to what card and large view
// show. Whatever arrives is foreign: every field is checked, and a missing one gives an empty
// value instead of an error.
QtObject {
    id: root

    property var content: null
    property var settings: ({})

    readonly property string unit: settings?.unit === "weeks" ? "weeks" : "days"
    readonly property bool withWeekday: settings?.weekday !== false
    readonly property string heading: typeof settings?.title === "string" ? settings.title.trim() : ""
    // The chosen day {id, name, dateMs, days}, null without one.
    readonly property var chosen: entry(content?.chosen)
    // The days to come, the nearest first: [{id, name, dateMs, days, chosen}].
    readonly property var upcoming: (Array.isArray(content?.upcoming) ? content.upcoming : []).map(day => entry(day)).filter(day => day !== null)
    readonly property int dayOfYear: Number.isInteger(content?.day_of_year) ? content.day_of_year : 0
    readonly property int daysInYear: Number.isInteger(content?.days_in_year) ? content.days_in_year : 0
    // When the values were calculated in ms since 1970, NaN if unknown.
    readonly property real computedMs: Number.isFinite(content?.computed) ? content.computed * 1000 : NaN

    // A day of `data` in the form of the display, null if it is not usable.
    function entry(day: var): var {
        const dateMs = Date.parse(typeof day?.date === "string" ? day.date + "T12:00:00" : "");
        if (typeof day?.name !== "string" || !Number.isInteger(day?.days) || day.days < 0 || isNaN(dateMs))
            return null;
        return {
            "id": String(day.id),
            "name": day.name,
            "dateMs": dateMs,
            "days": day.days,
            "chosen": day.id === content?.chosen?.id
        };
    }
}
