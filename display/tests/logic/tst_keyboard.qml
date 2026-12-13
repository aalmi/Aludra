pragma ComponentBehavior: Bound
import QtQuick
import Frame
import ".."
import "../../qml/app/settings"

// The on-screen keyboard: it comes with a field, has three layers, acts when a finger comes
// down, loses no key when two fingers type at once, repeats backspace, and the field it writes to
// stays in sight.
Harness {
    id: harness

    Component {
        id: tallPage

        SettingsPage {
            readonly property alias row: row

            Item {
                width: 1
                height: 700
            }

            ListGroup {
                width: parent.width

                FieldRow {
                    id: row
                }
            }

            Item {
                width: 1
                height: 300
            }
        }
    }

    SettingsTestCase {
        name: "Keyboard"
        harness: harness

        readonly property var keyboard: sheet?.keyboard ?? null
        readonly property var field: InputFocus.field

        function openPassword() {
            openAt({}, "wifi");
            tap("network:Gastnetz");
            tryVerify(() => keyboard.shown);
            field.revealed = true;
        }

        function test_comes_with_the_field_of_a_page_and_goes_with_the_hide_key() {
            openAt({}, "wifi");
            verify(!keyboard.visible);
            const before = sheet.stack.height;
            tap("network:Gastnetz");
            tryVerify(() => keyboard.visible);
            verify(field.active);
            compare(sheet.stack.height, before - keyboard.height, "everything above it gets lower");
            compare(keyboard.width, sheet.width, "it also lies below the sidebar");
            pressKey("hide");
            verify(!keyboard.visible);
            compare(InputFocus.field, null);
            compare(sheet.stack.height, before);
        }

        function test_tap_on_a_field_brings_it_back() {
            openPassword();
            const target = field;
            pressKey("hide");
            // The page settles first: without the keyboard it has its full height again.
            tryVerify(() => !keyboard.visible);
            arranged();
            mouseClick(target, 20, target.height / 2);
            tryVerify(() => keyboard.visible);
            compare(InputFocus.field, target);
        }

        function test_lower_layer_types_every_key() {
            openPassword();
            const signs = "1234567890qwertzuiopüasdfghjklöäyxcvbnmß";
            for (const sign of Array.from(signs))
                pressKey(sign);
            compare(field.text, signs);
        }

        function test_capitals_hold_for_one_character() {
            openPassword();
            pressKey("shift");
            compare(keyboard.layerName, "upper");
            pressKey("Ä");
            compare(keyboard.layerName, "lower");
            pressKey("b");
            compare(field.text, "Äb");
            pressKey("shift");
            pressKey("shift");
            compare(keyboard.layerName, "lower", "a second tap takes the capitals back");
        }

        function test_upper_and_symbol_layers_type_every_key() {
            openPassword();
            for (const sign of Array.from("QWERTZUIOPÜASDFGHJKLÖÄYXCVBNM")) {
                pressKey("shift");
                pressKey(sign);
            }
            compare(field.text, "QWERTZUIOPÜASDFGHJKLÖÄYXCVBNM");
            field.clear();
            pressKey("layer");
            compare(keyboard.layerName, "symbols");
            const signs = "!\"§$%&/()=?+*#-_.,:;@€<>[]{}|\\~^'`°µ";
            for (const sign of Array.from(signs))
                pressKey(sign);
            compare(field.text, signs);
            compare(keyboard.layerName, "symbols", "the symbols stay until the layer key");
            pressKey("layer");
            compare(keyboard.layerName, "lower");
        }

        function test_space_and_backspace() {
            openPassword();
            type("ab c");
            compare(field.text, "ab c");
            pressKey("backspace");
            pressKey("backspace");
            compare(field.text, "ab");
            pressKey("backspace");
            pressKey("backspace");
            pressKey("backspace");
            compare(field.text, "");
        }

        // A text that came with the page (a stored value) may hold an emoji: two code units.
        function test_backspace_takes_an_emoji_as_a_whole() {
            openPassword();
            field.text = "a\uD83D\uDE00";
            compare(field.cursorPosition, 3);
            pressKey("backspace");
            compare(field.text, "a");
        }

        // A language with rows of its own: they are lists, not maps made of the German ones
        // (Texts.merged), and the keyboard is built from them without a warning.
        function test_another_language_types_with_its_own_rows() {
            failOnWarning(/KeyboardLayout/);
            openAt({
                "state": {
                    "context": {
                        "language": "en"
                    }
                }
            }, "wifi");
            verify(Array.isArray(Texts.keyboardRows.lower), "the rows are a list");
            tap("network:Gastnetz");
            tryVerify(() => keyboard.shown);
            field.revealed = true;
            compare(keyboard.keys.find(key => key.text === "y").row, 1, "y lies in the top row of letters");
            type("zy");
            compare(field.text, "zy");
        }

        // The middle of a sign in the row of variants that is shown.
        function variantCentre(sign: string): point {
            const row = keyboard.variants;
            const place = row.signs.indexOf(sign);
            verify(place >= 0, "the row has " + sign);
            return Qt.point(row.x + Style.keyVariantsPadding + (place + 0.5) * row.cell, row.y + row.height / 2);
        }

        function holdForVariants(sign: string): point {
            const centre = keyCentre(sign);
            mousePress(keyboard, centre.x, centre.y);
            compare(field.text.slice(-1), sign, "the key types when the finger comes down");
            verify(keyboard.variants === null, "the variants wait for the long press");
            tryVerify(() => keyboard.variants !== null, Style.keyVariantsDelay + 2000);
            return centre;
        }

        function test_long_press_shows_variants_and_sliding_chooses_one() {
            openPassword();
            holdForVariants("e");
            compare(keyboard.variants.signs.join(""), "eéèêë");
            compare(keyboard.chosen, 0, "the key's own sign first");
            verify(keyboard.variants.y + keyboard.variants.height < keyboard.keys.find(key => key.text === "e").y, "the row stands above the key");
            const target = variantCentre("é");
            mouseMove(keyboard, target.x, target.y, -1, Qt.LeftButton);
            compare(keyboard.chosen, 1);
            mouseRelease(keyboard, target.x, target.y);
            compare(field.text, "é", "the variant takes the place of the e");
            verify(keyboard.variants === null);
        }

        function test_releasing_far_from_the_variants_types_nothing() {
            openPassword();
            type("a");
            const centre = holdForVariants("e");
            const away = keyboard.variants.y - 3 * Style.keyVariantsSlack;
            mouseMove(keyboard, centre.x, away, -1, Qt.LeftButton);
            compare(keyboard.chosen, -1);
            mouseRelease(keyboard, centre.x, away);
            compare(field.text, "a", "the e typed when the finger came down is gone again");
            verify(keyboard.variants === null);
        }

        function test_releasing_on_the_key_keeps_its_sign() {
            openPassword();
            const centre = holdForVariants("e");
            mouseRelease(keyboard, centre.x, centre.y);
            compare(field.text, "e");
        }

        function test_short_tap_types_at_once_and_shows_no_variants() {
            openPassword();
            const centre = keyCentre("e");
            mousePress(keyboard, centre.x, centre.y);
            compare(field.text, "e", "before the finger lifts");
            mouseRelease(keyboard, centre.x, centre.y);
            wait(Style.keyVariantsDelay + 200);
            verify(keyboard.variants === null);
            compare(field.text, "e");
        }

        function test_a_capital_offers_capital_variants() {
            openPassword();
            pressKey("shift");
            holdForVariants("E");
            compare(keyboard.variants.signs.join(""), "EÉÈÊË");
            const target = variantCentre("É");
            mouseMove(keyboard, target.x, target.y, -1, Qt.LeftButton);
            mouseRelease(keyboard, target.x, target.y);
            compare(field.text, "É");
            compare(keyboard.layerName, "lower", "capitals still hold for one sign");
        }

        // Arabic writes from right to left: the own sign stands over the key at the right end of
        // the row, the variants follow it to the left.
        function test_arabic_variants_run_to_the_left() {
            openAt({
                "state": {
                    "context": {
                        "language": "ar"
                    }
                }
            }, "wifi");
            tap("network:Gastnetz");
            tryVerify(() => keyboard.shown);
            field.revealed = true;
            const key = keyboard.keys.find(entry => entry.text === "ا");
            holdForVariants("ا");
            const row = keyboard.variants;
            compare(row.signs[row.signs.length - 1], "ا");
            compare(keyboard.chosen, row.signs.length - 1);
            verify(row.x < key.x, "the row reaches to the left of the key");
            const target = variantCentre("إ");
            mouseMove(keyboard, target.x, target.y, -1, Qt.LeftButton);
            mouseRelease(keyboard, target.x, target.y);
            compare(field.text, "إ");
        }

        function test_key_acts_when_the_finger_comes_down() {
            openPassword();
            const centre = keyCentre("g");
            mousePress(keyboard, centre.x, centre.y);
            compare(field.text, "g", "before the finger lifts");
            verify(keyboard.heldIds.length === 1, "and the key shows that it is pressed");
            mouseRelease(keyboard, centre.x, centre.y);
            compare(keyboard.heldIds.length, 0);
            compare(field.text, "g");
        }

        function test_two_fingers_at_once_lose_no_key() {
            openPassword();
            const touch = touchEvent(keyboard);
            const first = keyCentre("a");
            const second = keyCentre("l");
            const third = keyCentre("s");
            touch.press(1, keyboard, first.x, first.y).commit();
            touch.press(2, keyboard, second.x, second.y).commit();
            compare(field.text, "al", "the second finger types while the first is still down");
            compare(keyboard.heldIds.length, 2);
            touch.release(1, keyboard, first.x, first.y).commit();
            touch.press(3, keyboard, third.x, third.y).commit();
            touch.release(2, keyboard, second.x, second.y).commit();
            touch.release(3, keyboard, third.x, third.y).commit();
            compare(field.text, "als");
            compare(keyboard.heldIds.length, 0);
        }

        function test_quick_typing_keeps_every_key_in_order() {
            openPassword();
            const text = "dasistschnellgetippt";
            const touch = touchEvent(keyboard);
            Array.from(text).forEach((sign, index) => {
                const centre = keyCentre(sign);
                touch.press(index % 2, keyboard, centre.x, centre.y).commit();
                touch.release(index % 2, keyboard, centre.x, centre.y).commit();
            });
            compare(field.text, text);
        }

        function test_touch_between_two_keys_still_types() {
            openPassword();
            const left = keyboard.keys.find(key => key.text === "f");
            mouseClick(keyboard, left.x + left.width + 1, left.y + left.height + 2);
            compare(field.text.length, 1, "the gap belongs to the nearest key");
        }

        function test_holding_backspace_keeps_deleting() {
            openPassword();
            type("abcdefghij");
            const centre = keyCentre("backspace");
            const pressed = Date.now();
            mousePress(keyboard, centre.x, centre.y);
            compare(field.text, "abcdefghi");
            wait(Style.holdRepeatDelay - 150);
            const text = field.text;
            // A wait ends late on a busy machine: only a look in time says something about the delay.
            if (Date.now() - pressed < Style.holdRepeatDelay)
                compare(text, "abcdefghi", "nothing more before the delay is over");
            tryVerify(() => field.text.length <= 5, 2000);
            mouseRelease(keyboard, centre.x, centre.y);
            const left = field.text;
            wait(300);
            compare(field.text, left, "it stops when the finger lifts");
        }

        function test_blue_key_names_the_action_and_carries_it_out() {
            openPassword();
            compare(field.actionLabel, "Verbinden");
            type("geheim-12");
            pressKey("action");
            verify(!keyboard.visible, "the keyboard goes away");
            compare(posted("/api/v2/wifi"), {
                "ssid": "Gastnetz",
                "password": "geheim-12"
            });
        }

        function test_password_is_hidden_until_asked_for() {
            openAt({}, "wifi");
            tap("network:Gastnetz");
            tryVerify(() => keyboard.shown);
            verify(field.secret && !field.revealed);
            type("ab");
            const input = findChild(field, "input");
            compare(input.echoMode, TextInput.Password);
            tryCompare(input, "displayText", "••", Style.passwordMaskDelay + 1000);
            mouseClick(field.reveal);
            verify(field.revealed);
            compare(input.displayText, "ab");
            mouseClick(field.reveal);
            verify(!field.revealed);
        }

        function test_field_is_scrolled_into_sight_and_stays_there() {
            openAt({}, "photos");
            const holder = createTemporaryQmlObject("import QtQuick; Item { width: 500; height: 400 }", harness);
            const page = createTemporaryObject(tallPage, holder, {
                "host": sheet.host
            });
            arranged();
            compare(page.contentY, 0);
            const inSight = () => {
                const top = page.row.field.mapToItem(page, 0, 0).y;
                return top >= 0 && top + page.row.field.height <= page.height;
            };
            verify(!inSight(), "field at " + page.row.field.mapToItem(page, 0, 0).y + " of " + page.height);
            page.row.field.activate();
            tryVerify(inSight);
            holder.height = 220;
            tryVerify(inSight, 2000, "also when the keyboard takes room away");
            InputFocus.field = null;
        }

        function test_keys_fill_the_width_as_the_design_says() {
            openPassword();
            const keys = keyboard.keys;
            const digit = keys.find(key => key.text === "1");
            compare(digit.width, Style.keyMaxWidth);
            compare(digit.height, Style.keyHeight);
            const shift = keys.find(key => key.kind === "shift");
            fuzzyCompare(shift.width, Style.keyWideMaxWidth, 0.01);
            const space = keys.find(key => key.kind === "space");
            const action = keys.find(key => key.kind === "action");
            fuzzyCompare(space.width / action.width, Style.keyShareSpace / Style.keyShareAction, 0.01);
            fuzzyCompare(action.x + action.width, keyboard.width - Style.keyboardPaddingSide, 0.01);
            compare(keyboard.height, 260);
        }
    }
}
