import QtQuick
import Frame
import ".."

// "Land und Region" on a picture that is higher than wide (800 x 1280): the full list with the
// keyboard keeps its hits above the keyboard, and the question about the country fits.
Harness {
    id: harness

    width: 800
    height: 1280

    SettingsTestCase {
        name: "SettingsCountryPortrait"
        harness: harness

        function test_the_full_list_stays_above_the_keyboard() {
            openAt({
                "only": ["clock", "abroad"]
            }, "general");
            verify(sheet.narrow);
            tap("country");
            tryVerify(() => page.phase === "shown");
            tap("otherCountry");
            tryCompare(sheet.stack, "depth", 3);
            tryVerify(() => sheet.keyboard.shown);
            type("fra");
            const row = placed("country:FR");
            verify(row.present);
            const bottom = row.mapToItem(sheet, 0, row.height).y;
            verify(bottom <= sheet.keyboard.y + 1, "the hit stands above the keyboard");
            verify(page.mapToItem(sheet, 0, page.height).y <= sheet.keyboard.y + 1, "the page ends above the keyboard");
        }

        function test_the_question_fits_on_the_screen() {
            stage.settingsOpen = false;
            start({
                "only": ["clock", "abroad"],
                "state": {
                    "context": {
                        "country_ask": true
                    }
                }
            });
            const question = harness.countryQuestion;
            tryVerify(() => question.visible && question.box.opacity === 1);
            const box = question.box.mapToItem(harness, 0, 0, question.box.width, question.box.height);
            verify(box.y >= 0 && box.y + box.height <= harness.height, "the box is on the screen");
            question.answered = true;
        }
    }
}
