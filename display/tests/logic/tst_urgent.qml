import QtQuick
import Frame
import ".."

// A card that reports itself (`urgent`): forward once, not again
// and again, favoured for a while, and never against the night rest or the user. The stack holds
// the test plugin `declared` (it may report itself) between cards that may not. The clock is the
// stopped one of the harness, moved on by the tests.
Harness {
    id: harness

    FrameTestCase {
        name: "Urgent"
        harness: harness

        readonly property var stack: stage.bar.stack
        readonly property int minute: 60000
        readonly property string plain: "display/tests/plugins/abroad"
        readonly property string reporting: "display/tests/plugins/declared"

        // The stack with the cards first, declared, third, last, all loaded. `more` changes single
        // plugins.
        function begin(more: var) {
            const plugins = Object.assign({
                "first": {
                    "path": plain
                },
                "declared": {},
                "third": {
                    "path": plain
                },
                "last": {
                    "path": plain
                }
            }, more);
            start({
                "only": ["first", "declared", "third", "last"],
                "plugins": plugins
            });
            tryCompare(stack, "shownIds", ["first", "declared", "third", "last"]);
            tryVerify(() => stack.cards().every(card => card.loaded));
        }

        function card(id: string): var {
            const found = findChild(stack.cardOf(id), "declaredCard");
            verify(found !== null, "the card of " + id + " is loaded");
            return found;
        }

        // Moves the clock for durations on (a drag lets it run again: it stands again from now).
        function pass(ms: real) {
            Device.frozenElapsedMs = (isNaN(Device.frozenElapsedMs) ? standingClock() : Device.frozenElapsedMs) + ms;
        }

        // In whole milliseconds: sums of fractions could end a pause a hair too early or late.
        function standingClock(): real {
            return Math.round(Device.elapsedMs());
        }

        function init() {
            Device.frozenElapsedMs = standingClock();
        }

        // The cards the stack shows over this many changes of its own.
        function round(changes: int): var {
            const seen = [];
            for (let i = 0; i < changes; i++) {
                stack.advance();
                seen.push(stack.frontId);
            }
            return seen;
        }

        function cleanup() {
            Device.frozenNowMs = harness.frozenNow;
            Device.frozenElapsedMs = NaN;
            stage.openedId = "";
            // The next test starts from a stack nobody has reported to or touched.
            stack.attention.cameAt = {};
            stack.attention.touchedAt = -Infinity;
            start({
                "only": ["clock"]
            });
        }

        function test_card_that_starts_reporting_comes_forward_at_once() {
            begin({});
            verify(!stack.cardOf("declared").urgent);
            card("declared").urgent = true;
            compare(stack.frontId, "declared");
            compare(stack.direction, 1, "with the movement of an automatic change");
            compare(stack.leaveOffset, 0);
        }

        function test_card_that_appears_while_reporting_comes_forward() {
            begin({
                "declared": {
                    "data": {
                        "urgent": true
                    }
                }
            });
            tryCompare(stack, "frontId", "declared");
        }

        function test_after_a_touch_it_waits_for_the_next_automatic_change() {
            begin({});
            mouseClick(stack);
            pass(Style.stackUrgentTouchPause - 1);
            card("declared").urgent = true;
            compare(stack.frontId, "first", "a finger was on the stack a moment ago");
            pass(5 * minute);
            compare(stack.frontId, "first", "time alone does not bring it");
            stack.advance();
            compare(stack.frontId, "declared");
        }

        function test_long_after_a_touch_it_comes_at_once() {
            begin({});
            mouseClick(stack);
            pass(Style.stackUrgentTouchPause);
            card("declared").urgent = true;
            compare(stack.frontId, "declared");
        }

        function test_waiting_card_that_stopped_reporting_does_not_come() {
            begin({});
            stack.attention.touched();
            card("declared").urgent = true;
            card("declared").urgent = false;
            stack.advance();
            compare(stack.frontId, "declared", "only because it is the next card anyway");
            compare(round(3), ["third", "last", "first"]);
        }

        function test_it_comes_forward_by_itself_at_most_every_ten_minutes() {
            begin({});
            const declared = card("declared");
            declared.urgent = true;
            compare(stack.frontId, "declared");
            stack.bring("third", 1, 0);
            for (let i = 0; i < 3; i++) {
                declared.urgent = false;
                pass(minute);
                declared.urgent = true;
                compare(stack.frontId, "third", "however often it flips");
            }
            declared.urgent = false;
            pass(Style.stackUrgentRepeatPause - 3 * minute);
            declared.urgent = true;
            compare(stack.frontId, "declared", "ten minutes after it last came");
        }

        function test_favoured_card_returns_after_every_other_card() {
            begin({});
            card("declared").urgent = true;
            compare(round(6), ["third", "declared", "last", "declared", "first", "declared"]);
        }

        function test_favoured_card_stays_twice_as_long() {
            begin({});
            const turn = findChild(stack, "turn");
            verify(turn.running);
            compare(turn.interval, Style.intervalStack);
            card("declared").urgent = true;
            compare(turn.interval, Style.intervalStack * Style.stackUrgentDwellFactor);
            compare(turn.interval, 30000);
            turn.triggered();
            compare(stack.frontId, "third", "the timer makes the automatic change");
            compare(turn.interval, Style.intervalStack);
        }

        function test_after_fifteen_minutes_it_is_a_card_like_the_others() {
            begin({});
            card("declared").urgent = true;
            pass(Style.stackUrgentFavourDuration - 1);
            compare(round(2), ["third", "declared"]);
            pass(1);
            compare(findChild(stack, "turn").interval, Style.intervalStack);
            compare(round(4), ["third", "last", "first", "declared"]);
        }

        // The clock of the day set by hand or by the network moves no pause of the stack.
        function test_setting_the_clock_neither_ends_nor_stretches_the_pauses() {
            begin({});
            const declared = card("declared");
            declared.urgent = true;
            compare(stack.frontId, "declared");
            Device.frozenNowMs = harness.frozenNow + 24 * 60 * minute;
            compare(findChild(stack, "turn").interval, Style.intervalStack * Style.stackUrgentDwellFactor, "still favoured a day ahead");
            stack.bring("third", 1, 0);
            declared.urgent = false;
            Device.frozenNowMs = harness.frozenNow - 60 * minute;
            declared.urgent = true;
            compare(stack.frontId, "third", "set back, it does not come again within ten minutes");
            pass(Style.stackUrgentRepeatPause);
            declared.urgent = false;
            declared.urgent = true;
            compare(stack.frontId, "declared");
        }

        function test_card_that_stops_reporting_is_no_longer_favoured() {
            begin({});
            card("declared").urgent = true;
            compare(round(2), ["third", "declared"]);
            card("declared").urgent = false;
            compare(round(4), ["third", "last", "first", "declared"]);
        }

        function test_swipe_of_the_user_wins_and_is_not_undone() {
            begin({});
            card("declared").urgent = true;
            compare(stack.frontId, "declared");
            const middle = stack.mapToItem(harness, stack.width / 2, stack.height / 2);
            drag(middle.x, middle.y, 0, -90, 120);
            compare(stack.frontId, "third");
            wait(400);
            compare(stack.frontId, "third", "nothing brings the card back");
            compare(round(2), ["declared", "last"], "the next change of its own follows the rules again");
        }

        function test_nothing_happens_under_the_night_rest_and_it_counts_anew_afterwards() {
            begin({});
            const day = harness.serviceState.device;
            harness.serviceState.device = Object.assign({}, day, {
                "night": true
            });
            verify(!stack.visible);
            card("declared").urgent = true;
            compare(stack.frontId, "first");
            verify(!findChild(stack, "turn").running);
            harness.serviceState.device = day;
            verify(stack.visible);
            compare(stack.frontId, "declared", "still reporting when the stack is to be seen again");
        }

        function test_nothing_happens_behind_the_settings() {
            begin({});
            stage.openSettings();
            tryVerify(() => stage.covered);
            card("declared").urgent = true;
            compare(stack.frontId, "first");
            stage.settingsOpen = false;
            tryCompare(stack, "frontId", "declared");
        }

        function test_coming_back_into_view_does_not_bring_it_again_within_ten_minutes() {
            begin({});
            card("declared").urgent = true;
            stack.bring("third", 1, 0);
            const day = harness.serviceState.device;
            harness.serviceState.device = Object.assign({}, day, {
                "night": true
            });
            pass(minute);
            harness.serviceState.device = day;
            compare(stack.frontId, "third");
        }

        function test_card_shown_large_is_not_in_the_stack_and_comes_forward_when_it_returns() {
            begin({});
            stage.open("declared");
            tryVerify(() => !stack.shownIds.includes("declared"));
            const front = stack.frontId;
            card("declared").urgent = true;
            compare(stack.frontId, front);
            compare(stack.attention.urgentIds, []);
            stage.openedId = "";
            tryCompare(stack, "frontId", "declared");
        }

        function test_plugin_without_the_permission_is_a_card_like_the_others() {
            begin({
                "declared": {
                    "allow": {
                        "attention": false
                    }
                }
            });
            card("declared").urgent = true;
            compare(stack.frontId, "first");
            compare(round(2), ["declared", "third"]);
        }

        function test_plugin_that_does_not_name_attention_is_a_card_like_the_others() {
            begin({
                "third": {
                    "path": reporting,
                    "allow": {
                        "attention": true
                    }
                }
            });
            card("third").urgent = true;
            compare(stack.frontId, "first");
            verify(!stack.cardOf("third").urgent);
        }

        function test_permission_given_later_lets_a_reporting_card_come_forward() {
            begin({
                "declared": {
                    "allow": {
                        "attention": false
                    }
                }
            });
            card("declared").urgent = true;
            harness.actions.post("/api/v2/plugins/declared", {
                "allow": {
                    "attention": true
                }
            });
            tryCompare(stack, "frontId", "declared");
        }

        function test_two_reporting_cards_take_turns_with_the_others() {
            begin({
                "last": {
                    "path": reporting,
                    "uses": ["attention"],
                    "allow": {
                        "attention": true
                    }
                }
            });
            card("declared").urgent = true;
            card("last").urgent = true;
            compare(stack.frontId, "last");
            compare(round(5), ["third", "declared", "last", "first", "declared"]);
        }
    }
}
