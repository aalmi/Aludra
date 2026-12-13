import QtQuick
import QtTest
import "../../qml/app/Http.js" as Http
import "../../qml/app/settings"

// The rows that set a moment part by part (settings/MomentRows.qml) against the table of cases
// that the page for the phone and the service work through as well (tests/moment_cases.json,
// asked from the mock service: a test cannot read files).
Item {
    id: root

    property var cases: null
    property var next: null

    function load() {
        Http.request("GET", "http://127.0.0.1:18042/mock/moment-cases", null, 1000000, (error, answer) => {
            root.cases = error === null ? answer : {
                "limits": {},
                "steps": [],
                "days": []
            };
        });
    }

    Component.onCompleted: load()

    Component {
        id: rowsComponent

        MomentRows {
            parts: ["day", "month", "year"]
        }
    }

    TestCase {
        id: test

        name: "MomentRows"
        when: root.cases !== null

        function test_the_limits_are_those_of_the_table() {
            const rows = createTemporaryObject(rowsComponent, root);
            compare(rows.firstYear, root.cases.limits.firstYear);
            compare(rows.lastYear, root.cases.limits.lastYear);
            compare(rows.leapYear, root.cases.limits.leapYear);
        }

        function test_steps() {
            verify(root.cases.steps.length > 0, "the table of cases is there");
            for (const one of root.cases.steps) {
                const rows = createTemporaryObject(rowsComponent, root);
                rows.moment = one.moment;
                root.next = null;
                rows.stepped.connect(next => {
                    root.next = next;
                });
                rows.step(one.part, one.direction);
                compare(root.next, one.expect, one.name);
            }
        }

        function test_days() {
            verify(root.cases.days.length > 0, "the table of cases is there");
            for (const one of root.cases.days) {
                const rows = createTemporaryObject(rowsComponent, root);
                compare(rows.dayFrom(one.value, one.withYear), one.expect, one.name);
            }
        }
    }
}
