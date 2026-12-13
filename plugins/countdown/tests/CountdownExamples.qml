import QtQuick

// Example `data` of the countdown plugin for the tests of its display part, and what builds it.
QtObject {
    function entry(name: string, state: string, days: int, date: string, more: var): var {
        return Object.assign({
            "name": name,
            "state": state,
            "days": days,
            "date": date,
            "span": null,
            "anniversary": null,
            "mark": null,
            "next": null,
            "soon": false
        }, more);
    }

    function coming(name: string, unit: string, value: int, date: string, inDays: int): var {
        return {
            "name": name,
            "unit": unit,
            "value": value,
            "date": date,
            "in_days": inDays
        };
    }

    function spanOf(years: int, months: int, days: int, weeks: int): var {
        return {
            "span": {
                "years": years,
                "months": months,
                "days": days,
                "weeks": weeks
            }
        };
    }

    readonly property var holiday: entry("Sommerurlaub", "until", 247, "2027-07-10", {})
    readonly property var mia: entry("Mia", "since", 979, "2024-03-01", spanOf(2, 8, 4, 139))
    readonly property var home: entry("Einzug", "since", 2653, "2019-08-01", spanOf(7, 3, 4, 379))
    // An ordinary day: nothing is due and nothing is soon.
    readonly property var plain: ({
            "today": "2026-11-05",
            "entries": [holiday, mia, home],
            "marks": [coming("Mia", "days", 1000, "2026-11-26", 21), coming("Mia", "years", 3, "2027-03-01", 116), coming("Einzug", "days", 3000, "2027-10-18", 347)]
        })
    // The day Mia is 1000 days old.
    readonly property var round: ({
            "today": "2026-11-26",
            "entries": [entry("Mia", "since", 1000, "2024-03-01", Object.assign(spanOf(2, 8, 25, 142), {
                    "mark": {
                        "unit": "days",
                        "value": 1000
                    }
                })), holiday, home],
            "marks": [coming("Mia", "years", 3, "2027-03-01", 95)]
        })
    // Twenty entries, more than a page of the large view holds.
    readonly property var many: ({
            "today": "2026-11-05",
            "entries": Array.from({
                "length": 20
            }, (unused, place) => entry("Anlass " + (place + 1), "until", 10 * (place + 1), "2027-01-01", {})),
            "marks": []
        })

    function leading(first: var): var {
        return {
            "today": "2026-11-05",
            "entries": [first, home],
            "marks": []
        };
    }
}
