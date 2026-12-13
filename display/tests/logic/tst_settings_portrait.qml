import QtQuick
import Frame
import ".."

// The settings on a picture that is higher than wide (800 x 1280): one column, first the list of
// the sections, then a section. The keyboard spans the width. The sheet decides this from its own
// shape.
Harness {
    id: harness

    width: 800
    height: 1280

    SettingsTestCase {
        name: "SettingsPortrait"
        harness: harness

        function row(name: string): var {
            return findChild(sheet.sections, "section:" + name);
        }

        function test_the_settings_symbol_of_a_large_view_opens_its_page() {
            start({});
            stage.settingsOpen = false;
            tryVerify(() => stage.sheet === null || !stage.sheet.visible);
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            stage.openPluginSettings("weather");
            tryVerify(() => stage.covered);
            verify(sheet.narrow);
            compare(sheet.section, "widgets", "the section is chosen although the sheet starts at the list");
            tryCompare(sheet.stack, "depth", 2);
            compare(sheet.stack.current.pluginId, "weather");
            stage.settingsOpen = false;
            tryVerify(() => !sheet.visible);
        }

        function test_opens_with_the_list_of_the_sections() {
            openAt({}, "");
            verify(sheet.narrow);
            compare(sheet.section, "");
            verify(sheet.sections.visible);
            compare(sheet.sections.width, sheet.width);
            verify(!sheet.header.visible, "no section, no header of a section");
            verify(sheet.sections.doneButton.visible);
            for (const name of ["photos", "slideshow", "display", "widgets", "wifi", "general"]) {
                verify(row(name).chevron, name + " has an arrow");
                verify(!row(name).selected, name + " is not marked");
            }
            compare(row("wifi").value, "Lakeview");
        }

        function test_done_on_the_list_closes() {
            openAt({}, "");
            mouseClick(sheet.sections.doneButton);
            tryVerify(() => !sheet.visible);
            verify(!stage.settingsOpen);
        }

        function test_into_a_section_and_back_to_the_list() {
            openAt({}, "");
            mouseClick(row("slideshow"));
            tryCompare(sheet, "section", "slideshow");
            verify(!sheet.sections.visible);
            verify(sheet.header.visible);
            compare(sheet.header.label.text, "Diashow");
            verify(sheet.header.backButton.visible, "every page leads back in the narrow layout");
            compare(sheet.header.backButton.text, "Einstellungen");
            compare(sheet.stack.width, sheet.width);
            arranged();
            tap("shuffle");
            tryVerify(() => harness.serviceState.slideshow.shuffle === true);
            mouseClick(sheet.header.backButton);
            compare(sheet.section, "");
            verify(sheet.sections.visible);
            compare(sheet.stack.depth, 0);
        }

        // "Back" and at once a section, a section and at once "back": the part whose movement was
        // cut short must not stay shifted and half transparent.
        function test_a_movement_cut_short_leaves_nothing_half_way() {
            openAt({}, "");
            sheet.choose("slideshow");
            // Cut short right away: a movement lasts as long on a busy machine as on an idle
            // one, so after a wait of any length it may be over already.
            verify(sheet.detail.opacity < 1, "the section is moving in");
            verify(sheet.detailOffset !== 0, "the section is moving in");
            sheet.back();
            compare(sheet.detail.opacity, 1);
            compare(sheet.detailOffset, 0);
            verify(sheet.sections.opacity < 1, "the list is moving in");
            verify(sheet.listOffset !== 0, "the list is moving in");
            sheet.choose("display");
            compare(sheet.sections.opacity, 1);
            compare(sheet.listOffset, 0);
            // Fading and shifting end in the same step or one apart.
            tryCompare(sheet.detail, "opacity", 1);
            tryCompare(sheet, "detailOffset", 0);
        }

        function test_pages_below_a_section_name_the_page_before() {
            openAt({}, "widgets");
            tap("mainArea");
            tryCompare(sheet.stack, "depth", 2);
            compare(sheet.header.backButton.text, "Widgets");
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            compare(sheet.section, "widgets");
            compare(sheet.header.backButton.text, "Einstellungen");
        }

        function test_content_uses_the_narrow_margins() {
            openAt({}, "photos");
            const column = page.contentItem.children[0];
            compare(column.x, Style.settingsSidebarPadding);
            fuzzyCompare(column.width, sheet.width - 2 * Style.settingsSidebarPadding, 0.01);
        }

        function test_keyboard_spans_the_width_and_types() {
            openAt({}, "wifi");
            tryVerify(() => hasPart("network:Gastnetz"));
            tap("network:Gastnetz");
            tryVerify(() => sheet.keyboard.shown);
            const keyboard = sheet.keyboard;
            compare(keyboard.width, sheet.width);
            compare(keyboard.height, 260);
            const keys = keyboard.keys;
            const widest = Math.max(...keys.filter(key => key.kind === "character").map(key => key.width));
            verify(widest < Style.keyMaxWidth, "the keys share the width: " + widest);
            const last = keys.find(key => key.text === "ü");
            fuzzyCompare(last.x + last.width, keyboard.width - Style.keyboardPaddingSide, 0.01);
            type("Sommer 26!");
            compare(InputFocus.field.text, "Sommer 26!");
            compare(sheet.stack.height, sheet.height - Style.settingsHeaderHeight - keyboard.height);
        }

        function test_small_title_shows_once_the_list_is_scrolled() {
            openAt({}, "");
            const title = findChild(sheet.sections, "smallTitle");
            compare(title.opacity, 0);
            sheet.sections.list.contentY = Style.settingsTitleRevealScroll + 1;
            tryCompare(title, "opacity", 1);
            sheet.sections.list.contentY = 0;
            tryCompare(title, "opacity", 0);
        }

        function test_turning_to_landscape_shows_a_section() {
            openAt({}, "");
            harness.width = 1280;
            harness.height = 800;
            tryVerify(() => !sheet.narrow);
            verify(sheet.section !== "", "the wide layout always shows a section");
            verify(sheet.sections.visible && sheet.header.visible);
            compare(sheet.sections.width, Style.settingsSidebarWidth);
            harness.width = 800;
            harness.height = 1280;
            tryVerify(() => sheet.narrow);
        }

        function test_rows_of_the_list_are_as_high_as_the_reference_pictures_show() {
            openAt({}, "");
            compare(row("photos").height, 46);
        }

        function test_side_of_the_bar_is_not_available_below_the_photo() {
            openAt({}, "widgets");
            const side = part("barSideRow");
            verify(!side.enabled);
            compare(side.opacity, Style.opacityDisabled);
            tap("barSide");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls, [], "a tap on it changes nothing");
            verify(part("mainArea").enabled, "the other rows of the group are available");
            // Turned to landscape the row is available again.
            harness.width = 1280;
            harness.height = 800;
            tryVerify(() => !sheet.narrow);
            verify(part("barSideRow").enabled);
            harness.width = 800;
            harness.height = 1280;
            tryVerify(() => sheet.narrow);
        }
    }
}
