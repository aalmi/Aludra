import QtQuick
import FrameTest
import Frame as Frame
import ".."

// "Erde jetzt" without a picture: the mapping of `data`, how the clock moves it on, what lies
// below the sun, and the sentences.
Item {
    id: root

    width: 300
    height: 200

    EarthSamples {
        id: samples
    }

    EarthWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    EarthWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    EarthRegions {
        id: regions
    }

    EarthModel {
        id: model

        content: samples.example
        context: samples.berlinContext
        now: samples.moment
    }

    PluginTestCase {
        name: "EarthModel"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = samples.moment;
            model.content = samples.example;
            model.now = samples.moment;
        }

        function cleanup() {
            Frame.Texts.language = Frame.Texts.sourceLanguage;
            Frame.Device.frozenNowMs = NaN;
        }

        function test_mapping() {
            verify(model.sunKnown);
            verify(model.placeKnown);
            compare(model.placeName, "Berlin");
            compare(model.placeLatitude, 52.52);
            compare(model.sunLatitude, 23.405);
            compare(model.events.length, 5);
            compare(model.events[0].at, 1782329612000);
        }

        function test_clock_moves_the_sun_fifteen_degrees_west_per_hour() {
            // Five minutes after the calculation: a degree and a quarter further west.
            fuzzyCompare(model.sunLongitude, 59.459 - 1.25, 0.001);
            model.now = samples.moment + samples.hourMs;
            fuzzyCompare(model.sunLongitude, 59.459 - 16.25, 0.001);
            compare(model.sunLatitude, 23.405);
            // Half a day later the sun stands on the other side, counted from -180 to 180.
            model.now = samples.computedMs + 12 * samples.hourMs;
            fuzzyCompare(model.sunLongitude, 59.459 - 180, 0.001);
            model.now = samples.computedMs + 23 * samples.hourMs;
            fuzzyCompare(model.sunLongitude, 59.459 + 15, 0.001);
        }

        function test_longitudes_are_wrapped() {
            compare(model.wrapped(190), -170);
            compare(model.wrapped(-190), 170);
            compare(model.wrapped(540), -180);
            compare(model.wrapped(-45), -45);
        }

        function test_state_follows_the_listed_events_with_the_clock() {
            compare(model.state, "day");
            compare(model.nextSunEvent.kind, "set");
            model.now = 1782329612000 - 1;
            compare(model.state, "day");
            model.now = 1782329612000;
            compare(model.state, "twilight");
            compare(model.nextSunEvent.kind, "rise");
            model.now = 1782332624000;
            compare(model.state, "night");
            model.now = 1782352442000;
            compare(model.state, "twilight");
            model.now = 1782355451000;
            compare(model.state, "day");
            compare(model.nextSunEvent.at, 1782416014000);
            model.now = 1782416014000;
            compare(model.state, "twilight");
            compare(model.nextSunEvent, null);
        }

        function test_a_clock_set_back_finds_its_state_in_the_earlier_changes() {
            const content = Object.assign({}, samples.example, {
                "state": "night",
                "earlier": [samples.event(1782180000, "dawn"), samples.event(1782183000, "rise"), samples.event(1782243000, "set"), samples.event(1782246000, "dusk")]
            });
            model.content = content;
            // The data part ran while the clock was half a day ahead and said "night".
            model.now = samples.computedMs;
            compare(model.state, "night");
            model.now = 1782243000000 - 1;
            compare(model.state, "day");
            model.now = 1782243000000;
            compare(model.state, "twilight");
            model.now = 1782183000000 - 1;
            compare(model.state, "twilight");
            // Before everything listed nothing is known but what the data part said.
            model.now = 1782180000000 - 1;
            compare(model.state, "night");
            // Odd entries are left out as in `events`.
            model.content = Object.assign({}, content, {
                "earlier": [null, 3,
                    {
                        "at": "x",
                        "kind": "rise"
                    }
                ]
            });
            compare(model.earlier, []);
            model.content = Object.assign({}, content, {
                "earlier": 7
            });
            compare(model.earlier, []);
        }

        function test_missing_or_wrong_data_fails_nothing() {
            for (const content of [null,
                {},
                [],
                {
                    "sun": 4,
                    "place": "x",
                    "events": 7
                },
                {
                    "sun": {
                        "lat": "1",
                        "lon": null
                    },
                    "place": samples.berlin,
                    "state": "noon",
                    "events": [null, 3,
                        {
                            "at": "x",
                            "kind": "rise"
                        },
                        {
                            "at": 5,
                            "kind": "eclipse"
                        }
                    ]
                }
            ]) {
                model.content = content;
                verify(!model.sunKnown);
                compare(model.events, []);
                compare(model.state, "");
                compare(model.nextSunEvent, null);
            }
        }

        function test_what_lies_below_the_sun_data(): var {
            return [
                {
                    "tag": "mid-Pacific",
                    "at": [0, -150],
                    "region": "pacific"
                },
                {
                    "tag": "date line",
                    "at": [15, 179],
                    "region": "pacific"
                },
                {
                    "tag": "west of the date line",
                    "at": [-20, -179],
                    "region": "pacific"
                },
                {
                    "tag": "south Atlantic",
                    "at": [-20.8, -3.3],
                    "region": "atlantic"
                },
                {
                    "tag": "Gulf of Guinea",
                    "at": [0, 0],
                    "region": "atlantic"
                },
                {
                    "tag": "Sahara",
                    "at": [22, 10],
                    "region": "africa"
                },
                {
                    "tag": "Congo",
                    "at": [-2, 22],
                    "region": "africa"
                },
                {
                    "tag": "Oman",
                    "at": [23.4, 58.2],
                    "region": "arabia"
                },
                {
                    "tag": "Madagascar",
                    "at": [-19, 47],
                    "region": "madagascar"
                },
                {
                    "tag": "Indian Ocean",
                    "at": [-10, 75],
                    "region": "indian_ocean"
                },
                {
                    "tag": "Deccan",
                    "at": [17, 77],
                    "region": "india"
                },
                {
                    "tag": "Thailand",
                    "at": [15, 101],
                    "region": "southeast_asia"
                },
                {
                    "tag": "Borneo",
                    "at": [0, 114],
                    "region": "indonesia"
                },
                {
                    "tag": "New Guinea",
                    "at": [-6, 145],
                    "region": "new_guinea"
                },
                {
                    "tag": "Australia",
                    "at": [-20, 130],
                    "region": "australia"
                },
                {
                    "tag": "Amazon",
                    "at": [-3, -60],
                    "region": "south_america"
                },
                {
                    "tag": "Mexico",
                    "at": [20, -100],
                    "region": "central_america"
                },
                {
                    "tag": "Cuba",
                    "at": [22, -79],
                    "region": "caribbean"
                }
            ];
        }

        function test_what_lies_below_the_sun(sample: var) {
            compare(regions.regionAt(sample.at[0], sample.at[1]), sample.region);
            verify(words.sunAboveSentences[sample.region] !== undefined, "the region has a name");
        }

        function test_every_region_has_a_name() {
            for (const box of regions.boxes)
                verify(typeof words.sunAboveSentences[box[4]] === "string" && typeof words.sunAboveLines[box[4]] === "string", box[4]);
        }

        function test_words_follow_the_language_of_the_frame() {
            const set = {
                "at": 1782329580000,
                "kind": "set"
            };
            compare([sampleWords.state("night"), sampleWords.nextSentence(set, "day")], ["Nacht", "Sonnenuntergang um 21:33 Uhr"]);
            Frame.Texts.language = "es";
            compare(sampleWords.state("night"), "Noche");
            verify(sampleWords.nextSentence(set, "day").startsWith("Puesta de sol a las "));
            compare(sampleWords.state("day"), "Tag", "a text the language lacks stays German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Frame.Texts.language = "ar";
            if (Frame.Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            verify(/[٠-٩]/.test(words.eventLine(model.nextSunEvent)), "the time in Arabic digits");
        }

        function test_sentences() {
            compare(words.sunAbove("atlantic"), "Die Sonne steht gerade über dem Atlantik");
            compare(words.sunAbove("arabia"), "Die Sonne steht gerade über der Arabischen Halbinsel");
            compare(words.nextSentence(model.nextSunEvent, "day"), "Sonnenuntergang um 21:33 Uhr");
            compare(words.nextSentence({
                "at": 1782355451000,
                "kind": "rise"
            }, "night"), "Sonnenaufgang um 04:44 Uhr");
            compare(words.nextSentence(null, "day"), "Die Sonne geht hier gerade nicht unter");
            compare(words.nextSentence(null, "night"), "Die Sonne geht hier gerade nicht auf");
            compare(words.nextSentence(null, ""), "");
            compare(words.state("unknown"), "");
        }
    }
}
