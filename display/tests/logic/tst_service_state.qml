import QtQuick
import QtTest
import Frame
import "../../qml/app"
import "../../qml/app/Http.js" as Http

// The copy of the state (ServiceState.qml) against the mock service, without the rest of the
// display: an answer that is older than the state shown is left out, a question that hangs is
// given up (its connection closed) and asked anew, and an event during a question leads to one
// more question right after its answer.
Item {
    id: root

    readonly property string mock: "http://127.0.0.1:18042"
    readonly property int maxChars: 1000000
    property int scenarioRevision: -1

    function scenario(changes: var) {
        scenarioRevision = -1;
        Http.request("POST", mock + "/mock/scenario", changes, maxChars, (error, answer) => {
            root.scenarioRevision = error === null ? answer.revision : -2;
        });
    }

    function stateOf(revision: double): var {
        return {
            "api": 2,
            "revision": revision,
            "layout": {
                "bar_side": revision % 2 === 0 ? "left" : "right"
            },
            "plugins": []
        };
    }

    Component {
        id: stateComponent

        ServiceState {}
    }

    TestCase {
        name: "ServiceState"
        when: windowShown

        function cleanup() {
            root.scenario({});
            tryVerify(() => root.scenarioRevision >= 0);
        }

        // Two requests under way: the one sent later answers first. The earlier answer, coming
        // after it, is older and must not replace it.
        function test_an_older_answer_does_not_replace_a_newer_state() {
            const state = createTemporaryObject(stateComponent, root);
            const first = state.ticket();
            const second = state.ticket();
            verify(state.noteAnswer(root.stateOf(6), second));
            compare(state.revision, 6);
            verify(!state.noteAnswer(root.stateOf(5), first), "the older answer is left out");
            compare(state.revision, 6);
            compare(state.layout.bar_side, "left");
            // A question sent after both is shown again.
            const third = state.ticket();
            verify(state.noteAnswer(root.stateOf(7), third));
            compare(state.revision, 7);
        }

        // A service of another API version answers, but with nothing the display can show: that
        // is no answer, and after a few the frame says the service cannot be reached.
        function test_an_answer_of_another_api_version_counts_as_none() {
            const state = createTemporaryObject(stateComponent, root);
            verify(state.noteAnswer(root.stateOf(6), state.ticket()));
            const foreign = root.stateOf(7);
            foreign.api = 3;
            ignoreWarning(/^service: state not available \(answer is not a state of API version 2\)/);
            for (let tries = 0; tries < Style.stateSyncFailuresBeforeNotice; tries += 1)
                verify(state.noteAnswer(foreign, state.ticket()));
            verify(!state.reachable, "the frame says the service cannot be reached");
            compare(state.revision, 6);
            verify(state.noteAnswer(root.stateOf(8), state.ticket()));
            verify(state.reachable);
            compare(state.failures, 0);
        }

        // The service counts revisions from the clock (seconds): from 2038 on, or earlier with a
        // clock set far ahead, beyond the range of an int.
        function test_a_revision_beyond_the_range_of_an_int() {
            const state = createTemporaryObject(stateComponent, root);
            const late = 2147483647 + 6;
            verify(state.noteAnswer(root.stateOf(late), state.ticket()));
            compare(state.revision, late);
        }

        function test_a_question_that_hangs_is_given_up_and_asked_anew() {
            root.scenario({
                "hold_state": true,
                "no_events": true
            });
            tryVerify(() => root.scenarioRevision >= 0);
            const state = createTemporaryObject(stateComponent, root, {
                "service": root.mock
            });
            tryVerify(() => state.request !== null);
            const hanging = state.request;
            let closed = false;
            const abort = hanging.abort;
            hanging.abort = () => {
                closed = true;
                abort();
            };
            // Asked again before the limit: the question under way is kept.
            state.poll();
            verify(state.request === hanging);
            // As if the limit had passed.
            state.sentAt -= Style.timeoutStateSync + 1;
            ignoreWarning(/service: state not available \(no answer within/);
            state.poll();
            verify(closed, "the connection of the question given up is closed");
            verify(state.request !== null && state.request !== hanging, "a new question is under way");
            compare(state.failures, 1);
            // The service answers again: the new question gets the state.
            root.scenario({
                "no_events": true
            });
            tryVerify(() => state.known, 5000);
            compare(state.failures, 0);
        }

        // A change is answered while a question is under way: the answer to the question is left
        // out, and the state is asked for once more in the same moment.
        function test_a_question_overtaken_by_a_change_is_asked_again() {
            root.scenario({
                "hold_state": true,
                "no_events": true
            });
            tryVerify(() => root.scenarioRevision >= 0);
            const state = createTemporaryObject(stateComponent, root, {
                "service": root.mock
            });
            tryVerify(() => state.request !== null);
            // The change and the question went out together: their tickets do not tell which is older.
            compare(state.adopt(root.stateOf(1), state.sentTickets), state.sentTickets);
            const sent = state.sentTickets;
            compare(state.revision, 1);
            root.scenario({
                "no_events": true
            });
            // Well before the next regular question (Style.intervalStateSync).
            tryVerify(() => state.revision > 1, 2000);
            compare(state.shownTicket, sent + 1, "shown by the question sent after the change");
        }

        function test_an_event_during_a_question_asks_again_after_its_answer() {
            root.scenario({
                "hold_state": true,
                "no_events": true
            });
            tryVerify(() => root.scenarioRevision >= 0);
            const state = createTemporaryObject(stateComponent, root, {
                "service": root.mock
            });
            tryVerify(() => state.request !== null);
            const sent = state.sentTickets;
            state.noteEvent("state", JSON.stringify({
                "revision": 99
            }));
            verify(state.askAgain, "the answer under way may be older than the event");
            compare(state.sentTickets, sent, "no second question while one is under way");
            root.scenario({
                "no_events": true
            });
            // Asked again in the same moment the answer is taken, not with the next regular question.
            tryVerify(() => state.known, 5000);
            compare(state.sentTickets, sent + 1);
        }
    }
}
