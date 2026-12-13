import QtQuick
import QtTest
import Frame as Frame
import ".."

// The moving sky of the weather: which sky a weather code gets, day, dusk and night, the wind,
// the clock that plays once or keeps moving, and that nothing is drawn while the sky stands:
// frames are counted where they reach the window. Runs on the software renderer, where shaders
// do not draw. The tests that count frames pretend they do, so that the sky would move.
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin.
    readonly property double moment: 1782288576000
    readonly property real hour: 3600000
    readonly property real fetchedLaterS: 4102444800
    property int frames: 0
    // Noon of the weather: sunrise five hours before, sunset five hours after it.
    property double noonMs: moment
    property var content: weatherAt(2, 250)
    property var settings: ({})

    function weatherAt(code: int, windFrom: real): var {
        const now = noonMs / 1000;
        return {
            "place": {
                "lat": 52.52,
                "lon": 13.405
            },
            "current": {
                "temperature_c": 14,
                "code": code,
                "is_day": true,
                "wind_speed_kmh": 30,
                "wind_direction_deg": windFrom
            },
            "days": [],
            "hours": [],
            "sun": {
                "rise": now - 5 * 3600,
                "set": now + 5 * 3600
            },
            "moon_phase_deg": 90,
            // Later than any clock of these tests, stopped or running: the weather counts as
            // current (a fetch ahead of the clock is taken for a clock that was set back).
            "fetched": {
                "forecast": root.fetchedLaterS,
                "air": null
            }
        };
    }

    width: 900
    height: 600

    Connections {
        target: root.Window.window

        function onFrameSwapped() {
            root.frames += 1;
        }
    }

    WeatherLook {
        id: look
    }

    WeatherModel {
        id: model

        content: root.content
        settings: root.settings
    }

    WeatherScene {
        id: scene

        look: look
        weather: model
        nowMs: root.moment
    }

    Card {
        id: card

        width: 272
        height: 300
        content: root.content
        settings: root.settings
        active: false
    }

    Detail {
        id: detail

        x: 300
        width: 587
        height: 543
        content: root.content
        settings: root.settings
        active: false
    }

    TestCase {
        name: "WeatherSky"
        when: windowShown

        readonly property int quietMs: 1200

        function init() {
            Frame.Device.frozenNowMs = root.moment;
            Frame.Device.shadersAvailable = false;
            root.noonMs = root.moment;
            card.active = false;
            detail.active = false;
            // These tests look at the moving sky. Without a choice it stands (test_motion_setting).
            root.settings = {
                "motion": "everywhere"
            };
            root.content = root.weatherAt(2, 250);
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Device.shadersAvailable = true;
        }

        function clockOf(part: Item): var {
            return findChild(part, "skyClock");
        }

        // The sky moves as on the device: time running, shaders drawing. A short play keeps
        // the test quick. With the time running the card and the large view take the time of
        // day from the clock of the machine, and near sunrise and sunset their colours change
        // at every minute tick: a frame that is right, but one a test that counts frames must
        // not catch. So the weather has its noon now, and dawn and dusk are hours away.
        function letItMove() {
            root.noonMs = Date.now();
            root.content = root.weatherAt(root.content.current.code, root.content.current.wind_direction_deg);
            Frame.Device.frozenNowMs = NaN;
            Frame.Device.shadersAvailable = true;
            const clock = clockOf(card);
            clock.playMs = 900;
            clock.easeInMs = 300;
            clock.easeOutMs = 300;
        }

        // Frames that reach the window while nothing else changes.
        function framesWhileWatching(): int {
            for (const part of [card, detail])
                compare(part.scene.twilight, 0, "dawn and dusk are far away: the minute tick changes nothing");
            wait(100);
            root.frames = 0;
            wait(quietMs);
            return root.frames;
        }

        function test_codes_give_kinds_of_sky() {
            for (const [code, kind] of [[0, "clear"], [1, "fair"], [2, "partly"], [3, "cloudy"], [48, "fog"], [55, "drizzle"], [63, "rain"], [67, "sleet"], [75, "snow"], [82, "showers"], [95, "storm"], [99, "hail"], [4, "cloudy"], [-1, "cloudy"]]) {
                root.content = root.weatherAt(code, 250);
                compare(scene.kindName, kind, "code " + code);
            }
        }

        function test_strength_sets_how_much_falls() {
            root.content = root.weatherAt(61, 250);
            const light = scene.rain;
            root.content = root.weatherAt(65, 250);
            verify(scene.rain > light, "heavy rain " + scene.rain + " against light " + light);
            compare(scene.snow, 0);
            root.content = root.weatherAt(73, 250);
            verify(scene.snow > 0 && scene.rain === 0);
            root.content = root.weatherAt(96, 250);
            verify(scene.hail > 0 && scene.lightning === 1);
        }

        function test_day_dusk_and_night_from_sunrise_and_sunset() {
            const sunset = root.content.sun.set * 1000;
            scene.nowMs = root.moment;
            compare(scene.daylight, 1);
            compare(scene.twilight, 0);
            verify(scene.sun > 0 && scene.moon === 0);
            scene.nowMs = sunset;
            fuzzyCompare(scene.daylight, 0.5, 0.01);
            compare(scene.twilight, 1);
            scene.nowMs = sunset + 2 * root.hour;
            compare(scene.daylight, 0);
            verify(scene.sun === 0 && scene.moon > 0 && scene.stars > 0);
            scene.nowMs = root.moment + 3 * 24 * root.hour;
            compare(scene.daylight, 1, "data some days old still gives the time of day");
            scene.nowMs = root.moment;
        }

        function test_without_sun_times_the_flag_of_the_data_decides() {
            const polar = root.weatherAt(0, 250);
            polar.sun = null;
            polar.current.is_day = false;
            root.content = polar;
            compare(scene.daylight, 0);
            compare(scene.twilight, 0);
        }

        function test_wind_slants_to_where_it_blows() {
            root.content = root.weatherAt(63, 270);
            verify(scene.tilt > 0, "from the west the rain blows to the right");
            const moderate = scene.tilt;
            root.content = root.weatherAt(63, 90);
            verify(scene.tilt < 0, "from the east to the left");
            const strong = root.weatherAt(63, 270);
            strong.current.wind_speed_kmh = 80;
            root.content = strong;
            verify(scene.tilt > moderate, "stronger wind, more slant");
            compare(scene.tilt, look.skyTilt[1]);
            const still = root.weatherAt(63, 270);
            still.current.wind_speed_kmh = null;
            root.content = still;
            compare(scene.tilt, look.skyTilt[0], "without wind the slant of calm air");
        }

        function test_motion_setting() {
            root.settings = {};
            compare(model.motion, "everywhere", "the sky moves by default, measured on the device: 60 frames/s");
            for (const value of ["off", "large", "everywhere"]) {
                root.settings = {
                    "motion": value
                };
                compare(model.motion, value);
            }
            root.settings = {
                "motion": "sometimes"
            };
            compare(model.motion, "everywhere");
        }

        function test_clock_plays_once_easing_in_and_out() {
            const clock = clockOf(card);
            clock.playMs = 1000;
            clock.easeInMs = 200;
            clock.easeOutMs = 400;
            clock.play();
            clock.step(100);
            const start = clock.seconds;
            verify(clock.motion > 0 && clock.motion < 1, "easing in: " + clock.motion);
            for (let i = 0; i < 3; i++)
                clock.step(100);
            compare(clock.motion, 1);
            for (let i = 0; i < 10; i++)
                clock.step(100);
            compare(clock.motion, 0, "at the end it rests");
            compare(clock.playedMs, clock.playMs);
            verify(clock.seconds > start);
            verify(!clock.moving);
        }

        function test_clock_takes_a_long_gap_as_a_short_step() {
            const clock = clockOf(detail);
            clock.play();
            for (let ms = 0; ms < clock.easeInMs; ms += clock.longestStepMs)
                clock.step(clock.longestStepMs);
            compare(clock.motion, 1);
            const before = clock.seconds;
            clock.step(5000);
            fuzzyCompare(clock.seconds - before, clock.longestStepMs / 1000, 0.0001, "the display was busy: no jump");
        }

        function test_card_plays_and_then_draws_nothing() {
            letItMove();
            card.active = true;
            verify(clockOf(card).moving, "comes into view: plays");
            tryVerify(() => !clockOf(card).moving, 3000, "and stops by itself");
            compare(clockOf(card).motion, 0);
            compare(framesWhileWatching(), 0, "the card standing still draws nothing");
            root.content = root.weatherAt(63, 250);
            verify(clockOf(card).moving, "the weather changes: plays again");
            card.active = false;
            verify(!clockOf(card).moving, "out of view it stops at once");
            compare(framesWhileWatching(), 0);
        }

        function test_large_view_moves_while_open_and_rests_when_closed() {
            letItMove();
            detail.active = true;
            const clock = clockOf(detail);
            verify(clock.moving);
            let steps = 0;
            const count = () => steps += 1;
            clock.secondsChanged.connect(count);
            wait(1000);
            clock.secondsChanged.disconnect(count);
            verify(steps >= 15 && steps <= 36, "about 30 steps a second, not one per frame: " + steps);
            verify(clock.moving, "it keeps moving");
            detail.active = false;
            verify(!clock.moving);
            compare(framesWhileWatching(), 0, "the closed large view draws nothing");
        }

        function test_setting_off_moves_nothing() {
            root.settings = {
                "motion": "off"
            };
            letItMove();
            card.active = true;
            detail.active = true;
            verify(!clockOf(card).moving && !clockOf(detail).moving);
            compare(framesWhileWatching(), 0);
        }

        function test_setting_large_moves_only_the_large_view() {
            root.settings = {
                "motion": "large"
            };
            letItMove();
            card.active = true;
            detail.active = true;
            verify(!clockOf(card).moving);
            verify(clockOf(detail).moving);
        }

        function test_stopped_clock_of_checks_and_no_shaders_move_nothing() {
            letItMove();
            Frame.Device.frozenNowMs = root.moment;
            card.active = true;
            detail.active = true;
            verify(!clockOf(card).moving && !clockOf(detail).moving, "time stands still for pictures");
            detail.active = false;
            card.active = false;
            Frame.Device.frozenNowMs = NaN;
            Frame.Device.shadersAvailable = false;
            card.active = true;
            detail.active = true;
            verify(!clockOf(card).moving && !clockOf(detail).moving, "the stand-in gradient does not move");
            verify(findChild(detail, "standIn").visible);
            compare(framesWhileWatching(), 0);
        }
    }
}
