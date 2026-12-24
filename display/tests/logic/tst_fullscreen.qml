import QtQuick
import Frame
import ".."

// The photos on the whole screen: no bar, a slow zoom, the time if it is wanted. A large view gets
// its usual place with the bar beside it, and the button of the control bar leads in and out.
Harness {
    id: harness

    FrameTestCase {
        name: "Fullscreen"
        harness: harness

        readonly property var photos: stage.photos
        readonly property var zoom: photos.front.zoom

        function init() {
            stage.openedId = "";
            stage.settingsOpen = false;
            stage.slideshow.paused = false;
            stage.controls.dismiss();
            // These tests draw without shaders, where the zoom otherwise rests.
            photos.zoomPossible = true;
        }

        function cleanup() {
            Device.frozenNowMs = harness.frozenNow;
        }

        function photosOnly(count: int): var {
            return {
                "interval_s": 3600,
                "photos": {
                    "count": count,
                    "revision": 100 + count
                }
            };
        }

        // Everything beside is ready and the stage at rest, as before a swipe.
        function atRest() {
            tryVerify(() => photos.still && photos.before.ready && photos.after.ready && photos.before.visible && photos.after.visible, 5000);
        }

        // Turns as a swipe does (+1 forward) and checks that neither photo jumps.
        function swipe(direction: int) {
            const leaving = photos.front.photo.id;
            const coming = (direction > 0 ? photos.after : photos.before).photo.id;
            const leavingAt = photos.front.zoom.zoom;
            const comingAt = (direction > 0 ? photos.after : photos.before).zoom.zoom;
            photos.track.hold();
            photos.track.drag(-direction * 40);
            photos.track.release(-direction * 200, -direction * 3);
            compare(photos.front.photo.id, coming, "handed over at once");
            verify(photos.track.offset !== 0, "still on its way");
            fuzzyCompare(photos.front.zoom.zoom, comingAt, 0.0001, "the photo that comes does not jump");
            const beside = direction > 0 ? photos.before : photos.after;
            compare(beside.photo.id, leaving);
            fuzzyCompare(beside.zoom.zoom, leavingAt, 0.0001, "nor the one that goes");
        }

        // Waits for the last step of the movement: `tryCompare` takes 0.99999 for 1 already, and what
        // hangs on it is then not yet in its place.
        function spreadEnds(wanted: real) {
            tryVerify(() => stage.spread === wanted);
        }

        function begin(slideshow: var) {
            start({
                "state": {
                    "slideshow": Object.assign({
                        "fullscreen": true
                    }, slideshow)
                }
            });
            spreadEnds(stage.fullscreen ? 1 : 0);
            if (slideshow.photos !== undefined)
                tryCompare(stage.slideshow, "count", slideshow.photos.count);
            tryVerify(() => photos.front.ready && photos.pending < 0 && photos.front.opacity === 1);
        }

        function box(item: Item): rect {
            return item.mapToItem(stage, 0, 0, item.width, item.height);
        }

        function test_without_it_nothing_is_different() {
            begin({
                "fullscreen": false,
                "fullscreen_clock": true
            });
            verify(stage.bar.visible);
            verify(photos.width < stage.width);
            compare(photos.radius, Style.radiusPhoto);
            verify(!stage.photoClock.visible, "the time counts only on the whole screen");
            compare(zoom.zoom, 1);
            verify(!zoom.pace.moving, "nor does the zoom");
        }

        function test_the_photo_fills_the_screen_and_the_bar_rests() {
            begin({});
            compare(box(photos), Qt.rect(0, 0, stage.width, stage.height));
            compare(photos.radius, 0);
            verify(!stage.bar.visible, "not only faint: its widgets rest");
            verify(!stage.photoClock.visible, "the time is off until it is wanted");
            mouseClick(harness, 1060, 300);
            compare(stage.detailId, "", "no card lies there any more");
            verify(stage.controls.shown);
            const dock = box(stage.dock);
            fuzzyCompare(dock.x + dock.width / 2, stage.width / 2, 0.5);
        }

        function test_large_view_has_its_usual_place_with_the_bar() {
            begin({
                "fullscreen": false
            });
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            const usual = box(stage.detail);
            stage.openedId = "";
            begin({
                "fullscreen_clock": true
            });
            const width = photos.width;
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            compare(box(stage.detail), usual);
            spreadEnds(0);
            verify(stage.bar.visible && stage.bar.enabled);
            compare(stage.bar.opacity, 1);
            verify(!photos.visible && !stage.photoClock.visible);
            compare(photos.width, width, "the photo keeps its size, it is not read anew");
            stage.close();
            spreadEnds(1);
            verify(!stage.bar.visible && photos.visible && stage.photoClock.visible);
        }

        function test_button_leads_in_and_out() {
            begin({
                "fullscreen": false
            });
            for (const wanted of [true, false]) {
                stage.controls.show();
                tryCompare(stage.controlBar, "opacity", 1);
                mouseClick(findChild(stage.controlBar, "fullscreenButton"));
                tryCompare(stage, "fullscreen", wanted);
                spreadEnds(wanted ? 1 : 0);
                compare(stage.bar.visible, !wanted);
            }
        }

        // The clock of the mock stands in the morning.
        function test_schedule_decides_and_the_button_goes_over_it() {
            begin({
                "fullscreen_schedule": {
                    "enabled": true,
                    "from": "21:00",
                    "until": "04:00"
                }
            });
            verify(!stage.fullscreen && stage.bar.visible, "not at this time of the day");
            for (const wanted of [true, false]) {
                stage.controls.show();
                tryCompare(stage.controlBar, "opacity", 1);
                mouseClick(findChild(stage.controlBar, "fullscreenButton"));
                tryCompare(stage, "fullscreen", wanted);
                verify(harness.serviceState.slideshow.fullscreen, "the choice in the settings stays");
            }
        }

        function test_time_is_shown_and_follows_the_minute() {
            begin({
                "fullscreen_clock": true
            });
            verify(stage.photoClock.visible);
            compare(stage.photoClock.text, "10:09");
            const place = box(stage.photoClock);
            fuzzyCompare(place.x + place.width, stage.width - Style.photoClockInsetSide, 0.5);
            compare(place.y, Style.photoClockInsetTop);
            Device.frozenNowMs = harness.frozenNow + 60000;
            stage.photoClock.tick.renew();
            compare(stage.photoClock.text, "10:10");
            verify(stage.photoClock.tick.running, "goes on by itself");
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            verify(!stage.photoClock.tick.running, "and rests while it is not to be seen");
        }

        function test_time_stands_at_the_other_side_in_arabic() {
            start({
                "state": {
                    "slideshow": {
                        "fullscreen": true,
                        "fullscreen_clock": true
                    },
                    "context": {
                        "language": "ar"
                    }
                }
            });
            spreadEnds(1);
            tryVerify(() => Math.abs(box(stage.photoClock).x - Style.photoClockInsetSide) < 0.5);
        }

        function test_swipes_forward_and_back_carry_the_zoom_on() {
            begin(photosOnly(5));
            atRest();
            zoom.pace.value = 0.8;
            swipe(1);
            tryVerify(() => photos.track.offset > -0.7, 2000, "a finger catches it halfway");
            swipe(-1);
            verify(photos.front.zoom.progress > 0.7, "caught on its way it goes on where it was");
            swipe(1);
            atRest();
            compare(photos.before.zoom.progress, 0, "out of sight it is ready to begin anew");
            swipe(-1);
            verify(photos.front.zoom.progress < 0.1, "and does so");
        }

        function test_photo_that_arrives_after_the_swipe_leaves_no_old_zoom_behind() {
            begin(photosOnly(5));
            atRest();
            zoom.pace.value = 0.8;
            // The track rests while the photo is handed over, as when it was long in coming.
            verify(photos.swipeTo(1));
            tryVerify(() => photos.handing === 0 && photos.still);
            compare(photos.before.zoom.progress, 0);
        }

        function test_hint_stands_below_the_time() {
            begin({
                "fullscreen_clock": true
            });
            compare(stage.notice.y, stage.photoClock.height);
            stage.open("weather");
            tryVerify(() => stage.detail.settled && stage.spread === 0);
            compare(stage.notice.y, box(stage.detail).y, "over a large view where it always is");
        }

        function test_two_photos_begin_their_zoom_anew_each_time() {
            begin(photosOnly(2));
            for (let turn = 0; turn < 4; turn++) {
                atRest();
                zoom.pace.value = 0.9;
                if (turn % 2 === 0) {
                    const next = stage.slideshow.following.id;
                    stage.slideshow.step(1);
                    tryVerify(() => photos.front.photo.id === next);
                } else {
                    swipe(1);
                }
                verify(photos.front.zoom.progress < 0.1, "turn " + turn + ": " + photos.front.zoom.progress);
            }
        }

        function test_photo_that_stays_zooms_for_the_longest_time() {
            const only = photosOnly(1);
            only.interval_s = 5;
            begin(only);
            compare(zoom.duration, Style.photoZoomLongest);
        }

        function test_zoom_rests_without_shaders() {
            photos.zoomPossible = false;
            begin({});
            verify(!zoom.pace.moving);
            compare(zoom.zoom, 1);
        }

        function test_zoom_moves_the_part_that_shows_and_stays_inside() {
            begin({
                "interval_s": 5
            });
            verify(zoom.pace.moving);
            compare(zoom.duration, 5000 + Style.durationPhotoCrossfade, "goes on while the next fades in");
            const before = zoom.zoom;
            tryVerify(() => Math.abs(zoom.zoom - before) > 0.005);
            const shown = photos.front.picture.textureRect;
            verify(shown.x >= 0 && shown.y >= 0 && shown.x + shown.z <= 1 && shown.y + shown.w <= 1);
            verify(zoom.zoom >= 1 && zoom.zoom <= Style.photoZoomMost);
        }

        function test_zoom_of_a_photo_that_stands_long_ends() {
            begin({
                "interval_s": 3600
            });
            compare(zoom.duration, Style.photoZoomLongest);
            zoom.pace.value = 0.9999;
            tryVerify(() => !zoom.pace.moving);
            verify(!zoom.underWay, "the shadows look at the photo again");
        }

        function test_zoom_rests_while_paused_and_can_be_switched_off() {
            begin({});
            // A photo that has just come: the one before may have had its minute already.
            const next = stage.slideshow.following.id;
            stage.slideshow.step(1);
            tryVerify(() => photos.front.photo.id === next && photos.front.opacity === 1);
            stage.slideshow.paused = true;
            verify(!zoom.pace.moving);
            stage.slideshow.paused = false;
            verify(zoom.pace.moving);
            begin({
                "fullscreen_zoom": false
            });
            verify(!zoom.pace.moving);
            compare(zoom.zoom, 1);
        }

        function test_photo_beside_waits_at_its_start() {
            begin({});
            tryVerify(() => photos.after.ready);
            wait(300);
            verify(!photos.after.zoom.pace.moving);
            const waiting = photos.after.zoom;
            compare(waiting.zoom, waiting.drawsBack ? Style.photoZoomMost : 1);
            const next = photos.after.photo.id;
            stage.slideshow.step(1);
            tryVerify(() => photos.front.photo.id === next);
            verify(Math.abs(photos.front.zoom.zoom - (photos.front.zoom.drawsBack ? Style.photoZoomMost : 1)) < 0.01, "each photo begins at its start");
        }
    }
}
