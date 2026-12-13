import QtQuick
import Frame
import ".."

// Without a change no work: a standing picture draws no frames, an unchanged state touches
// nothing, and what is not to be seen rests. Frames are counted where they reach the screen.
Harness {
    id: harness

    FrameTestCase {
        name: "Idle"
        harness: harness

        readonly property int watchMs: 2500
        readonly property var standing: ({
                "only": ["clock", "weather"],
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 1,
                            "revision": 3
                        }
                    }
                }
            })

        // Frames drawn while nothing is asked of the display for `watchMs`.
        function framesWhileWatching(): int {
            wait(1500);
            harness.frames = 0;
            wait(watchMs);
            return harness.frames;
        }

        // The same once the display has come to rest: for what has to draw nothing at all.
        function framesAtRest(): int {
            wait(1500);
            rested();
            harness.frames = 0;
            wait(watchMs);
            return harness.frames;
        }

        // A progress bar takes a step every `Style.paceStepProgressMs`, one frame each: about 50
        // frames while watching, not one per frame of the display (150 at 60 a second).
        function isAboutProgressSteps(frames: int): bool {
            const steps = watchMs / Style.paceStepProgressMs;
            return frames >= steps * 0.6 && frames <= steps * 1.3;
        }

        function test_standing_picture_draws_nothing() {
            start(standing);
            tryVerify(() => stage.photos.front.ready);
            compare(framesAtRest(), 0);
        }

        // The photos beside, ready for a swipe, are drawn once and then cost nothing.
        function test_standing_picture_with_photos_beside_draws_nothing() {
            start({
                "only": ["clock", "weather"],
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 3,
                            "revision": 4
                        }
                    }
                }
            });
            stage.slideshow.paused = true;
            tryVerify(() => stage.photos.still && stage.photos.before.ready && stage.photos.after.ready && stage.photos.after.visible);
            const frames = framesAtRest();
            stage.slideshow.paused = false;
            compare(frames, 0);
        }

        function test_running_clock_draws_once_per_second() {
            start(standing);
            tryVerify(() => stage.photos.front.ready);
            Device.frozenNowMs = NaN;
            const frames = framesWhileWatching();
            Device.frozenNowMs = harness.frozenNow;
            verify(frames >= 2 && frames <= 4, "frames in " + watchMs + " ms with a running clock: " + frames);
        }

        function test_unchanged_state_changes_nothing() {
            start({});
            let changes = 0;
            const count = () => changes += 1;
            harness.serviceState.pluginsChanged.connect(count);
            harness.serviceState.slideshowChanged.connect(count);
            harness.serviceState.deviceChanged.connect(count);
            // Each time until the answer is in, not for a fixed time.
            for (let i = 0; i < 3; i++) {
                tryVerify(() => harness.serviceState.request === null);
                const before = harness.serviceState.sentTickets;
                harness.serviceState.poll();
                verify(harness.serviceState.sentTickets === before + 1, "asked once more");
                tryVerify(() => harness.serviceState.request === null);
            }
            harness.serviceState.pluginsChanged.disconnect(count);
            harness.serviceState.slideshowChanged.disconnect(count);
            harness.serviceState.deviceChanged.disconnect(count);
            compare(changes, 0);
        }

        function test_progress_bar_moves_only_while_its_card_is_in_front() {
            start({
                "only": ["clock", "news", "waste"],
                "state": standing.state
            });
            const stack = stage.bar.stack;
            stack.bring("news", 1, 0);
            const moving = framesWhileWatching();
            verify(isAboutProgressSteps(moving), "the bar of the news card moves in steps: " + moving + " frames");
            stack.bring("waste", 1, 0);
            compare(framesAtRest(), 0, "behind another card it rests");
        }

        function test_progress_bar_of_the_large_news_view_moves_in_steps() {
            start({
                "only": ["clock", "news", "waste"],
                "state": standing.state
            });
            stage.bar.stack.bring("waste", 1, 0);
            stage.open("news");
            tryVerify(() => stage.detail.settled);
            const moving = framesWhileWatching();
            verify(isAboutProgressSteps(moving), "the bar of the large view moves in steps: " + moving + " frames");
            stage.close();
            tryVerify(() => !stage.detail.visible);
            compare(framesAtRest(), 0, "closed, it rests");
        }

        function test_night_rest_stops_everything() {
            start({
                "only": ["clock", "news"],
                "state": {
                    "device": {
                        "night": true
                    }
                }
            });
            Device.frozenNowMs = NaN;
            const frames = framesAtRest();
            Device.frozenNowMs = harness.frozenNow;
            compare(frames, 0);
        }

        function test_screen_switched_off_with_the_button_stops_everything() {
            start({
                "only": ["clock", "news"],
                "state": standing.state
            });
            tryVerify(() => harness.serviceState.eventsConnected);
            harness.pressPowerButton();
            tryVerify(() => harness.night.covering);
            Device.frozenNowMs = NaN;
            const frames = framesWhileWatching();
            Device.frozenNowMs = harness.frozenNow;
            compare(frames, 0);
        }

        // A pinned large view stays open all night: behind the night rest and the settings it
        // is told to rest, as a card is.
        function test_pinned_large_view_rests_behind_night_rest_and_settings() {
            start({
                "only": ["probe", "clock"],
                "plugins": {
                    "probe": {
                        "data": {},
                        "has_detail": true
                    }
                },
                "state": {
                    "layout": {
                        "main": "probe"
                    }
                }
            });
            tryVerify(() => stage.detail.settled && findChild(stage.detail, "probeDetail") !== null);
            const probe = findChild(stage.detail, "probeDetail");
            verify(probe.active, "open and in front");
            stage.openSettings();
            tryVerify(() => stage.covered);
            verify(!probe.active, "behind the settings");
            stage.settingsOpen = false;
            tryVerify(() => !stage.covered);
            verify(probe.active, "in front again");
            tryVerify(() => harness.serviceState.eventsConnected);
            harness.pressPowerButton();
            tryVerify(() => harness.night.covering);
            verify(!probe.active, "behind the night rest");
        }

        function test_large_view_lets_the_photos_rest() {
            start({});
            // The first photo of the run is shown first: otherwise it may still be on its way.
            tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0);
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            verify(!stage.photos.visible);
            compare(stage.photos.pending, -1);
            stage.close();
        }
    }
}
