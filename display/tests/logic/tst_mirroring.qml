import QtQuick
import Frame
import ".."

// A language written from right to left mirrors the picture: the parts that are placed by hand
// change sides as well as those that are anchored, and a tap still hits what is drawn.
Harness {
    id: harness

    SettingsTestCase {
        name: "Mirroring"
        harness: harness

        readonly property var arabic: ({
                "state": {
                    "context": {
                        "language": "ar"
                    }
                }
            })

        // Left and right edge of `item` on the screen.
        function span(item: Item): var {
            const box = item.mapToItem(harness, 0, 0, item.width, item.height);
            return {
                "left": box.x,
                "right": box.x + box.width
            };
        }

        function cleanup() {
            harness.powerDialog.phase = "";
        }

        function test_a_row_has_its_title_right_of_its_value() {
            openAt(arabic, "display");
            verify(Texts.rightToLeft);
            const row = placed("rotation");
            const title = span(findChild(row, "rowTitle"));
            const value = span(findChild(row, "rowValue"));
            verify(title.left > value.right, "the title stands right of the value");
            verify(span(row).right - title.right < span(row).right - span(row).left, "the title starts at the right");
        }

        function test_the_sidebar_stands_right_of_the_section() {
            openAt(arabic, "display");
            verify(span(sheet.sections).left >= span(sheet.detail).right - 1, "the sidebar is right of the section");
            verify(span(sheet.header.doneButton).right < span(sheet.header.label).left, "\"Fertig\" stands at the left");
        }

        function test_a_widget_row_has_its_pill_left_of_its_name() {
            openAt(Object.assign({
                "only": ["clock", "sky"],
                "plugins": {
                    "sky": {
                        "enabled": false
                    }
                }
            }, arabic), "widgets");
            const row = placed("plugin:sky");
            const pill = findChild(row, "pill");
            compare(pill.text, "إضافة");
            verify(span(pill).right < span(findChild(row, "rowTitle")).left, "the pill stands left of the name");
            verify(span(part("chips/choice:all")).left > span(part("chips/choice:setup")).right, "the chips run from the right");
        }

        function test_a_country_row_has_its_name_right_of_its_check_mark() {
            openAt(arabic, "general");
            tap("country");
            tryVerify(() => page.phase === "shown");
            const row = placed("country:DE");
            verify(row.checked);
            const title = span(findChild(row, "rowTitle"));
            verify(span(row).right - title.right < (span(row).right - span(row).left) / 4, "the name starts at the right");
            compare(row.title, "ألمانيا");
        }

        function test_in_german_the_sides_are_as_before() {
            openAt({}, "display");
            verify(!Texts.rightToLeft);
            const row = placed("rotation");
            verify(span(findChild(row, "rowTitle")).right < span(findChild(row, "rowValue")).left);
            verify(span(sheet.sections).right <= span(sheet.detail).left + 1);
        }

        function test_the_dock_runs_from_the_right() {
            stage.settingsOpen = false;
            start(arabic);
            stage.controls.show();
            tryCompare(stage.dock, "opacity", 1);
            const clock = span(findChild(stage.dock, "dock:clock"));
            const weather = span(findChild(stage.dock, "dock:weather"));
            const settings = span(stage.dock.settingsButton);
            verify(clock.left > weather.right, "the first widget stands at the right");
            verify(settings.right < weather.left, "the settings symbol stays at the end, on the left");
            stage.controls.dismiss();
        }

        function test_a_question_has_its_confirmation_left_of_cancel() {
            start(arabic);
            const dialog = harness.powerDialog;
            dialog.phase = "asking";
            tryVerify(() => dialog.box.opacity === 1);
            verify(span(dialog.confirmButton).right <= span(dialog.cancelButton).left + 1, "the confirmation is left of cancel");
            const where = dialog.cancelButton.mapToItem(harness, dialog.cancelButton.width / 2, dialog.cancelButton.height / 2);
            mouseClick(harness, where.x, where.y);
            tryCompare(dialog, "phase", "");
        }
    }
}
