import QtQuick
import FrameTest
import Frame as Frame
import ".."

// Air quality and pollen where the source has no pollen forecast (outside Europe): the pollen
// line is left out instead of claiming there is none.
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in New York, and five minutes before it in seconds.
    readonly property double moment: 1782310176000
    readonly property int fetchedS: 1782309876
    readonly property var elsewhere: ({
            "current": {
                "temperature_c": 25,
                "code": 1,
                "is_day": true
            },
            "days": [],
            "hours": [],
            "uv_index_max": null,
            "fetched": {
                "forecast": root.fetchedS,
                "air": root.fetchedS
            },
            "air": {
                "european_aqi": 41,
                "pollen": null
            }
        })

    WeatherModel {
        id: model

        content: root.elsewhere
        context: ({
                "place": {
                    "name": "New York"
                }
            })
    }

    PluginTestCase {
        name: "WeatherAir"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = root.moment;
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
        }

        function test_pollen_unknown_is_left_out() {
            verify(model.hasAir, "the air quality is still shown and named");
            compare(model.extras.map(extra => extra.label), ["Luftqualität"]);
        }

        function test_pollen_known_but_none_still_says_so() {
            const quiet = JSON.parse(JSON.stringify(root.elsewhere));
            quiet.air.pollen = [];
            model.content = quiet;
            compare(model.extras.map(extra => extra.label), ["Luftqualität", "Pollen"]);
            model.content = root.elsewhere;
        }
    }
}
