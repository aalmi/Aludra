import QtQuick

// Example `data` of the calendar plugin for the tests of its display part, and what builds it.
// The clock of the tests stands at Wednesday, 24 June 2026, 10:09:36 in Berlin.
QtObject {
    readonly property double now: 1782288576000
    readonly property int midnight: 1782252000

    // A time of day (hours, may be 14.5) `day` days after today, in seconds since 1970.
    function at(day: int, hours: real): int {
        return midnight + Math.round((day * 24 + hours) * 3600);
    }

    function dayOf(day: int): string {
        return Qt.formatDate(new Date(now + day * 86400000), "yyyy-MM-dd");
    }

    function timed(title: string, day: int, from: real, to: real, more: var): var {
        return Object.assign({
            "title": title,
            "place": null,
            "starts": at(day, from),
            "ends": at(day, to),
            "first_day": dayOf(day),
            "last_day": dayOf(day + Math.floor(to / 24)),
            "calendar": 0
        }, more ?? {});
    }

    function whole(title: string, first: int, last: int): var {
        return {
            "title": title,
            "place": null,
            "starts": null,
            "ends": null,
            "first_day": dayOf(first),
            "last_day": dayOf(last),
            "calendar": 0
        };
    }

    function calendar(name: string, colour: string, more: var): var {
        return Object.assign({
            "id": name,
            "name": name,
            "colour": colour,
            "state": "ok",
            "as_of": 1782288000,
            "partly": false
        }, more ?? {});
    }

    function dataOf(events: var, calendars: var): var {
        return {
            "calendars": calendars ?? [calendar("Familie", "green")],
            "events": events
        };
    }

    readonly property var oma: whole("Geburtstag Oma", 0, 0)
    readonly property var dentist: timed("Zahnarzt Mia", 0, 15, 15.75, {
        "place": "Praxis am Markt"
    })
    readonly property var training: timed("Fußball Jonas", 1, 17, 18, {
        "calendar": 1
    })
    readonly property var camping: whole("Zelten am See", 3, 5)
    readonly property var two: [calendar("Familie", "green"), calendar("Arbeit", "blue")]
    readonly property var plain: dataOf([oma, dentist, training, camping], two)
    readonly property var nothing: dataOf([])
    readonly property var busy: dataOf(Array.from({
        "length": 9
    }, (unused, place) => timed("Termin " + (place + 1), 0, 11 + place, 11.5 + place)))
    readonly property var many: dataOf(Array.from({
        "length": 40
    }, (unused, place) => timed("Termin " + (place + 1), Math.floor(place / 3), 18 + place % 3, 19 + place % 3)))
    readonly property var troubled: dataOf([timed("Workshop mit dem ganzen Team zur Planung des Herbstes und des Winters", 0, 14, 38, {
            "place": "Tagungszentrum am alten Hafen, zweiter Stock, Raum Musterstadt"
        }), dentist], [calendar("Gemeinsamer Kalender der Familie", "pink", {
            "state": "denied",
            "as_of": null
        }), calendar("Arbeit", "nonsense", {
            "state": "stale"
        }), calendar("Verein", "red", {
            "state": "unreadable"
        }), calendar("Schule", "teal", {
            "partly": true
        })])
}
