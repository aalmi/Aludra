import QtQuick
import Frame

// The words of the example plugin in the language of the frame: one file per language in
// texts/ (de.json is the source, a language without a file is shown in English, else German).
// The properties name the texts, so that qmllint finds a name that does not exist. Sentences
// with values are whole sentences with placeholders, never put together from pieces here.
// Forms of dates and numbers come from `Texts` of the frame.
Words {
    id: root

    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string largeTitle: words.largeTitle
    readonly property string today: words.today
    // The units the large view offers, by their value in the setting `unit`.
    readonly property var units: words.units

    // Less than a week stays days. Begun weeks do not count.
    function inWeeks(days: int, unit: string, daysPerWeek: int): bool {
        return unit === "weeks" && days >= daysPerWeek;
    }

    function amount(days: int, unit: string, daysPerWeek: int): int {
        return inWeeks(days, unit, daysPerWeek) ? Math.floor(days / daysPerWeek) : days;
    }

    // "29" or, in weeks, "4". "" on the day itself and where the word says the number by itself
    // (Arabic يومان).
    function count(days: int, unit: string, daysPerWeek: int): string {
        const shown = amount(days, unit, daysPerWeek);
        return days === 0 || Texts.wordSaysCount(shown) ? "" : Texts.plainNumber(shown);
    }

    // "Tage", "Tag", "Wochen", "Woche": the word beside the large number. "Heute" on the day
    // itself.
    function unitWord(days: int, unit: string, daysPerWeek: int): string {
        if (days === 0)
            return today;
        return Texts.counted(words[inWeeks(days, unit, daysPerWeek) ? "weeks" : "days"], amount(days, unit, daysPerWeek), null);
    }

    // "183 Tage", "26 Wochen" in one line. "Heute" on the day itself.
    function distance(days: int, unit: string, daysPerWeek: int): string {
        if (days === 0)
            return today;
        return counted(inWeeks(days, unit, daysPerWeek) ? "weeksCount" : "daysCount", amount(days, unit, daysPerWeek), null);
    }

    // "Noch" above the number. Nothing on the day itself, where no number stands.
    function heading(days: int): string {
        return days === 0 ? "" : title;
    }

    // "bis Heiligabend". On the day itself only the name.
    function target(name: string, days: int): string {
        return days === 0 ? name : text("until", {
            "name": name
        });
    }

    // "Do, 24. Dezember" or "24. Dezember"
    function date(ms: real, withWeekday: bool): string {
        return withWeekday ? Texts.weekdayAndDay(ms) : Texts.dayMonth(ms);
    }

    // "Tag 329 von 365"
    function yearLine(dayOfYear: int, daysInYear: int): string {
        return dayOfYear > 0 ? text("yearLine", {
            "day": dayOfYear,
            "days": daysInYear
        }) : "";
    }
}
