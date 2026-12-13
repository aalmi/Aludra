import QtQuick

// The one place that knows the shape of the waste `data` (README.md of this plugin).
// Days become ms since 1970 (midnight at the device). Days that have passed are left out.
QtObject {
    id: root

    property var content: null
    property var settings: ({})
    property color fallbackColor
    // Name for a kind of waste the source does not name.
    property string unnamedKind: ""
    // The current time: `data` is refreshed twice a day and may still hold yesterday.
    property double now: 0

    // The source has delivered its dates (possibly none), false while no data has come.
    readonly property bool delivered: Array.isArray(content?.collections)
    readonly property string street: content?.street?.label ?? ""
    readonly property string place: settings?.town?.label ?? ""
    readonly property real today: {
        const date = new Date(now);
        return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
    }
    // {time, kinds: [{name, color}]}, the next day first.
    readonly property var pickups: records(content?.collections).map(day => ({
                "time": dayStart(day.date),
                "kinds": records(day.kinds).map(kind => ({
                            "name": kind.name ?? unnamedKind,
                            "color": kind.color ?? fallbackColor
                        }))
            })).filter(day => day.time >= today)

    // Midnight of a calendar day "YYYY-MM-DD" at the device, in ms since 1970.
    function dayStart(date: var): real {
        const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(typeof date === "string" ? date : "");
        return parts === null ? NaN : new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3])).getTime();
    }

    // What the service sends is not trusted: anything that is not a list counts as an empty one,
    // and entries that are not objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }
}
