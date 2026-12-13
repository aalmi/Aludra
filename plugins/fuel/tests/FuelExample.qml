import QtQuick

// The example the tests of the fuel prices share: six stations in Berlin, one of them closed, one
// without E5 and one far away, with the course of the prices at two of them, at a fixed moment.
QtObject {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin. `midnight` is the start of that day in s.
    readonly property double moment: 1782288576000
    readonly property int midnight: 1782252000
    readonly property int hour: 3600
    readonly property string longName: "Freie Tankstelle Lindenhof mit einem sehr langen Namen"

    function id(number: int): string {
        return "00000000-0000-4000-8000-" + String(number).padStart(12, "0");
    }

    function station(number: int, brand: string, distance: real, open: bool, e5: var, e10: var, diesel: var): var {
        return {
            "id": root.id(number),
            "brand": brand,
            "name": number === 4 ? root.longName : brand + " Station",
            "street": "Beispielallee " + number,
            "post_code": "10115",
            "place": "Berlin",
            "distance_km": distance,
            "open": open,
            "e5": e5,
            "e10": e10,
            "diesel": diesel
        };
    }

    readonly property var example: ({
            "place": {
                "lat": 52.52,
                "lon": 13.405
            },
            "radius_km": 5,
            "stations": [root.station(1, "NORDTANK", 0.8, true, 1.739, 1.679, 1.589), root.station(2, "Spreetank", 1.4, true, 1.719, 1.659, 1.569), root.station(3, "HAVEL OIL", 2.1, true, 1.759, 1.699, 1.609), root.station(4, "", 2.9, false, 1.699, null, 1.549), root.station(5, "STERN", 3.6, true, null, null, 1.599), root.station(6, "Spreetank", 12.4, true, 1.729, 1.669, 1.579)],
            "history": {
                [root.id(2)]: [[root.midnight - 25 * root.hour, 1.749, 1.689, 1.599], [root.midnight - 18 * root.hour, 1.789, 1.729, 1.639], [root.midnight - 6 * root.hour, 1.709, 1.649, 1.559], [root.midnight + 5 * root.hour, 1.779, 1.719, 1.629], [root.midnight + 8 * root.hour, 1.739, null, 1.589], [root.midnight + 9 * root.hour, 1.719, 1.659, 1.569]],
                [root.id(4)]: [[root.midnight + 9 * root.hour, 1.699, null, 1.549]]
            },
            "fetched": 1782288276,
            "asked": 1782288276,
            "error": null
        })
    readonly property var berlin: ({
            "place": {
                "name": "Berlin",
                "lat": 52.52,
                "lon": 13.405
            }
        })

    // Settings as a display sees them, with `changes` over the defaults.
    function chosen(changes: var): var {
        return Object.assign({
            "fuel": "e5",
            "radius_km": 5,
            "sort": "price",
            "favourite": null,
            "key": true
        }, changes);
    }
}
