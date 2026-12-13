import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The place of the frame stays in view at every hour of the day, also at night, in card and
// large view: the globe faces the place, not the sun, and the mark is there. Seen on the device
// as a fault ("Kugel zeigt die Tagseite, der eigene Ort fehlt", 26 November 2026, 22:50 in
// Central Europe). Here the same moment and the hours around it.
Item {
    id: root

    // As the data part calculated it on 26 November 2026, 22:50 in Berlin.
    readonly property var night: ({
            "computed": 1795729800,
            "sun": {
                "lat": -21.064,
                "lon": -150.648
            },
            "place": {
                "lat": 52.52,
                "lon": 13.405
            },
            "state": "night",
            "events": [
                {
                    "at": 1795759708,
                    "kind": "dawn"
                },
                {
                    "at": 1795762089,
                    "kind": "rise"
                },
                {
                    "at": 1795791605,
                    "kind": "set"
                },
                {
                    "at": 1795793986,
                    "kind": "dusk"
                }
            ]
        })
    readonly property var berlin: ({
            "place": {
                "name": "Berlin",
                "lat": 52.52,
                "lon": 13.405
            }
        })
    readonly property double computedMs: night.computed * 1000
    readonly property int hourMs: 3600000

    width: 900
    height: 560

    Card {
        id: card

        width: 255
        height: 170
        content: root.night
        context: root.berlin
    }

    Detail {
        id: detail

        x: 270
        width: 600
        height: 560
        content: root.night
        context: root.berlin
        settings: ({
                "turn": false
            })
    }

    PluginTestCase {
        name: "EarthPlace"

        function cleanup() {
            card.active = false;
            detail.active = false;
            Frame.Device.frozenNowMs = NaN;
        }

        function globeOf(part: var): var {
            if (part.markShown !== undefined)
                return part;
            for (const child of part.children) {
                const found = globeOf(child);
                if (found !== null)
                    return found;
            }
            return null;
        }

        // The sine of the height of the sun at the mark, from what the globe shows.
        function sunAtMark(globe: var): real {
            const radius = globe.diameter / 2;
            const x = (globe.mark.x - globe.width / 2) / radius;
            const y = (globe.height / 2 - globe.mark.y) / radius;
            const light = globe.lightDirection.normalized();
            return x * light.x + y * light.y + Math.sqrt(Math.max(0, 1 - x * x - y * y)) * light.z;
        }

        // From the moment of the calculation through the next day (the data lists what happens
        // until then). The sun goes once nearly round the globe.
        function test_place_stays_in_view_around_the_clock_data(): var {
            const hours = [];
            for (let hour = 0; hour <= 20; hour += 2)
                hours.push({
                    "tag": "computed + " + hour + " h",
                    "now": root.computedMs + hour * root.hourMs
                });
            return hours;
        }

        function test_place_stays_in_view_around_the_clock(sample: var) {
            for (const part of [card, detail]) {
                part.active = false;
                Frame.Device.frozenNowMs = sample.now;
                part.active = true;
                const globe = globeOf(part);
                fuzzyCompare(globe.centerLongitude, 13.405, 0.001);
                verify(globe.markShown, "the place is in view");
                verify(globe.mark.y < globe.height / 2, "Berlin above the centre");
                const lit = sunAtMark(globe) > 0;
                compare(lit, part.earth.state === "day", "lit as the state says");
            }
        }

        function test_at_night_the_place_faces_away_from_the_sun() {
            Frame.Device.frozenNowMs = root.computedMs;
            detail.active = true;
            compare(detail.earth.state, "night");
            const globe = detail.globe;
            verify(globe.lightDirection.z < -0.9, "the sun is behind the globe: " + globe.lightDirection.z);
            verify(sunAtMark(globe) < -0.2);
        }
    }
}
