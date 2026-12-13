pragma ComponentBehavior: Bound
import QtQuick
import Frame

// A group of rows that set a moment part by part (hour, minute, day, month, year), each with a
// stepper in steps of one that runs around at its end. A shorter month takes the day along. The
// one place for this: "Datum und Uhrzeit", the page of a `date` setting and a day among the
// fields of a list entry use it.
ListGroup {
    id: root

    // The parts that get a row, in their order: "hour", "minute", "day", "month", "year".
    required property list<string> parts
    // The parts of the moment as numbers. Month from 1. A moment without `year` is a day of
    // any year: its February has 29 days.
    property var moment: ({})
    property int firstYear: 1900
    property int lastYear: 2199
    readonly property int leapYear: 2000
    readonly property var titles: ({
            "hour": Texts.hour,
            "minute": Texts.minute,
            "day": Texts.day,
            "month": Texts.month,
            "year": Texts.year
        })

    // A stepper was used. `next` is the moment after it.
    signal stepped(next: var)

    // The parts of a day as a `date` setting stores it ("2027-12-24", "12-24"), or of today
    // where it is not set. With a year (within the limits) only if `withYear`.
    function dayFrom(value: var, withYear: bool): var {
        const now = new Date(Device.now());
        const parts = Texts.dateParts(value) ?? {
            "month": now.getMonth() + 1,
            "day": now.getDate()
        };
        const day = {
            "month": parts.month,
            "day": parts.day
        };
        if (withYear)
            day.year = Math.max(firstYear, Math.min(lastYear, parts.year ?? now.getFullYear()));
        return day;
    }

    function daysInMonth(of: var): int {
        return new Date(of.year ?? leapYear, of.month, 0).getDate();
    }

    function limits(part: string): var {
        return ({
                "hour": [0, 23],
                "minute": [0, 59],
                "day": [1, daysInMonth(moment)],
                "month": [1, 12],
                "year": [firstYear, lastYear]
            })[part];
    }

    function step(part: string, direction: int) {
        const range = limits(part);
        const next = Object.assign({}, moment);
        next[part] += direction;
        if (next[part] > range[1])
            next[part] = range[0];
        if (next[part] < range[0])
            next[part] = range[1];
        // A shorter month takes the day along (31 March -> 30 April).
        next.day = Math.min(next.day, daysInMonth(next));
        stepped(next);
    }

    function shown(part: string): string {
        if (part === "month")
            return Texts.months[moment.month - 1] ?? "";
        if (part === "hour" || part === "minute")
            return Texts.shownTwoDigits(moment[part] ?? 0);
        return moment[part] === undefined ? "" : Texts.plainNumber(moment[part]);
    }

    Repeater {
        model: root.parts

        ListRow {
            id: row

            required property string modelData

            objectName: modelData
            title: root.titles[modelData]
            tappable: false
            value: root.shown(modelData)
            valueColor: Style.colorTextPrimary
            valueMinWidth: modelData === "month" ? Style.stepperValueWideWidth : Style.stepperValueMinWidth

            Stepper {
                objectName: "stepper"
                onStepped: direction => root.step(row.modelData, direction)
            }
        }
    }
}
