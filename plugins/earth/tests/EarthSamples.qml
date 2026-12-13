import QtQuick

// Example `data` of "Erde jetzt" for the tests of its display part, as the data part writes it.
QtObject {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin. `example` was calculated five minutes before.
    readonly property double moment: 1782288576000
    readonly property double computedMs: 1782288276000
    readonly property int minuteMs: 60000
    readonly property int hourMs: 3600000
    readonly property var berlin: ({
            "lat": 52.52,
            "lon": 13.405
        })
    readonly property var example: ({
            "computed": 1782288276,
            "sun": {
                "lat": 23.405,
                "lon": 59.459
            },
            "place": berlin,
            "state": "day",
            "events": [root.event(1782329612, "set"), root.event(1782332624, "dusk"), root.event(1782352442, "dawn"), root.event(1782355451, "rise"), root.event(1782416014, "set")]
        })
    readonly property var withoutPlace: ({
            "computed": 1782288276,
            "sun": {
                "lat": 23.405,
                "lon": 59.459
            },
            "place": null,
            "state": null,
            "events": []
        })
    readonly property var berlinContext: ({
            "place": {
                "name": "Berlin",
                "lat": 52.52,
                "lon": 13.405
            }
        })
    // The height of the sun in Berlin on 24 June 2026 (sunset 21:33, sunrise 04:44), in degrees.
    readonly property var sunHeights: [
        {
            "tag": "morning",
            "now": root.moment,
            "lit": true,
            "height": 44.5
        },
        {
            "tag": "true noon",
            "now": 1782299400000,
            "lit": true,
            "height": 60.9
        },
        {
            "tag": "just before sunset",
            "now": 1782329000000,
            "lit": true,
            "height": 0.5
        },
        {
            "tag": "midnight",
            "now": 1782342600000,
            "lit": false,
            "height": -14.1
        }
    ]

    function event(at: int, kind: string): var {
        return {
            "at": at,
            "kind": kind
        };
    }
}
