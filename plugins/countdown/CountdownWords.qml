import QtQuick
import Frame

// The words of the countdown plugin in the language of the frame (texts/<language>.json, German
// the source): how far away a day is ("Noch 23 Tage", "Seit 997 Tagen", "vor 5 Tagen",
// "Morgen"). Every amount is a whole text with its plural forms. Forms of dates and numbers
// come from `Texts` of the frame.
Words {
    id: root

    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string marksTitle: words.marksTitle
    readonly property string today: words.today
    readonly property string tomorrow: words.tomorrow
    readonly property string yesterday: words.yesterday
    readonly property string leadUntil: words.leadUntil
    readonly property string leadSince: words.leadSince
    readonly property string leadAgo: words.leadAgo
    readonly property string separator: words.separator
    readonly property string listSeparator: words.listSeparator
    // From this number on the thousands are set apart ("10.000"). "1000" reads better without.
    readonly property int groupedFrom: 10000

    // "997", "10.000"
    function number(value: int): string {
        return value < groupedFrom ? Texts.plainNumber(value) : Texts.number(value, 0);
    }

    // The plural form of `forms` that fits `count`, with the number written by `number`.
    function amountIn(forms: var, count: int, values: var): string {
        return Texts.counted(forms, count, Object.assign({
            "count": number(count)
        }, values ?? {}));
    }

    // "Tag", "Tage": the word beside a large number.
    function unit(key: string, count: int): string {
        return Texts.counted(words.units[key], count, null);
    }

    // "23 Tage", "1 Jahr"
    function amount(key: string, count: int): string {
        return amountIn(words.amounts[key], count, null);
    }

    // The three parts of the large line of the card: {label, count, unit}. A round number reached
    // today reads "Heute · 1000 · Tage", one that comes soon "In 3 Tagen · 1000 · Tage". Without
    // a number the word stands alone ("Morgen").
    function lead(entry: var): var {
        if (roundToday(entry))
            return parts(today, entry.mark.value, unit(entry.mark.unit, entry.mark.value));
        if (entry.state === "today")
            return parts("", 0, today);
        if (entry.announced !== null)
            return parts(aheadLead(entry.announced.inDays), entry.announced.value, unit(entry.announced.unit, entry.announced.value));
        if (entry.days === 1)
            return parts("", 0, entry.state === "until" ? tomorrow : yesterday);
        if (entry.state === "until")
            return parts(leadUntil, entry.days, unit("days", entry.days));
        return parts(entry.state === "since" ? leadSince : leadAgo, entry.days, Texts.counted(words.daysAfterLead, entry.days, null));
    }

    // An entry that counts since a day reaches a round number today.
    function roundToday(entry: var): bool {
        return entry.mark !== null;
    }

    // A word that says its number by itself (Arabic يومان) stands without the figure.
    function parts(label: string, count: int, unitWord: string): var {
        return {
            "label": label,
            "count": count > 0 && !Texts.wordSaysCount(count) ? number(count) : "",
            "unit": unitWord
        };
    }

    // How far away an entry is, in one short text: "Heute", "Morgen", "in 23 Tagen", "997 Tage",
    // "Gestern", "vor 5 Tagen".
    function distance(entry: var): string {
        if (entry.state === "today" || roundToday(entry))
            return today;
        if (entry.days === 1)
            return entry.state === "until" ? tomorrow : yesterday;
        if (entry.state === "since")
            return amount("days", entry.days);
        return amountIn(entry.state === "until" ? words.inDays : words.daysAgo, entry.days, null);
    }

    // "Morgen", "in 12 Tagen"
    function ahead(days: int): string {
        return days === 1 ? tomorrow : amountIn(words.inDays, days, null);
    }

    // The same at the head of the card: "Morgen", "In 12 Tagen".
    function aheadLead(days: int): string {
        return days === 1 ? tomorrow : amountIn(words.inDaysLead, days, null);
    }

    // "2 Jahre, 8 Monate, 24 Tage". Parts that are zero are left out.
    function span(span: var): string {
        return ["years", "months", "days"].filter(key => span[key] > 0).map(key => amount(key, span[key])).join(listSeparator);
    }

    // The same time in whole weeks: "142 Wochen". "" before the first week is over.
    function weeks(span: var): string {
        return span.weeks > 0 ? amount("weeks", span.weeks) : "";
    }

    // "1. März 2024 · 2 Jahre" from "1. März 2024" and "2 Jahre". An empty part is left out.
    function joined(pieces: var): string {
        return pieces.filter(piece => piece !== "").join(separator);
    }

    // "1000 Tage Mia", "3 Jahre Mia"
    function mark(mark: var): string {
        return amountIn(words.marks[mark.unit], mark.value, {
            "name": mark.name
        });
    }

    // "1. März 2024". With the weekday "Sa, 10. Juli 2027".
    function date(ms: real, withWeekday: bool): string {
        return withWeekday ? text("weekdayAndDate", {
            "weekday": Texts.weekdayShort(ms),
            "date": Texts.fullDate(ms)
        }) : Texts.fullDate(ms);
    }

    // The line below the name of an entry: its date, and before it the round number it has
    // reached today ("1000 Tage · 1. März 2024"). A day still ahead shows its weekday.
    function entryLine(entry: var): string {
        const day = date(entry.dateMs, entry.state === "until" || entry.state === "today");
        return roundToday(entry) ? joined([amount(entry.mark.unit, entry.mark.value), day]) : day;
    }

    // "Mittwoch, 25. November 2026"
    function longDate(ms: real): string {
        return isNaN(ms) ? "" : Texts.longDateWithYear(ms);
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
