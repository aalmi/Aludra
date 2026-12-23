import QtQuick
import Frame

// The words of the calendar plugin in the language of the frame (texts/<language>.json, German
// the source). Titles, places and names of calendars are the user's own and stay as they are.
Words {
    id: root

    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string allDay: words.allDay
    readonly property string untitled: words.untitled
    readonly property string nothing: words.nothing
    readonly property string nothingReadable: words.nothingReadable
    readonly property string loading: words.loading
    readonly property string separator: words.separator
    readonly property int dayMs: 86400000

    function name(row: var): string {
        return row.title === "" ? untitled : row.title;
    }

    // Beside the title: "18:00", "bis 14:00" for one that began on a day before and ends today,
    // "Ganztägig" for one that takes the whole day.
    function time(row: var, today: real): string {
        if (row.allDay || (row.begun && row.lastMs > today))
            return allDay;
        return row.begun ? until(Texts.clockTime(row.endMs)) : Texts.clockTime(row.startMs);
    }

    // The same on the card, where a whole day needs no word.
    function shortTime(row: var, today: real): string {
        const shown = time(row, today);
        return shown === allDay ? "" : shown;
    }

    // Below the time: "19:30", "" where the end is another day (it stands in the line) or none.
    function end(row: var): string {
        const sameTime = row.allDay || row.begun || row.endMs === row.startMs || row.endMs - row.startMs >= dayMs;
        return sameTime ? "" : Texts.clockTime(row.endMs);
    }

    function until(end: string): string {
        return text("until", {
            "end": end
        });
    }

    // "bis Sa, 26. Dezember · Musterstadt · Arbeit". The calendar only where there are several.
    function line(row: var, today: real, several: bool): string {
        const days = row.lastMs > row.dayMs && (row.allDay || row.endMs - row.startMs >= dayMs || (row.begun && row.lastMs > today));
        return [days ? until(Texts.weekdayAndDay(row.lastMs)) : "", row.place, several ? row.calendar : ""].filter(part => part !== "").join(separator);
    }

    // `certain`: every calendar was read, and all of it.
    function empty(delivered: bool, certain: bool): string {
        return !delivered ? loading : certain ? nothing : nothingReadable;
    }

    // "2 weitere heute · Nicht abrufbar: Arbeit"
    function foot(more: int, calendar: string): string {
        return [more > 0 ? moreToday(more) : "", calendar !== "" ? silent(calendar) : ""].filter(part => part !== "").join(separator);
    }

    function cut(count: int): string {
        return text("cut", {
            "count": count
        });
    }

    function moreToday(count: int): string {
        return counted("moreToday", count);
    }

    function silent(calendar: string): string {
        return text("silent", {
            "name": calendar
        });
    }

    // What is wrong with a calendar, for the large view.
    function trouble(calendar: var): string {
        const values = {
            "name": calendar.name,
            "asOf": isNaN(calendar.asOfMs) ? "" : Texts.dateAndClock(calendar.asOfMs)
        };
        if (calendar.state === "denied")
            return text("denied", values);
        if (calendar.state === "unreadable")
            return text("unreadable", values);
        if (calendar.state === "stale")
            return isNaN(calendar.asOfMs) ? silent(calendar.name) : text("stale", values);
        return text("partly", values);
    }

    // "1–5 von 23", or "" while everything fits one page
    function shownRange(first: int, shown: int, count: int): string {
        return shown >= count ? "" : text("shownRange", {
            "first": first + 1,
            "last": first + shown,
            "count": count
        });
    }
}
