import QtQuick
import Frame
import ".."

// Swiping between photos as in iOS Photos: the photos before and after lie ready beside the one in
// front (decoded at its size, drawn, so on the graphics card), the photo follows the finger one to
// one with its neighbour in sight, a swipe hands over without a fade and the spring brings it to
// rest. A finger catches it on its way, a single or pinned photo gives way like rubber, and the
// time of the slideshow starts anew once the photo rests.
Harness {
    id: harness

    FrameTestCase {
        name: "PhotoSwipe"
        harness: harness

        // In screen pixels of the picture, on the photo.
        readonly property point photo: Qt.point(430, 400)
        readonly property var threePhotos: ({
                "only": ["clock"],
                "state": {
                    "slideshow": {
                        "fit": "cover",
                        "photos": {
                            "count": 3,
                            "revision": 7
                        }
                    }
                }
            })

        function init() {
            start(threePhotos);
            stage.controls.dismiss();
            stage.slideshow.paused = true;
            stage.slideshow.woven = null;
            stage.slideshow.index = 0;
            stage.photos.track.rest();
            besideReady();
        }

        // A pinned photo set here is not undone by the mock: its state did not change.
        function cleanup() {
            stage.slideshow.paused = false;
            harness.serviceState.slideshow = Object.assign({}, harness.serviceState.slideshow, {
                "pinned": null
            });
        }

        // Both photos beside stand drawn with the photos a swipe would bring, the stage at rest.
        function besideReady() {
            const photos = stage.photos;
            const show = stage.slideshow;
            tryVerify(() => show.canStep);
            tryVerify(() => photos.still && photos.front.photo?.id === show.current?.id, 5000, "at rest");
            tryVerify(() => photos.before.photo?.id === show.previous?.id && photos.before.ready && photos.before.visible, 5000, "the photo before ready beside");
            tryVerify(() => photos.after.photo?.id === show.following?.id && photos.after.ready && photos.after.visible, 5000, "the photo after ready beside");
        }

        // Points the finger moves in layout points for `pixels` screen pixels.
        function points(pixels: real): real {
            return pixels / harness.pixelScale;
        }

        function test_the_photos_beside_are_decoded_at_the_size_of_the_photo_in_front() {
            const photos = stage.photos;
            for (const layer of [photos.before, photos.after]) {
                compare(layer.width, photos.front.width);
                compare(layer.height, photos.front.height);
                verify(layer.opacity === 1, layer.objectName + " drawn, not faded in");
            }
            // Beside, one gap apart, outside the stage (which clips).
            compare(photos.after.dragOffset, photos.pitch);
            compare(photos.before.dragOffset, -photos.pitch);
            compare(photos.pitch, photos.width + Style.photoSwipeGap);
            verify(photos.clip);
        }

        function test_the_photo_and_its_neighbour_follow_the_finger_one_to_one() {
            const photos = stage.photos;
            mousePress(harness, photo.x, photo.y);
            for (let i = 1; i <= 6; i++)
                mouseMove(harness, photo.x - 30 * i, photo.y, 30);
            fuzzyCompare(photos.front.dragOffset, -points(180), 0.01, "one to one");
            fuzzyCompare(photos.after.dragOffset, photos.front.dragOffset + photos.pitch, 0.01, "the next photo beside it");
            verify(photos.after.visible && photos.after.ready, "the next photo is in sight from the first pixels");
            verify(stage.slideshow.busy, "no change by time while a finger holds the photo");
            mouseMove(harness, photo.x + 60, photo.y, 30);
            fuzzyCompare(photos.before.dragOffset, points(60) - photos.pitch, 0.01, "the other way the photo before");
            mouseRelease(harness, photo.x + 60, photo.y, Qt.LeftButton, Qt.NoModifier, 400);
            compare(stage.slideshow.index, 0, "a slow short way comes back");
            tryCompare(photos.track, "offset", 0);
            compare(photos.front.dragOffset, 0);
        }

        function test_a_swipe_hands_over_to_the_photo_beside_without_a_fade() {
            const photos = stage.photos;
            const coming = stage.slideshow.following.id;
            const before = Device.elapsedMs();
            Device.frozenElapsedMs = before;
            mousePress(harness, photo.x, photo.y);
            for (let i = 1; i <= 4; i++) {
                Device.frozenElapsedMs = before + 20 * i;
                mouseMove(harness, photo.x - 40 * i, photo.y, 20);
            }
            const where = photos.after.dragOffset;
            Device.frozenElapsedMs = before + 100;
            mouseRelease(harness, photo.x - 160, photo.y);
            Device.frozenElapsedMs = NaN;
            compare(stage.slideshow.index, 1, "a flick turns");
            compare(photos.front.photo.id, coming, "at once, the picture came from the cache");
            compare(photos.front.opacity, 1, "no fade");
            compare(photos.handing, 0);
            verify(!photos.back.visible);
            fuzzyCompare(photos.front.dragOffset, where, 0.5, "the photo goes on from where it stood beside");
            compare(photos.before.photo.id, stage.slideshow.previous.id, "the photo that left stands beside");
            verify(photos.before.visible, "and is drawn while it moves out");
            tryCompare(photos.track, "offset", 0);
            besideReady();
        }

        // From a suggested photo the slideshow passes through the photo of the list on its way:
        // the swipe still hands over straight to the photo beside.
        function test_a_swipe_from_a_suggested_photo_hands_over_to_the_one_beside() {
            const photos = stage.photos;
            const show = stage.slideshow;
            show.weave({
                "position": 0,
                "photo": show.photos[2],
                "line": "Suggested"
            });
            besideReady();
            compare(photos.before.photo.id, show.listed.id, "back: the photo it was woven in after");
            const coming = show.following.id;
            drag(photo.x, photo.y, -120, 0, 60);
            compare(show.woven, null);
            compare(photos.front.photo.id, coming, "straight to the photo beside");
            compare(photos.front.opacity, 1, "no fade");
            tryCompare(photos.track, "offset", 0);
        }

        function test_the_spring_carries_the_speed_of_the_finger() {
            const track = stage.photos.track;
            // From where a swipe hands over, at the speed of a quick finger and of none.
            const quick = track.springStart(-0.8, 3, track.springRate);
            compare(quick, 3);
            verify(track.springAt(-0.8, quick, track.springRate, 0.1) > track.springAt(-0.8, 0, track.springRate, 0.1), "faster on its way with the speed of the finger");
            compare(track.springStart(-0.8, -3, track.springRate), 0, "never away from rest");
            compare(track.springStart(-0.1, 40, track.springRate), 0.1 * track.springRate, "never past the photo");
            // Critically damped: comes to rest from either side without swinging past it.
            let previous = -0.8;
            for (let t = 0.01; t < 1; t += 0.01) {
                const at = track.springAt(-0.8, track.springStart(-0.8, 40, track.springRate), track.springRate, t);
                verify(at <= 0 && at >= previous - 1e-9, "at " + t + " s: " + at);
                previous = at;
            }
            verify(Math.abs(track.springAt(-1, 0, track.springRate, Style.pageSpringResponse / 1000)) < 0.03, "most of the way within the response");
        }

        function test_where_a_released_photo_goes() {
            const track = stage.photos.track;
            compare(track.towards(0.6, 0, -400, -0.1), 1, "slowly past half: on");
            compare(track.towards(0.4, 0, -300, -0.1), 0, "slowly short of half: back");
            compare(track.towards(0.1, 0, -60, -1), 1, "a short flick: on");
            compare(track.towards(-0.1, 0, 60, 1), -1, "a short flick back");
            compare(track.towards(0.6, 0, -400, 1), 0, "flicked back against the way: back");
            compare(track.towards(0.1, 0, -20, -1), 0, "too short for a flick");
            compare(track.towards(0.3, 0, -200, -0.3), 0, "too slow for a flick");
        }

        function test_a_finger_catches_the_photo_on_its_way() {
            const photos = stage.photos;
            drag(photo.x, photo.y, -100, 0, 60);
            compare(stage.slideshow.index, 1);
            // Under half way still: let go slowly there, the photo goes on to rest, no turn back.
            tryVerify(() => photos.track.offset > -0.45);
            mousePress(harness, photo.x, photo.y);
            const caught = photos.track.offset;
            verify(caught < 0, "still on its way");
            wait(150);
            compare(photos.track.offset, caught, "held where the finger caught it");
            mouseMove(harness, photo.x - 30, photo.y, 30);
            mouseMove(harness, photo.x - 60, photo.y, 30);
            fuzzyCompare(photos.track.offset, caught + points(60) / photos.pitch, 0.002, "and follows from there");
            mouseRelease(harness, photo.x - 60, photo.y, Qt.LeftButton, Qt.NoModifier, 400);
            tryCompare(photos.track, "offset", 0);
            compare(stage.slideshow.index, 1, "slowly let go short of half: no second turn");
            // Quick swipes one after the other turn a photo each.
            drag(photo.x, photo.y, -100, 0, 60);
            tryVerify(() => photos.track.offset > -0.45);
            verify(photos.track.offset < 0, "still on its way");
            drag(photo.x, photo.y, -100, 0, 60);
            compare(stage.slideshow.index, 0, "two swipes, two photos on (three photos: round)");
            tryCompare(photos.track, "offset", 0);
        }

        function test_up_and_down_and_a_tap_turn_nothing() {
            drag(photo.x, photo.y, 10, -150, 120);
            compare(stage.slideshow.index, 0);
            compare(stage.photos.track.offset, 0);
            mouseClick(harness, photo.x, photo.y);
            verify(stage.controls.shown, "a tap shows the controls");
            compare(stage.slideshow.index, 0);
            stage.controls.dismiss();
        }

        function test_a_pinned_photo_gives_way_like_rubber() {
            const photos = stage.photos;
            harness.serviceState.slideshow = Object.assign({}, harness.serviceState.slideshow, {
                "pinned": stage.slideshow.photos[0].id
            });
            verify(!stage.slideshow.canStep);
            tryVerify(() => photos.after.photo === null && photos.before.photo === null, 3000, "nothing beside");
            mousePress(harness, photo.x, photo.y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, photo.x - 40 * i, photo.y, 20);
            const pull = points(400) / photos.pitch;
            fuzzyCompare(photos.track.offset, photos.track.rubber(pull), 0.002, "gives way less and less");
            verify(photos.track.offset < pull / 2);
            mouseRelease(harness, photo.x - 400, photo.y, Qt.LeftButton, Qt.NoModifier, 20);
            compare(stage.slideshow.index, 0, "a pinned photo stays");
            tryCompare(photos.track, "offset", 0);
        }

        function test_the_time_of_the_slideshow_starts_once_the_photo_rests() {
            const photos = stage.photos;
            stage.slideshow.paused = false;
            const turn = findChild(stage.slideshow, "turn");
            drag(photo.x, photo.y, -100, 0, 60);
            verify(stage.slideshow.busy, "no change by time while the photo moves");
            verify(!turn.running);
            tryCompare(photos.track, "offset", 0);
            verify(!stage.slideshow.busy);
            verify(turn.running, "the whole time of the new photo from here");
        }

        function test_after_a_change_by_time_the_new_neighbour_is_loaded_at_once() {
            const photos = stage.photos;
            stage.slideshow.advance();
            const following = stage.slideshow.following.id;
            tryVerify(() => photos.pending < 0, 3000);
            compare(photos.after.photo.id, following, "asked for as soon as the photo changed");
            tryVerify(() => photos.after.ready, 5000, "decoded while the photo fades in");
            besideReady();
        }
    }
}
