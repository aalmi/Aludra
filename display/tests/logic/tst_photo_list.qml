import QtQuick
import Frame
import ".."

// The list of photos: one that could not be fetched (the service was restarting) is asked for
// again with growing pauses until it arrives. The display never stays without photos for good.
// A page the service left a photo out of is not taken for the last one. A list that changes keeps
// the slideshow where it was.
Harness {
    id: harness

    FrameTestCase {
        name: "PhotoList"
        harness: harness

        function test_a_list_that_failed_is_fetched_again() {
            // The list of a test before must not count as the one of this test.
            stage.photos.list.accept([]);
            start({
                "only": ["clock"],
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 3,
                            "revision": 41
                        }
                    }
                }
            });
            const list = stage.photos.list;
            tryVerify(() => list.photos.length === 3, 5000);
            const before = list.listed;
            ignoreWarning(/photos: list not available/);
            serviceDown(true);
            // What a new revision of the list does, while the service does not answer.
            list.reload();
            tryVerify(() => list.failures === 1, 5000);
            serviceDown(false);
            tryVerify(() => list.listed !== before, 3 * list.retryDelay(1));
            compare(list.failures, 0, "counted from the start again");
            compare(list.photos.length, 3);
        }

        function test_a_short_page_in_the_middle_is_not_the_end() {
            const list = stage.photos.list;
            const size = list.pageSize;
            try {
                list.pageSize = 3;
                start({
                    "only": ["clock"],
                    "unlisted_photos": [1, 3, 4, 5],
                    "state": {
                        "slideshow": {
                            "shuffle": false,
                            "photos": {
                                "count": 11,
                                "revision": 77
                            }
                        }
                    }
                });
                tryVerify(() => list.loaded && list.listed.length === 7, 5000, "pages of 2, 0, 3 and 2 photos");
                compare(list.listed.map(photo => Number(photo.id)), [1, 3, 7, 8, 9, 10, 11]);
            } finally {
                list.pageSize = size;
            }
        }

        // `count` photos in the order of the service (or shuffled), the slideshow standing still.
        function listOf(count: int, revision: int, shuffle: bool): var {
            start({
                "only": ["clock"],
                "state": {
                    "slideshow": {
                        "shuffle": shuffle,
                        "photos": {
                            "count": count,
                            "revision": revision
                        }
                    }
                }
            });
            const list = stage.photos.list;
            stage.slideshow.paused = true;
            tryVerify(() => list.loaded && list.shuffle === shuffle && list.photos.length === count, 5000);
            return list;
        }

        function ids(photos: var): var {
            return photos.map(photo => photo.id);
        }

        // The photo is deleted while it shows: no photo stays under the words for "no photos".
        function test_a_list_that_becomes_empty_leaves_no_photo_behind() {
            const list = listOf(3, 42, false);
            const photos = stage.photos;
            tryVerify(() => photos.front.ready && photos.front.shown && photos.pending < 0, 5000);
            const all = list.listed;
            list.accept([]);
            verify(photos.empty);
            verify(!photos.front.shown && !photos.back.shown);
            compare(photos.front.photo, null);
            compare(photos.back.photo, null);
            tryCompare(photos.front, "opacity", 0);
            list.accept(all);
            tryVerify(() => photos.front.shown && photos.front.ready && photos.front.photo?.id === all[0].id, 5000, "a photo shows again");
        }

        // Deleted while it shows, the photo makes way for the one that followed it, not the first.
        function test_the_photo_after_a_deleted_one_takes_its_place() {
            const list = listOf(5, 43, false);
            const show = stage.slideshow;
            const all = list.listed;
            show.index = 2;
            list.accept(all.filter(photo => photo.id !== all[2].id));
            compare(show.current.id, all[3].id);
            show.index = 3;
            list.accept(all.filter(photo => photo.id !== all[2].id && photo.id !== all[4].id));
            compare(show.current.id, all[0].id, "after the last comes the first");
        }

        // Shuffled, a new list (a photo deleted or added) does not shuffle again: the photos seen
        // in this round would come again. New photos are mixed in among the others.
        function test_a_shuffled_order_stays_when_the_list_changes() {
            const list = listOf(12, 44, true);
            const all = list.listed;
            const order = ids(list.photos);
            const gone = [all[3].id, all[8].id];
            list.accept(all.filter(photo => !gone.includes(photo.id)));
            compare(ids(list.photos), order.filter(id => !gone.includes(id)), "a deleted photo leaves the order as it was");
            list.accept(all);
            compare(ids(list.photos).filter(id => !gone.includes(id)), order.filter(id => !gone.includes(id)), "an added photo too");
            compare(ids(list.photos).slice().sort(), ids(all).slice().sort());
        }

        function test_the_pause_grows_up_to_the_longest() {
            const list = stage.photos.list;
            compare(list.retryDelay(1), Style.delayPhotoListRetry);
            compare(list.retryDelay(2), 2 * Style.delayPhotoListRetry);
            compare(list.retryDelay(3), 4 * Style.delayPhotoListRetry);
            compare(list.retryDelay(30), Style.delayPhotoListRetryMost);
        }
    }
}
