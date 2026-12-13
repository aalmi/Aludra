import QtQuick

// Example `data` of the rain radar for the tests of its display part, as the data part writes it.
QtObject {
    id: root

    // 24 June 2026 in Berlin: the forecast begins at 10:05 and was fetched at 10:09.
    readonly property int hourBegan: 1782288300
    readonly property int fetched: 1782288540
    readonly property real fetchedMs: fetched * 1000
    readonly property int minuteMs: 60000
    // Rain from 10:20 to 10:50, at most 2.4 mm/h.
    readonly property var shower: radar([0, 0, 0, 0.6, 1.8, 2.4, 2.4, 1.2, 0.6, 0, 0, 0], [spell(15, 45, 2.4)])
    // Rain that is falling and stops at 10:40.
    readonly property var raining: radar([3.6, 6, 7.2, 4.8, 2.4, 1.2, 0.36, 0, 0, 0, 0, 0], [spell(0, 35, 7.2)])
    readonly property var lasting: radar([4.8, 6, 9.6, 12, 14.4, 12, 9.6, 8.4, 7.2, 6, 6, 4.8], [spell(0, null, 14.4)])
    readonly property var dry: radar([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], [])
    // The coarser source: four steps from 10:00 on, rain from 10:15.
    readonly property var fallback: ({
            "place": {
                "lat": 48.21,
                "lon": 16.37
            },
            "source": "open_meteo",
            "step_min": 15,
            "measured": null,
            "bars": [0, 0.8, 2.4, 0.4].map((rate, place) => ({
                        "time": hourBegan - 300 + place * 900,
                        "mm_h": rate
                    })),
            "spells": [spell(10, null, 2.4)],
            "fetched": fetched
        })

    function spell(startsMin: int, endsMin: var, peak: real): var {
        return {
            "starts": hourBegan + startsMin * 60,
            "ends": endsMin === null ? null : hourBegan + endsMin * 60,
            "peak_mm_h": peak
        };
    }

    function radar(rates: var, spells: var): var {
        return {
            "place": {
                "lat": 52.52,
                "lon": 13.405
            },
            "source": "dwd_radar",
            "step_min": 5,
            "measured": hourBegan - 300,
            "bars": rates.map((rate, place) => ({
                        "time": hourBegan + place * 300,
                        "mm_h": rate
                    })),
            "spells": spells,
            "fetched": fetched
        };
    }

    function chosen(changes: var): var {
        return Object.assign({
            "only_rain": true,
            "alert_min": "15"
        }, changes);
    }
}
