import QtQuick
import Frame
import FrameTest
import ".."

// The model and the words of the rain radar: the mapping of `data` as the clock moves on, the
// settings, data of any shape, and the sentences.
Item {
    id: root

    width: 100
    height: 100

    RainSamples {
        id: samples
    }

    RainLook {
        id: look
    }

    RainWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    RainWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    RainModel {
        id: model

        look: look
        content: samples.shower
        settings: samples.chosen({})
        clockMs: samples.fetchedMs
    }

    PluginTestCase {
        name: "RainModel"

        function init() {
            model.content = samples.shower;
            model.settings = samples.chosen({});
            model.clockMs = samples.fetchedMs;
        }

        function cleanup() {
            Texts.language = Texts.sourceLanguage;
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.title, sampleWords.sentence("coming", 3)], ["Regenradar", "Regen in 3 Minuten"]);
            Texts.language = "es";
            compare([sampleWords.title, sampleWords.sentence("coming", 3), sampleWords.sentence("coming", 1)], ["Radar de lluvia", "Lluvia en 3 minutos", "Lluvia en 1 minuto"]);
            compare(sampleWords.dry, "Trocken in der nächsten Stunde", "a text the language lacks stays German");
            Texts.language = "it";
            compare(sampleWords.title, "Regenradar", "a language without a file is shown in English, else German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Texts.language = "ar";
            if (Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            verify(words.sentence("coming", 12).includes("١٢"));
            verify(words.peak(2.4).includes("٢"));
        }

        function test_data_is_mapped_by_the_model() {
            compare([model.state, model.minutes, model.strength], ["coming", 11, "light"]);
            compare([model.expectsRain, model.urgent, model.fromModel], [true, true, false]);
            compare(model.bars.length, 12);
            compare(model.bars[3], {
                "startMs": (samples.hourBegan + 900) * 1000,
                "mmH": 0.6
            });
            compare(model.endMs, (samples.hourBegan + 3600) * 1000);
            compare(model.asOfMs, (samples.hourBegan - 300) * 1000, "the measurement of the radar");
            compare([model.startsMs, model.endsMs, model.peakMmH], [(samples.hourBegan + 900) * 1000, (samples.hourBegan + 2700) * 1000, 2.4]);
            compare(model.heights[0], 0);
            fuzzyCompare(model.heights[5], Math.sqrt(0.24), 0.001);
            model.content = samples.lasting;
            compare(model.heights[4], 1, "ten millimetres an hour and more fill the height");
            compare([model.state, model.minutes, model.strength, model.urgent], ["lasting", 0, "heavy", false]);
            model.content = samples.raining;
            compare([model.state, model.minutes, model.strength, model.urgent], ["ending", 31, "moderate", false]);
            verify(isNaN(model.startsMs), "rain that is falling has no begin ahead");
            model.content = samples.dry;
            compare([model.state, model.minutes, model.strength, model.expectsRain], ["dry", 0, "", false]);
            model.content = samples.fallback;
            compare([model.state, model.minutes, model.fromModel, model.bars.length], ["coming", 6, true, 4]);
            compare(model.asOfMs, samples.fetchedMs, "a model has no measurement");
        }

        function test_model_follows_the_clock() {
            model.clockMs = samples.fetchedMs + 10.5 * samples.minuteMs;
            compare([model.state, model.minutes], ["coming", 1], "half a minute is said as one");
            compare(model.bars.length, 10, "the bars that are over are gone");
            model.clockMs = samples.fetchedMs + 11 * samples.minuteMs;
            compare([model.state, model.minutes, model.urgent], ["ending", 30, false]);
            verify(isNaN(model.startsMs));
            model.clockMs = samples.fetchedMs + 20 * samples.minuteMs;
            compare([model.state, model.minutes, model.bars.length], ["ending", 21, 8]);
            model.clockMs = samples.fetchedMs + 20 * samples.minuteMs + 1;
            compare([model.state, model.bars.length, model.expectsRain, model.urgent], ["outdated", 0, false, false]);
        }

        function test_model_takes_the_next_spell_when_one_is_over() {
            const second = samples.spell(40, null, 0.6);
            model.content = Object.assign({}, samples.raining, {
                "spells": [samples.spell(0, 5, 1.2), second]
            });
            compare([model.state, model.minutes], ["ending", 1]);
            model.clockMs = samples.fetchedMs + samples.minuteMs;
            compare([model.state, model.minutes, model.peakMmH], ["coming", 35, 0.6]);
        }

        function test_model_counts_from_the_fetch_while_its_clock_rests() {
            model.clockMs = samples.fetchedMs - 180 * samples.minuteMs;
            compare([model.state, model.minutes, model.urgent], ["coming", 11, true]);
            model.clockMs = NaN;
            compare([model.state, model.minutes], ["coming", 11]);
        }

        function test_model_reads_the_settings() {
            compare([model.onlyRain, model.alertMin], [true, 15]);
            model.settings = samples.chosen({
                "only_rain": false,
                "alert_min": "10"
            });
            compare([model.onlyRain, model.alertMin, model.urgent], [false, 10, false]);
            model.settings = samples.chosen({
                "alert_min": "60"
            });
            compare([model.alertMin, model.urgent], [60, true]);
            for (const odd of [null, undefined, "x",
                {
                    "alert_min": 7
                },
                {
                    "alert_min": "7",
                    "only_rain": "no"
                }
            ]) {
                model.settings = odd;
                compare([model.onlyRain, model.alertMin], [true, 15]);
            }
        }

        function test_model_survives_data_of_any_shape() {
            for (const content of [null, undefined, "text", 7, [],
                {},
                {
                    "bars": "none",
                    "spells": 5,
                    "fetched": "now",
                    "step_min": "5"
                },
                Object.assign({}, samples.shower, {
                    "step_min": 0
                }), Object.assign({}, samples.shower, {
                    "fetched": null
                }), Object.assign({}, samples.shower, {
                    "bars": [null, 5,
                        {
                            "time": "soon",
                            "mm_h": 1
                        },
                        {
                            "time": samples.hourBegan,
                            "mm_h": -1
                        }
                    ]
                })]) {
                model.content = content;
                compare([model.state, model.bars.length, model.minutes, model.strength], ["outdated", 0, 0, ""]);
                compare([model.expectsRain, model.urgent, model.fromModel], [false, false, false]);
            }
            model.content = Object.assign({}, samples.shower, {
                "spells": [null, "rain",
                    {
                        "starts": "soon"
                    },
                    {
                        "starts": samples.hourBegan,
                        "ends": null
                    }
                ]
            });
            compare([model.state, model.bars.length], ["dry", 12], "a spell that cannot be read is none");
        }

        function test_words_say_the_sentences() {
            compare(words.sentence("coming", 12), "Regen in 12 Minuten");
            compare(words.sentence("coming", 1), "Regen in 1 Minute");
            compare(words.sentence("ending", 25), "Regen hört in 25 Minuten auf");
            compare(words.sentence("ending", 1), "Regen hört in 1 Minute auf");
            compare(words.sentence("lasting", 0), "Regen hält die nächste Stunde an");
            compare(words.sentence("dry", 0), "Trocken in der nächsten Stunde");
            compare(words.sentence("outdated", 0), "Gerade gibt es keine aktuelle Regenvorhersage.");
            compare([words.strength("light"), words.strength("moderate"), words.strength("heavy"), words.strength("")], ["Leichter Regen", "Mäßiger Regen", "Starker Regen", ""]);
            const starts = (samples.hourBegan + 900) * 1000;
            const ends = (samples.hourBegan + 2700) * 1000;
            compare(words.period(starts, ends), "10:20 bis 10:50 Uhr");
            compare(words.period(starts, NaN), "ab 10:20 Uhr");
            compare(words.period(NaN, ends), "bis 10:50 Uhr");
            compare(words.period(NaN, NaN), "");
            compare(words.peak(2.4), "höchstens 2,4 mm/h");
            compare(words.peak(12), "höchstens 12,0 mm/h");
            compare(words.details("light", starts, ends, 2.4), "Leichter Regen · 10:20 bis 10:50 Uhr · höchstens 2,4 mm/h");
            compare(words.details("", NaN, NaN, NaN), "");
            compare(words.subtitle("Berlin", samples.fetchedMs), "Berlin · Stand 10:09 Uhr");
            compare(words.subtitle("", samples.fetchedMs), "Stand 10:09 Uhr");
            compare(words.subtitle("Berlin", NaN), "Berlin");
        }
    }
}
