import QtQuick
import Frame
import ".."

// Photos that plugins suggest to the slideshow: woven in every third automatic step, in their
// order and starting over, with their line above place and date, and everything they must not
// disturb: the order of the list, a swipe, a pinned photo, the photo loaded ahead.
Harness {
    id: harness

    FrameTestCase {
        id: test

        name: "Suggestions"
        harness: harness

        readonly property var show: stage.slideshow
        readonly property string line: "Heute vor 3 Jahren"

        function photoId(number: int): string {
            return String(number).padStart(24, "0");
        }

        // A state with eight photos in which the photos with these numbers are suggested.
        function scenario(numbers: var, slideshow: var): var {
            return {
                "only": ["clock"],
                "state": {
                    "slideshow": Object.assign({
                        "suggestions": numbers.map(number => ({
                                    "photo": test.photoId(number),
                                    "line": test.line + " (" + number + ")",
                                    "plugin": "memories"
                                }))
                    }, slideshow ?? {})
                }
            };
        }

        // Starts with the first photo of the list showing. Only the test moves the slideshow on.
        function begin(numbers: var, slideshow: var) {
            start(scenario(numbers, slideshow));
            show.paused = true;
            show.woven = null;
            if (!show.pinned)
                show.index = 0;
            show.stepsSinceSuggestion = 0;
            show.suggestionCursor = 0;
            tryCompare(show, "count", 8);
            tryCompare(show.suggestions, "length", numbers.filter(number => number <= 8).length);
        }

        function number(photo: var): int {
            return photo === null ? 0 : parseInt(photo.id);
        }

        // What shows after each of `steps` automatic steps: the number of the photo, negative for a
        // suggested one. Checks on the way that the photo loaded ahead is the one that comes.
        function run(steps: int): var {
            const shown = [];
            for (let step = 0; step < steps; step++) {
                const announced = number(show.upcoming);
                show.advance();
                compare(number(show.current), announced, "the photo loaded ahead is the one that comes (step " + step + ")");
                shown.push(show.woven === null ? number(show.current) : -number(show.current));
            }
            return shown;
        }

        function test_every_third_automatic_step_shows_the_next_suggestion() {
            begin([5, 7]);
            compare(Style.suggestionEvery, 3);
            compare(run(9), [2, 3, -5, 4, 5, -7, 6, 7, -5], "in their order, starting over, the list goes on where it was");
            compare(show.current.line, line + " (5)");
        }

        function test_suggested_photo_carries_its_line_and_others_none() {
            begin([5]);
            run(3);
            compare(show.current.line, line + " (5)");
            compare(show.current.place, "München", "it is the entry of the list, with the line");
            run(1);
            compare(show.current.line, undefined);
        }

        function test_without_suggestions_the_list_runs_as_before() {
            begin([]);
            compare(run(5), [2, 3, 4, 5, 6]);
        }

        function test_suggestion_of_a_photo_that_is_not_in_the_list_is_left_out() {
            begin([99, 6]);
            compare(show.suggestions.length, 1);
            compare(run(3), [2, 3, -6]);
        }

        function test_swipe_back_from_a_suggested_photo_returns_to_the_photo_before() {
            begin([6]);
            compare(run(3), [2, 3, -6]);
            show.step(-1);
            compare(number(show.current), 3);
            compare(show.woven, null);
            compare(run(1), [4], "and the list goes on from there");
        }

        function test_swipe_forward_from_a_suggested_photo_goes_on_in_the_list() {
            begin([6]);
            run(3);
            show.step(1);
            compare(number(show.current), 4);
            compare(show.woven, null);
        }

        function test_swipes_do_not_count_as_automatic_steps() {
            begin([1]);
            show.step(1);
            show.step(1);
            show.step(1);
            compare(number(show.current), 4);
            compare(run(3), [5, 6, -1]);
        }

        function test_same_photo_never_shows_twice_in_a_row() {
            // Photo 4 is suggested: once it follows in the list anyway, once it is showing.
            begin([4]);
            const shown = run(12).map(Math.abs);
            compare(shown.slice(0, 5), [2, 3, 4, 5, 4], "woven in as soon as it would not repeat");
            for (let at = 1; at < shown.length; at++)
                verify(shown[at] !== shown[at - 1], "twice in a row at step " + at + ": " + shown);
        }

        function test_pinned_photo_is_never_replaced() {
            begin([5], {
                "pinned": photoId(2)
            });
            tryCompare(show, "pinned", true);
            compare(show.upcoming, null);
            show.stepsSinceSuggestion = 5;
            show.advance();
            show.advance();
            compare(number(show.current), 2);
            compare(show.woven, null);
        }

        function test_pinning_while_a_suggested_photo_shows_shows_the_pinned_one() {
            begin([5]);
            run(3);
            harness.actions.pinPhoto(photoId(7));
            tryCompare(show, "pinned", true);
            compare(number(show.current), 7);
            compare(show.current.line, undefined);
            harness.actions.pinPhoto(null);
            tryCompare(show, "pinned", false);
        }

        function test_same_rhythm_with_shuffle() {
            begin([5, 7], {
                "shuffle": true
            });
            const order = show.photos.map(photo => number(photo));
            compare(order.slice().sort().join(), "1,2,3,4,5,6,7,8");
            // A suggestion is left out while it is the photo showing or the one that follows
            // (Slideshow.nextSuggestion), so a random order with 5 and 7 side by side where a
            // suggestion is due would skip it. Starting at photo 5 keeps it out of those places.
            const start = order.indexOf(5);
            show.index = start;
            const inOrder = offset => order[(start + offset) % order.length];
            const shown = run(6);
            compare([shown[0], shown[1], shown[3], shown[4]], [inOrder(1), inOrder(2), inOrder(3), inOrder(4)], "the shuffled list in between");
            verify(shown[2] < 0 && shown[5] < 0, "every third step a suggested photo: " + shown);
            verify([5, 7].includes(-shown[2]) && [5, 7].includes(-shown[5]));
        }

        function test_new_list_keeps_the_place_and_the_suggested_photo() {
            begin([6]);
            run(3);
            harness.apply(scenario([6], {
                "photos": {
                    "count": 8,
                    "internal": 8,
                    "revision": 2
                }
            }));
            tryVerify(() => harness.settled, 10000);
            wait(500);
            compare(number(show.current), 6);
            compare(show.current.line, line + " (6)");
            show.paused = true;
            compare(run(1), [4]);
        }

        function test_time_weaves_suggestions_in() {
            begin([6], {
                "interval_s": 3
            });
            show.stepsSinceSuggestion = 2;
            show.paused = false;
            // After a pause the first step comes soon. It is the third one.
            tryVerify(() => show.woven !== null, Style.delayAfterPause + 6000);
            compare(number(show.current), 6);
            tryVerify(() => show.woven === null, 3000 + 6000);
            compare(number(show.current), 2);
            show.paused = true;
        }

        function test_line_stands_above_place_and_date() {
            begin([5]);
            run(3);
            tryVerify(() => stage.photos.front.photo?.id === photoId(5) && stage.photos.front.ready && stage.photos.pending < 0, 5000);
            const front = stage.photos.front;
            const shownLine = findChild(front, "captionLine");
            const place = findChild(front, "captionPlace");
            verify(shownLine.visible);
            compare(shownLine.text, line + " (5)");
            compare(place.text, "München");
            verify(shownLine.y + shownLine.height <= place.y, "above the place");
            compare(shownLine.textStyle, Style.fontCaptionSecondary);
            verify(!shownLine.truncated);
            show.step(1);
            tryVerify(() => stage.photos.front.photo?.id === photoId(4) && stage.photos.pending < 0, 5000);
            verify(!findChild(stage.photos.front, "captionLine").visible, "a photo of the list has no such line");
        }

        function test_long_line_is_cut_off_at_the_edge_of_the_photo() {
            start({
                "state": {
                    "slideshow": {
                        "suggestions": [
                            {
                                "photo": photoId(2),
                                "line": "Heute vor zwölf Jahren am zweiten Weihnachtsfeiertag bei Oma",
                                "plugin": "memories"
                            }
                        ]
                    }
                }
            });
            show.paused = true;
            show.woven = null;
            show.index = 3;
            show.stepsSinceSuggestion = 2;
            tryCompare(show.suggestions, "length", 1);
            show.advance();
            tryVerify(() => stage.photos.front.photo?.id === photoId(2) && stage.photos.front.ready && stage.photos.pending < 0, 5000);
            const shownLine = findChild(stage.photos.front, "captionLine");
            // Photo 2 stands upright: fitted into the area beside the bar it is narrow.
            verify(shownLine.truncated, "cut off with an ellipsis");
            verify(shownLine.width <= stage.photos.front.width - 2 * Style.captionInsetSide);
        }

        function test_line_obeys_the_caption_switch() {
            begin([5], {
                "caption": false
            });
            run(3);
            tryVerify(() => stage.photos.front.photo?.id === photoId(5) && stage.photos.pending < 0, 5000);
            const shownLine = findChild(stage.photos.front, "captionLine");
            verify(!shownLine.visible, "no caption, no line");
        }

        function test_photo_card_shows_the_suggested_photo_without_a_line() {
            begin([5]);
            run(3);
            stage.open("clock");
            tryVerify(() => stage.bar.photoCard.visible);
            const card = findChild(stage.bar, "photoCard");
            tryVerify(() => card.source.toString().includes(photoId(5)));
            verify(findChild(card, "captionLine") === null);
            stage.close();
        }
    }
}
