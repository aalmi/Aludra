import QtQuick
import Frame
import ".."

// The pages of the setting types `date` and `list` on a picture that is higher than wide
// (800 x 1280): one column with the narrow margins, and every row with its control inside it.
// The widget page as well: search field, chips and the pill of every row.
Harness {
    id: harness

    width: 800
    height: 1280

    SettingsTestCase {
        name: "SettingsListsPortrait"
        harness: harness

        readonly property var entry: ({
                "name": "Kirmes in der Nachbarstadt",
                "day": "08-15",
                "weight": 1,
                "yearly": true,
                "kind": "other"
            })

        function openEvery() {
            openAt({
                "only": ["clock", "every"],
                "plugins": {
                    "every": {
                        "settings": {
                            "start": "2027-09-30",
                            "events": [entry, entry]
                        }
                    }
                }
            }, "widgets");
            tap("plugin:every");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("setting:events"));
            arranged();
        }

        // The column of the showing page, and whether a part lies inside it from side to side.
        function column(): Item {
            return page.contentItem.children[0];
        }

        function inside(item: Item): bool {
            const left = item.mapToItem(column(), 0, 0).x;
            return left >= -0.01 && item.width > 0 && left + item.width <= column().width + 0.01;
        }

        // A row with a stepper: the control is inside the row and leaves room for the name.
        function verifyStepperRow(path: string) {
            const row = part(path);
            const stepper = findChild(row, "stepper");
            verify(inside(row), path + " is inside the column");
            const start = stepper.mapToItem(row, 0, 0).x;
            verify(start + stepper.width <= row.width, path + ": the stepper ends inside the row");
            verify(start > row.width / 2, path + ": the name has room in front of number and stepper");
        }

        function test_date_page_fits_the_narrow_column() {
            openEvery();
            verify(sheet.narrow);
            tap("setting:start/row");
            tryCompare(sheet.stack, "depth", 3);
            compare(column().x, Style.settingsSidebarPadding);
            compare(sheet.header.backButton.text, "Alles");
            for (const name of ["day", "month", "year"])
                verifyStepperRow(name);
            compare(part("month").value, "September");
            fuzzyCompare(page.saveButton.width, column().width, 0.01);
            verify(inside(part("clear")));
        }

        function test_list_and_entry_page_fit_the_narrow_column() {
            openEvery();
            const row = part("setting:events/item:1");
            verify(inside(row));
            compare(row.title, "Kirmes in der Nachbarstadt · 15. August · Jedes Jahr");
            tap("setting:events/item:1");
            tryCompare(sheet.stack, "depth", 3);
            tryVerify(() => hasPart("position"));
            arranged();
            compare(column().x, Style.settingsSidebarPadding);
            for (const path of ["setting:day/dayRows/day", "setting:day/dayRows/month", "setting:weight/row", "position"])
                verifyStepperRow(path);
            const field = part("setting:name/field");
            verify(inside(field));
            compare(field.field.text, "Kirmes in der Nachbarstadt");
            mouseClick(field.field, 20, field.field.height / 2);
            tryVerify(() => sheet.keyboard.shown);
            compare(sheet.keyboard.width, sheet.width, "the keyboard spans the width");
            type("!");
            verify(field.field.text.includes("!"));
            const top = field.mapToItem(sheet, 0, 0).y;
            verify(top > 0 && top + field.height < sheet.keyboard.mapToItem(sheet, 0, 0).y, "the field stays in sight above the keyboard");
        }

        function test_widget_page_keeps_search_chips_and_pills_inside_the_column() {
            openAt({
                "only": ["clock", "news", "waste", "abroad"],
                "plugins": {
                    "abroad": {
                        "enabled": false
                    }
                }
            }, "widgets");
            verify(inside(part("widgetSearch")));
            verify(inside(part("chips")));
            for (const id of ["clock", "news", "waste"])
                verify(inside(findChild(placed("plugin:" + id), "pill")), id);
            tap("away/heading");
            verify(inside(findChild(placed("plugin:abroad"), "pill")));
        }
    }
}
