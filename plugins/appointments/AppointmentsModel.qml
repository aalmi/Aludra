import QtQuick

// Maps `data` of the calendar plugin (README.md) to what card and large view show. Whatever
// arrives is foreign: every field is checked and an appointment that is not usable is left out.
// `now` decides what is over and which day is today: `data` is fetched every half hour and
// may be older while there is no network.
QtObject {
    id: root

    property var content: null
    property double now: 0
    // `status` of the plugin: "stale" while the last fetch as a whole failed. Then every calendar is
    // as old as it says, whatever its own state was.
    property string status: ""
    // name -> colour (AppointmentsLook)
    property var colors: ({})

    readonly property var states: ["ok", "stale", "denied", "unreadable"]
    readonly property int hourMs: 3600000
    // From this age on what a calendar said last is no longer taken for what is in it.
    readonly property int trustedMs: 86400000
    readonly property bool delivered: Array.isArray(content?.calendars)
    readonly property real today: startOfDay(now)
    // [{name, color, state, asOfMs, partly}] in the order of the user. The place of an entry is
    // its number, so one that is not usable keeps its place with empty values.
    readonly property var calendars: (delivered ? content.calendars : []).map(raw => ({
                "name": typeof raw?.name === "string" ? raw.name : "",
                "color": colors[raw?.colour] ?? colors.blue,
                "state": !states.includes(raw?.state) ? "unreadable" : raw.state === "ok" && status === "stale" ? "stale" : raw.state,
                "asOfMs": Number.isInteger(raw?.as_of) ? raw.as_of * 1000 : NaN,
                "partly": raw?.partly === true
            }))
    // The appointments that are not over, in the order of the data part:
    // {title, place, calendar, color, allDay, startMs, endMs, dayMs, lastMs, begun, order, heading}.
    // `dayMs` is the day it stands under (today for one that has begun before), `lastMs` its last
    // day, `heading` whether it is the first of its day.
    readonly property var appointments: {
        const rows = (Array.isArray(content?.events) ? content.events : []).map((raw, place) => root.appointment(raw, place)).filter(row => row !== null && !root.over(row));
        // One that began before midnight moves up to today, where it stands first. The sorting of
        // Qt mixes up what is equal, so the place in the data decides at last.
        rows.sort((a, b) => a.dayMs - b.dayMs || Number(b.begun) - Number(a.begun) || a.order - b.order);
        return rows.map((row, at) => Object.assign(row, {
                "heading": at === 0 || rows[at - 1].dayMs !== row.dayMs
            }));
    }
    readonly property int todayCount: appointments.filter(row => row.dayMs === today).length
    // The calendars that say nothing (any more), or whose appointments are not all shown.
    readonly property var troubled: calendars.filter(calendar => calendar.state !== "ok" || calendar.partly)
    // The first one that does not say what is in it now: the card must not claim an empty day. A
    // calendar that was read not long ago counts only where nothing else is left to show.
    readonly property var silent: calendars.find(calendar => root.isSilent(calendar)) ?? null
    // Whether "no appointments" would be true.
    readonly property bool certain: troubled.length === 0
    // Whether the data part left out what comes later.
    readonly property bool cut: content?.cut === true

    function isSilent(calendar: var): bool {
        if (calendar.state === "ok")
            return false;
        return calendar.state !== "stale" || !(now - calendar.asOfMs < trustedMs) || appointments.length === 0;
    }

    function startOfDay(ms: real): real {
        const date = new Date(ms);
        return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
    }

    // Midnight of a calendar day "YYYY-MM-DD" at the device. NaN for anything else.
    function dayStart(day: var): real {
        const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(typeof day === "string" ? day : "");
        return parts === null ? NaN : new Date(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3])).getTime();
    }

    function appointment(raw: var, place: int): var {
        const first = dayStart(raw?.first_day);
        const last = dayStart(raw?.last_day);
        const calendar = calendars[raw?.calendar];
        if (isNaN(first) || isNaN(last) || last < first || calendar === undefined)
            return null;
        const timed = Number.isInteger(raw.starts) && Number.isInteger(raw.ends) && raw.ends >= raw.starts;
        return {
            "title": typeof raw.title === "string" ? raw.title : "",
            "place": typeof raw.place === "string" ? raw.place : "",
            "calendar": calendar.name,
            "color": calendar.color,
            "allDay": !timed,
            "startMs": timed ? raw.starts * 1000 : NaN,
            "endMs": timed ? raw.ends * 1000 : NaN,
            "dayMs": Math.max(first, today),
            "lastMs": last,
            "begun": first < today,
            "order": place
        };
    }

    // An appointment without an end stays for an hour.
    function over(row: var): bool {
        if (row.allDay)
            return row.lastMs < today;
        return Math.max(row.endMs, row.endMs === row.startMs ? row.startMs + hourMs : 0) <= now;
    }

    // The appointments of a page that begins with `from`: its first one names its day in any case.
    function from(from: int, count: int): var {
        return appointments.slice(from, from + count).map((row, at) => at > 0 ? row : Object.assign({}, row, {
                "heading": true
            }));
    }
}
