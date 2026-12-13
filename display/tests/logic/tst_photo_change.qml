import QtQuick
import Frame
import ".."
import "../../qml/app"

// How the slideshow moves on without a long frame: the following photo is loaded ahead and kept
// until a layer holds it (so it is not loaded twice), and a photo that has arrived is drawn
// invisibly faint for a few frames before it fades in. A photo that failed is asked for again, and
// the caption shows the recorded day.
Harness {
    id: harness

    Component {
        id: layerMaker

        PhotoLayer {
            width: 400
            height: 300
        }
    }

    FrameTestCase {
        name: "PhotoChange"
        harness: harness

        // Filling the area, every photo is decoded larger than the 2 MB Qt keeps of unused ones.
        readonly property var threePhotos: ({
                "only": ["clock"],
                "state": {
                    "slideshow": {
                        "fit": "cover",
                        "photos": {
                            "count": 3,
                            "revision": 3
                        }
                    }
                }
            })

        // The display with its first photo shown and the following one loaded ahead.
        function begin(): Item {
            start(threePhotos);
            stage.slideshow.paused = true;
            tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0);
            const ahead = findChild(stage.photos, "ahead");
            tryVerify(() => ahead.ready && ahead.photo?.id === stage.slideshow.upcoming.id);
            return ahead;
        }

        // The only photo, or the pinned one, could not be read (a failed request, a card that is
        // just being mounted): it is tried again after a pause instead of leaving the area empty.
        // The layers let go of the photos of the tests before: the photo that is to fail would
        // otherwise still be on the screen and never be asked for.
        function forgetShownPhotos() {
            stage.photos.front.photo = null;
            stage.photos.back.photo = null;
            tryVerify(() => !stage.photos.front.ready && !stage.photos.back.ready);
        }

        function test_a_single_photo_that_did_not_load_is_tried_again() {
            let retries = 0;
            const count = () => retries += 1;
            stage.slideshow.retryRequested.connect(count);
            // From no photos at all: while the list of the test before still shows, its photos
            // beside ask for this photo as well, and a failure used up by them is no try of the stage.
            start({
                "only": ["clock"],
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 0,
                            "revision": 9
                        }
                    }
                }
            });
            tryVerify(() => stage.photos.empty && stage.photos.before.photo === null && stage.photos.after.photo === null);
            forgetShownPhotos();
            start({
                "only": ["clock"],
                "unreadable_images": {
                    "000000000000000000000001": 2
                },
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 1,
                            "revision": 4
                        }
                    }
                }
            });
            tryVerify(() => stage.photos.front.ready && stage.photos.front.photo?.id === stage.slideshow.current.id, 15000, "shown after two failed tries");
            stage.slideshow.retryRequested.disconnect(count);
            compare(retries, 2);
            compare(stage.slideshow.unreadable, 0);
        }

        function test_a_pinned_photo_that_did_not_load_is_tried_again() {
            let retries = 0;
            const count = () => retries += 1;
            stage.slideshow.retryRequested.connect(count);
            forgetShownPhotos();
            start({
                "only": ["clock"],
                "unreadable_images": {
                    "000000000000000000000002": 1
                },
                "state": {
                    "slideshow": {
                        "pinned": "000000000000000000000002",
                        "photos": {
                            "count": 3,
                            "revision": 5
                        }
                    }
                }
            });
            verify(!stage.slideshow.canStep);
            tryVerify(() => stage.photos.front.ready && stage.photos.front.photo?.id === "000000000000000000000002", 15000, "the pinned photo shows");
            stage.slideshow.retryRequested.disconnect(count);
            // After the pause, or at once if the photo is handed to the stage again meanwhile (the
            // pinned photo arrives in a new list): a layer gives up a failure when it gets the photo anew.
            verify(retries <= 1, "tried again " + retries + " times");
            compare(stage.slideshow.unreadable, 0);
        }

        // The photo in front is read anew (the fit or the size of the area changed) and cannot
        // be read this time: it is asked for again instead of leaving the area black until the
        // list changes. The failure is made by pointing the layer in front at an error answer.
        function test_a_photo_in_front_that_fails_when_read_anew_is_asked_for_again() {
            const pinned = "000000000000000000000007";
            forgetShownPhotos();
            start({
                "only": ["clock"],
                "state": {
                    "slideshow": {
                        "pinned": pinned,
                        "photos": {
                            "count": 8,
                            "revision": 6
                        }
                    }
                }
            });
            tryVerify(() => stage.photos.front.ready && stage.photos.front.photo?.id === pinned && stage.photos.pending < 0, 15000);
            const layer = stage.photos.front;
            layer.source = harness.serviceState.service + "/mock/error?status=404";
            try {
                tryVerify(() => layer.failed, 5000, "read anew, the photo failed");
                tryVerify(() => stage.photos.front !== layer && stage.photos.front.ready && stage.photos.front.photo?.id === pinned, 15000, "asked for again");
            } finally {
                // The layer serves the tests after this one as well.
                layer.source = Qt.binding(() => stage.slideshow.imageUrl(layer.photo, "full"));
            }
        }

        // Two photos: a photo that failed once is asked for again the next time its turn comes,
        // although the layer at the back still holds it with its failure.
        function test_with_two_photos_a_failed_one_is_asked_for_again() {
            const second = "000000000000000000000002";
            const twoPhotos = unreadable => ({
                        "only": ["clock"],
                        "unreadable_images": unreadable,
                        "state": {
                            "slideshow": {
                                "shuffle": false,
                                "photos": {
                                    "count": 2,
                                    "revision": 8
                                }
                            }
                        }
                    });
            forgetShownPhotos();
            start(twoPhotos({
                [second]: 1000
            }));
            const show = stage.slideshow;
            show.paused = true;
            tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0 && show.index === 0, 5000);
            show.step(1);
            tryVerify(() => show.unreadable === 1, 5000);
            // Readable from now on. The slideshow went back to the first photo meanwhile.
            start(twoPhotos({}));
            tryVerify(() => show.index === 0 && stage.photos.pending < 0, 5000);
            show.step(1);
            tryVerify(() => stage.photos.front.photo?.id === second && stage.photos.front.ready, 5000, "the second photo shows");
            compare(show.unreadable, 0);
        }

        // The day as it is recorded, not as `taken` falls in the zone of today.
        function test_the_caption_shows_the_recorded_day() {
            const layer = createTemporaryObject(layerMaker, harness, {
                "photo": {
                    "id": "x",
                    "taken": 1746245520,
                    "day": "2025-04-30"
                }
            });
            compare(findChild(layer, "captionPlace").text, "30. April 2025");
            layer.photo = {
                "id": "x",
                "taken": 1746245520
            };
            compare(findChild(layer, "captionPlace").text, "3. Mai 2025", "without a day, from taken");
        }

        function test_the_retries_wait_longer_each_time() {
            start(threePhotos);
            const slideshow = stage.slideshow;
            slideshow.paused = true;
            slideshow.unreadable = 0;
            // Pinned: no other photo to step to.
            harness.serviceState.slideshow = Object.assign({}, harness.serviceState.slideshow, {
                "pinned": slideshow.photos[0].id
            });
            verify(!slideshow.canStep);
            const pauses = [];
            for (let failure = 0; failure < 7; failure++) {
                slideshow.noteUnreadable();
                pauses.push(findChild(slideshow, "retry").interval);
            }
            compare(pauses, [2000, 4000, 8000, 16000, 32000, 60000, 60000]);
            slideshow.noteShown();
        }

        function test_the_photo_ahead_is_not_loaded_again() {
            begin();
            const following = stage.slideshow.upcoming.id;
            stage.slideshow.step(1);
            // Straight away, without waiting: the layer found the photo in the cache.
            compare(stage.photos.back.photo.id, following);
            verify(stage.photos.back.ready, "the layer had to load the photo ahead again");
            verify(stage.photos.back.prepared);
        }

        function test_a_photo_stands_prepared_for_frames_before_it_fades_in() {
            begin();
            const layer = stage.photos.back;
            harness.frames = 0;
            stage.slideshow.step(1);
            verify(layer.prepared && !layer.shown);
            compare(layer.opacity, Style.photoPreparedOpacity);
            verify(layer.visible, "a prepared layer is drawn");
            tryVerify(() => layer.shown && stage.photos.front === layer);
            verify(harness.frames >= Style.photoPreparedFrames - 1, "frames before the fade: " + harness.frames);
            verify(!layer.prepared);
            tryVerify(() => layer.opacity === 1, 3000);
        }

        function test_the_photo_card_is_decoded_at_its_own_size() {
            begin();
            stage.open("clock");
            tryVerify(() => stage.detail.settled);
            const picture = findChild(stage.bar.photoCard, "cardPicture");
            tryVerify(() => picture.ready);
            const wanted = picture.decodeSize();
            const box = Qt.size(Math.ceil(picture.width * Device.pixelScale), Math.ceil(picture.height * Device.pixelScale));
            verify(wanted.width >= box.width && wanted.height >= box.height, "covers the card");
            // One side fits the card, give or take the rounding of a pixel.
            verify(Math.min(wanted.width - box.width, wanted.height - box.height) <= 1, "decoded " + wanted + " for " + box);
            stage.close();
        }

        // Five photos. The picture of `late` (an id or "") is a while on its way.
        function fivePhotos(late: string): var {
            return {
                "only": ["clock"],
                "slow_images": late === "" ? {} : {
                    [late]: 1.5
                },
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 5,
                            "revision": 6
                        }
                    }
                }
            };
        }

        // A fade nobody sees would still draw every frame of it.
        function test_a_photo_that_arrives_behind_a_large_view_takes_its_place_at_once() {
            start(fivePhotos(""));
            stage.slideshow.paused = true;
            tryVerify(() => stage.slideshow.count === 5 && stage.photos.still);
            // Neither the photo loaded ahead nor one beside: it is still on its way once the view is open.
            const late = stage.slideshow.photoAt(stage.slideshow.index + 2).id;
            start(fivePhotos(late));
            tryVerify(() => stage.photos.still);
            stage.slideshow.step(2);
            verify(stage.photos.pending >= 0);
            stage.open("clock");
            try {
                tryVerify(() => stage.detail.settled);
                verify(!stage.photos.visible);
                verify(stage.photos.pending >= 0, "the photo is still on its way");
                tryVerify(() => stage.photos.pending < 0, 5000);
                compare(stage.photos.front.photo.id, late);
                compare(stage.photos.front.opacity, 1, "in place without a fade");
                compare(stage.photos.back.opacity, 0, "the photo before is gone without a fade");
            } finally {
                stage.close();
            }
        }

        function test_the_next_photo_ahead_follows_once_the_change_is_done() {
            const ahead = begin();
            stage.slideshow.step(1);
            const shown = stage.slideshow.current.id;
            tryVerify(() => stage.photos.pending < 0 && stage.photos.front.photo.id === shown);
            tryVerify(() => ahead.photo?.id === stage.slideshow.upcoming.id && ahead.photo.id !== shown);
        }
    }
}
