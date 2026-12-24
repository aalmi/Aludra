import QtQuick
import QtTest
import "../../qml/app"
import "../../qml/app/settings"

// When the settings hear that a change was stored (settings/SettingsClient.qml): once the state
// shown knows of it, also when a question sent later was answered first, and at the latest when
// the state cannot be read.
Item {
    id: root

    function stateOf(revision: double): var {
        return {
            "api": 2,
            "revision": revision,
            "plugins": []
        };
    }

    Component {
        id: clientComponent

        SettingsClient {
            // The answer to the change under way.
            property var answered: null

            function send(method: string, path: string, body: var, done: var, owner = null): var {
                answered = done;
                return null;
            }

            serviceState: ServiceState {
                // The test answers the questions itself.
                function poll() {
                    ticket();
                }
            }
        }
    }

    TestCase {
        name: "SettingsClient"

        property var told: []

        // A change whose answer comes after that of a question sent later.
        function overtaken(owner = null): SettingsClient {
            told = [];
            const client = createTemporaryObject(clientComponent, root);
            client.post("/api/v2/settings", {}, problem => told.push(problem), owner);
            client.serviceState.noteAnswer(root.stateOf(5), client.serviceState.ticket());
            client.answered(null, root.stateOf(6));
            return client;
        }

        function test_an_answer_in_order_is_told_at_once() {
            told = [];
            const client = createTemporaryObject(clientComponent, root);
            client.post("/api/v2/settings", {}, problem => told.push(problem));
            client.answered(null, root.stateOf(6));
            compare(told, [null]);
            compare(client.serviceState.revision, 6);
        }

        function test_an_overtaken_answer_is_told_with_the_next_state() {
            const client = overtaken();
            compare(told, [], "the state shown may be from before the change");
            const state = client.serviceState;
            state.noteAnswer(root.stateOf(6), state.sentTickets);
            compare(told, [null]);
            state.noteAnswer(root.stateOf(7), state.ticket());
            compare(told, [null], "once only");
        }

        // A question under way may be older than the change: only the one after it counts.
        function test_a_question_under_way_does_not_count() {
            const client = createTemporaryObject(clientComponent, root);
            const state = client.serviceState;
            told = [];
            client.post("/api/v2/settings", {}, problem => told.push(problem));
            state.noteAnswer(root.stateOf(5), state.ticket());
            const underWay = state.ticket();
            state.request = {};
            client.answered(null, root.stateOf(6));
            state.noteAnswer(root.stateOf(5), underWay);
            compare(told, [], "asked before the answer");
            state.request = null;
            state.refresh();
            state.noteAnswer(root.stateOf(6), state.sentTickets);
            compare(told, [null]);
        }

        // The question was sent after the change and read before it was made. Its answer comes last.
        function test_a_question_answered_late_does_not_bring_back_the_old_state() {
            told = [];
            const client = createTemporaryObject(clientComponent, root);
            const state = client.serviceState;
            client.post("/api/v2/settings", {}, problem => told.push(problem));
            const underWay = state.ticket();
            client.answered(null, root.stateOf(6));
            compare(told, [null]);
            verify(!state.noteAnswer(root.stateOf(5), underWay), "may be from before the change");
            compare(state.revision, 6);
            verify(!state.noteAnswer(null, underWay), "unchanged since a state that is gone");
            verify(state.noteAnswer(root.stateOf(7), state.ticket()));
            compare(state.revision, 7);
        }

        // Two changes under way: the answer that comes second may be from before the first.
        function test_the_second_of_two_changes_waits_for_the_next_state() {
            told = [];
            const client = createTemporaryObject(clientComponent, root);
            const state = client.serviceState;
            client.post("/api/v2/settings", {}, () => told.push("first"));
            const first = client.answered;
            client.post("/api/v2/settings", {}, () => told.push("second"));
            const second = client.answered;
            first(null, root.stateOf(7));
            second(null, root.stateOf(6));
            compare(told, ["first"]);
            compare(state.revision, 7);
            verify(state.noteAnswer(root.stateOf(7), state.sentTickets));
            compare(told, ["first", "second"]);
        }

        // Hearing of one change sends the next: that one is newer than the state just shown.
        function test_a_change_sent_on_being_told_is_shown_at_once() {
            told = [];
            const client = createTemporaryObject(clientComponent, root);
            const state = client.serviceState;
            client.post("/api/v2/settings", {}, () => client.post("/api/v2/settings", {}, () => told.push("next")));
            const waiting = client.answered;
            client.post("/api/v2/plugins/clock", {}, () => told.push("other"));
            const other = client.answered;
            state.noteAnswer(root.stateOf(5), state.ticket());
            waiting(null, root.stateOf(6));
            other(null, root.stateOf(6));
            client.post("/api/v2/device", {}, () => told.push("later"));
            client.answered(null, root.stateOf(7));
            verify(told.includes("later"));
            client.answered(null, root.stateOf(8));
            verify(told.includes("next"), "not left out");
            compare(state.revision, 8);
        }

        function test_what_is_told_can_take_back_another() {
            const client = createTemporaryObject(clientComponent, root);
            told = [];
            const both = [];
            client.post("/api/v2/settings", {}, () => {
                told.push("first");
                client.forget(root);
            });
            both.push(client.answered);
            client.post("/api/v2/plugins/clock", {}, () => told.push("second"), root);
            both.push(client.answered);
            client.serviceState.noteAnswer(root.stateOf(5), client.serviceState.ticket());
            for (const answered of both)
                answered(null, root.stateOf(6));
            ignoreWarning(/^service: state not available/);
            client.serviceState.noteFailure("gone");
            compare(told, ["first"]);
        }

        function test_without_a_state_nobody_is_kept_waiting() {
            const client = overtaken();
            ignoreWarning(/^service: state not available/);
            client.serviceState.noteFailure("gone");
            compare(told, [null]);
        }

        function test_a_page_that_has_gone_is_not_told() {
            const client = overtaken(root);
            client.forget(root);
            client.serviceState.noteAnswer(root.stateOf(6), client.serviceState.sentTickets);
            compare(told, []);
        }

        function test_a_refused_change_is_told_at_once() {
            told = [];
            const client = createTemporaryObject(clientComponent, root);
            client.post("/api/v2/settings", {}, problem => told.push(problem));
            client.answered("refused", null);
            compare(told, ["refused"]);
        }
    }
}
