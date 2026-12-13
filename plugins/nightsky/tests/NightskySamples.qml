import QtQuick

// Example `data` of the plugin for the tests of its display part, as the data part writes it:
// a summer night in Berlin, 24 to 25 June 2026 by the clock of the checks.
QtObject {
    id: root

    // Times of day in Berlin as Unix seconds.
    readonly property int fetched: 1782284400 // 9:00
    readonly property int morning: 1782288000 // 10:00, from when the examples count as "afternoon"
    readonly property int noon: 1782295200 // 12:00
    readonly property int sunset: 1782326281 // 20:38
    readonly property int alert: 1782331200 // 22:00, an hour before the frame rests
    readonly property int auroraFrom: 1782334800 // 23:00
    readonly property int darkFrom: 1782335558 // 23:12
    readonly property int meteorsFrom: 1782335783 // 23:16
    readonly property int moonset: 1782342547 // 1:09
    readonly property int darkUntil: 1782349843 // 3:10
    readonly property int auroraUntil: 1782353183 // 4:06
    readonly property int sunrise: 1782359124 // 5:45

    readonly property var perseids: ({
            "shower": "perseids",
            "peak": 1782353493,
            "zenith_rate": 100,
            "speed_km_s": 59,
            "active_from": "07-17",
            "active_until": "08-24",
            "level": "many",
            "from": meteorsFrom,
            "until": darkUntil,
            "azimuth_deg": 48,
            "altitude_deg": 45,
            "moonlit": false,
            "alert_at": alert
        })
    readonly property var calm: forecast("unlikely", 2.33, null, null)
    readonly property var storm: forecast("possible", 6.33, auroraFrom, auroraUntil)
    readonly property var strongStorm: forecast("likely", 7.33, auroraFrom, auroraUntil)
    readonly property var clear: ({
            "percent": 20,
            "overcast": false
        })

    // A shower, a calm forecast, a mostly clear sky.
    readonly property var shower: night(perseids, calm, clear, [])
    readonly property var aurora: night(null, storm, clear, [])
    // Both, with a bright moon until an hour after midnight.
    readonly property var both: night(perseids, strongStorm, clear, [[sunset, moonset]])
    readonly property var quiet: night(null, calm, null, [])
    readonly property var overcast: night(perseids, calm, {
        "percent": 92,
        "overcast": true
    }, [])
    // A place where it does not get dark at this time of the year.
    readonly property var bright: Object.assign(night(null, null, null, []), {
        "night": null
    })
    readonly property var contents: ({
            "shower": shower,
            "aurora": aurora,
            "both": both,
            "quiet": quiet,
            "overcast": overcast,
            "bright": bright
        })

    function forecast(level: string, kp: real, begin: var, end: var): var {
        return {
            "level": level,
            "kp_max": kp,
            "possible_kp": 5.9,
            "likely_kp": 6.9,
            "magnetic_latitude": 52.2,
            "from": begin,
            "until": end,
            "azimuth_deg": 0,
            "kp": [[auroraFrom, kp]],
            "fetched": fetched,
            "alert_at": begin === null ? null : alert
        };
    }

    function night(meteors: var, auroraForecast: var, clouds: var, moonUp: var): var {
        return {
            "place": {
                "lat": 52.52,
                "lon": 13.405
            },
            "night": {
                "sunset": sunset,
                "sunrise": sunrise,
                "dark_from": darkFrom,
                "dark_until": darkUntil,
                "depth": "astronomical",
                "show_from": morning,
                "moon": {
                    "illuminated_percent": moonUp.length > 0 ? 84 : 0,
                    "up": moonUp
                }
            },
            "meteors": meteors,
            "aurora": auroraForecast,
            "clouds": clouds,
            "upcoming": [
                {
                    "shower": "delta_aquariids",
                    "peak": 1785414505,
                    "zenith_rate": 25
                },
                {
                    "shower": "perseids",
                    "peak": 1786587091,
                    "zenith_rate": 100
                },
                {
                    "shower": "draconids",
                    "peak": 1791509217,
                    "zenith_rate": 5
                },
                {
                    "shower": "orionids",
                    "peak": 1792607746,
                    "zenith_rate": 20
                }
            ],
            "fetched": fetched,
            "error": null
        };
    }

    // A copy of an example with one of its parts changed field by field.
    function changed(content: var, part: string, changes: var): var {
        const copy = JSON.parse(JSON.stringify(content));
        copy[part] = Object.assign(copy[part] ?? {}, changes);
        return copy;
    }
}
