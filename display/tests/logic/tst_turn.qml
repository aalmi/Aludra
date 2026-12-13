import QtQuick
import Frame
import ".."
import "../../qml/app"

// A new turn of the screen while the display runs, on a screen built in upright like the
// tablet's (800 x 1280): the picture changes its shape unseen, nothing that was open or chosen is
// lost, and touch lands where the picture shows things, in all four turns.
Harness {
    id: harness

    // What was wrong in a frame that reached the screen while the picture was to be seen.
    property list<string> frameFaults: []
    // How visible the picture was at each moment its turn changed.
    property list<real> opacityAtTurn: []
    readonly property Item picture: surface.scene.parent

    function noteFrame() {
        if (picture.opacity === 0 || !serviceState.known)
            return;
        const upright = surface.shownTurn === 0 || surface.shownTurn === 180;
        if (Device.portrait !== upright || (stage.height > stage.width) !== upright)
            frameFaults.push("turn " + surface.shownTurn + " shown with the wrong shape");
        if (stage.bar.row !== upright || Math.abs(stage.bar.width - (upright ? stage.width : Style.arrangement.barSize)) > 0.01)
            frameFaults.push("turn " + surface.shownTurn + " shown with the bar of the other shape");
        const stack = stage.bar.stack.mapToItem(stage.bar, 0, 0, stage.bar.stack.width, stage.bar.stack.height);
        if (stack.x < 0 || stack.y < 0 || stack.x + stack.width > stage.bar.width + 0.01 || stack.y + stack.height > stage.bar.height + 0.01)
            frameFaults.push("turn " + surface.shownTurn + " shown before the bar was measured out");
    }

    width: 800
    height: 1280

    Connections {
        target: harness.Window.window

        function onFrameSwapped() {
            harness.noteFrame();
        }
    }

    Connections {
        target: harness.surface

        function onShownTurnChanged() {
            harness.opacityAtTurn.push(harness.picture.opacity);
        }
    }

    Surface {
        id: bare

        width: 80
        height: 128
        pixelScale: 2
    }

    FrameTestCase {
        name: "Turn"
        harness: harness

        function init() {
            start({});
            tryVerify(() => harness.surface.shownTurn === 0 && !harness.surface.changing, 10000);
            stage.openedId = "";
            stage.settingsOpen = false;
            InputFocus.field = null;
            stage.controls.dismiss();
            stage.slideshow.paused = false;
            stage.slideshow.index = 0;
            tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0);
            tryVerify(() => stage.bar.stack.shownIds.length === 4);
            arranged();
            harness.frameFaults = [];
            harness.opacityAtTurn = [];
            tryVerify(() => harness.serviceState.eventsConnected);
        }

        function cleanup() {
            harness.powerDialog.phase = "";
        }

        // Asks the service for another turn, as the settings do, and waits until it is showing.
        function turnTo(turn: int) {
            harness.actions.post("/api/v2/settings", {
                "rotation": turn
            });
            tryVerify(() => harness.surface.shownTurn === turn && !harness.surface.changing, 10000);
        }

        // Where a place of the stage (layout points) lies on the screen (pixels) in a turn.
        function onScreen(turn: int, x: real, y: real): point {
            const sideways = turn === 90 || turn === 270;
            const dx = harness.px(x) - (sideways ? harness.height : harness.width) / 2;
            const dy = harness.px(y) - (sideways ? harness.width : harness.height) / 2;
            const turned = [Qt.point(dx, dy), Qt.point(dy, -dx), Qt.point(-dx, -dy), Qt.point(-dy, dx)][turn / 90];
            return Qt.point(harness.width / 2 + turned.x, harness.height / 2 + turned.y);
        }

        function middleOnStage(item: Item): point {
            return item.mapToItem(stage, item.width / 2, item.height / 2);
        }

        function test_every_turn_gives_the_picture_its_shape() {
            for (const turn of [90, 180, 270, 0]) {
                turnTo(turn);
                const upright = turn % 180 === 0;
                compare(Device.portrait, upright);
                fuzzyCompare(stage.width, (upright ? 800 : 1280) / harness.pixelScale, 0.01);
                fuzzyCompare(stage.height, (upright ? 1280 : 800) / harness.pixelScale, 0.01);
                compare(harness.surface.scene.parent.rotation, -turn);
                compare(stage.bar.row, upright);
            }
        }

        function test_what_is_open_and_chosen_survives_every_turn() {
            const stack = stage.bar.stack;
            stack.bring("waste", 1, 0);
            stage.slideshow.index = 2;
            harness.actions.pinPhoto(stage.slideshow.current.id);
            tryVerify(() => stage.slideshow.pinned);
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            const card = stack.cardOf("waste");
            const clock = cell("clock");
            for (const turn of [90, 180, 270, 0]) {
                turnTo(turn);
                compare(stage.detailId, "weather", "the large view stays open");
                verify(stage.detail.settled);
                compare(stack.frontId, "waste", "the stack stays where it was");
                compare(stack.cardOf("waste"), card, "the cards are the same, not new ones");
                compare(cell("clock"), clock);
                verify(stage.slideshow.pinned, "the photo stays pinned");
                compare(stage.slideshow.index, 2);
            }
        }

        function test_no_frame_shows_a_picture_between_two_shapes() {
            for (const turn of [90, 180, 270, 0])
                turnTo(turn);
            compare(harness.opacityAtTurn, [0, 0, 0, 0], "the picture is turned while it is black");
            compare(harness.frameFaults, []);
            compare(harness.picture.opacity, 1);
        }

        function test_touch_lands_where_the_picture_shows_things() {
            for (const turn of [0, 90, 180, 270]) {
                turnTo(turn);
                arranged();
                const card = middleOnStage(cell("weather"));
                const at = onScreen(turn, card.x, card.y);
                mouseClick(harness, at.x, at.y);
                compare(stage.detailId, "weather", "turn " + turn + ": a tap on the weather card opens it");
                stage.openedId = "";
                tryVerify(() => stage.photos.visible && stage.photos.front.ready && stage.photos.pending < 0);
            }
        }

        function test_swipe_follows_the_turn_of_the_picture() {
            for (const turn of [0, 90, 180, 270]) {
                turnTo(turn);
                stage.slideshow.index = 0;
                tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0);
                const photo = middleOnStage(stage.photos);
                const from = onScreen(turn, photo.x, photo.y);
                const to = onScreen(turn, photo.x - 110, photo.y);
                drag(from.x, from.y, to.x - from.x, to.y - from.y, 120);
                compare(stage.slideshow.index, 1, "turn " + turn + ": a swipe to the left of the picture brings the next photo");
            }
        }

        // More than half a page, so that the page turns however slowly the test machine moves.
        function test_pages_follow_the_finger_in_every_turn() {
            stage.open("news");
            tryVerify(() => stage.detail.settled);
            const track = stage.detail.pageTrack;
            tryVerify(() => track.count > 1);
            for (const turn of [0, 90, 180, 270]) {
                turnTo(turn);
                const before = track.page;
                const middle = middleOnStage(stage.detail);
                const way = stage.detail.width * 0.6;
                const from = onScreen(turn, middle.x + way / 2, middle.y);
                const to = onScreen(turn, middle.x - way / 2, middle.y);
                mousePress(harness, from.x, from.y);
                for (let i = 1; i <= 10; i++)
                    mouseMove(harness, from.x + (to.x - from.x) * i / 10, from.y + (to.y - from.y) * i / 10, 20);
                fuzzyCompare(track.offset, 0.6, 0.002, "turn " + turn + ": the page follows the finger to the left of the picture");
                mouseRelease(harness, to.x, to.y, Qt.LeftButton, Qt.NoModifier, 20);
                compare(track.page, before + 1, "turn " + turn + ": a swipe to the left of the picture turns to the next page");
                tryCompare(track, "offset", 0);
            }
        }

        function test_question_about_switching_off_stands_upright_in_every_turn() {
            const dialog = harness.powerDialog;
            for (const turn of [0, 90, 180, 270]) {
                turnTo(turn);
                harness.holdPowerButton();
                tryVerify(() => dialog.visible, 2000, "turn " + turn);
                tryCompare(dialog.box, "scale", 1);
                const centre = dialog.box.mapToItem(harness, dialog.box.width / 2, dialog.box.height / 2);
                fuzzyCompare(centre.x, harness.width / 2, 1);
                fuzzyCompare(centre.y, harness.height / 2, 1);
                // The confirmation stands right of "Abbrechen" as the picture is turned.
                const cancel = middleOnStage(dialog.cancelButton);
                const confirm = middleOnStage(dialog.confirmButton);
                verify(confirm.x > cancel.x && Math.abs(confirm.y - cancel.y) < 0.01);
                const at = onScreen(turn, cancel.x, cancel.y);
                mouseClick(harness, at.x, at.y);
                compare(dialog.phase, "", "turn " + turn + ": a tap where \"Abbrechen\" shows cancels");
            }
        }

        function test_question_stands_above_the_night_rest_in_a_turned_picture() {
            const dialog = harness.powerDialog;
            turnTo(90);
            harness.actions.post("/api/v2/device", {
                "action": "sleep"
            });
            tryVerify(() => harness.night.covering);
            // The event alone, as when it arrives before the state in which the screen is on.
            harness.serviceState.powerButtonPressed();
            tryVerify(() => dialog.visible, 2000);
            const confirm = middleOnStage(dialog.confirmButton);
            const at = onScreen(90, confirm.x, confirm.y);
            mouseClick(harness, at.x, at.y);
            compare(dialog.phase, "leaving", "the question takes the tap, not the night rest under it");
            verify(harness.night.covering);
            verify(dialog.visible, "what happens is said above the night rest");
        }

        function test_holding_the_power_button_while_the_picture_turns_is_not_lost() {
            const dialog = harness.powerDialog;
            harness.actions.post("/api/v2/settings", {
                "rotation": 90
            });
            tryVerify(() => harness.surface.changing);
            harness.holdPowerButton();
            tryCompare(dialog, "phase", "asking", 2000);
            tryVerify(() => !harness.surface.changing, 10000);
            compare(dialog.phase, "asking", "the question stands when the picture is back");
            verify(dialog.visible);
            compare(harness.picture.opacity, 1);
            const confirm = middleOnStage(dialog.confirmButton);
            const at = onScreen(90, confirm.x, confirm.y);
            mouseClick(harness, at.x, at.y);
            compare(dialog.phase, "leaving");
        }

        // Taps a part of the showing page of the settings by its object name.
        function tapPart(name: string) {
            const page = stage.sheet.stack.current;
            tryVerify(() => findChild(page, name) !== null, 5000, "part " + name);
            mouseClick(findChild(page, name));
            tryVerify(() => stage.sheet.stack.settled, 5000, "the page has moved in");
            arranged();
        }

        function test_open_settings_stay_on_their_page_and_change_between_narrow_and_wide() {
            stage.openSettings();
            tryVerify(() => stage.sheet !== null && stage.covered);
            const sheet = stage.sheet;
            verify(sheet.narrow);
            sheet.choose("widgets");
            tryVerify(() => sheet.stack.settled, 5000, "the page has moved in");
            arranged();
            tapPart("plugin:weather");
            tapPart("framePlace");
            tryVerify(() => sheet.keyboard.shown);
            const page = sheet.stack.current;
            compare(sheet.stack.depth, 3);
            for (const turn of [90, 180, 270, 0]) {
                turnTo(turn);
                const upright = turn % 180 === 0;
                verify(stage.settingsOpen && sheet.visible && stage.covered, "turn " + turn + ": the settings stay open");
                compare(sheet.narrow, upright);
                compare(sheet.width, stage.width);
                compare(sheet.height, stage.height);
                compare(sheet.section, "widgets");
                compare(sheet.stack.depth, 3);
                compare(sheet.stack.current, page, "turn " + turn + ": the same page, not a new one");
                compare(sheet.sections.visible, !upright, "the list of the sections stands beside the page only in the wide layout");
                verify(sheet.keyboard.shown, "turn " + turn + ": the keyboard stays");
                compare(sheet.keyboard.width, sheet.width);
                fuzzyCompare(sheet.keyboard.y + sheet.keyboard.height, sheet.height, 0.01);
                fuzzyCompare(page.mapToItem(sheet, 0, page.height).y, sheet.keyboard.y, 0.01);
                // A key is hit where the turned picture shows it.
                const key = sheet.keyboard.keys.find(entry => entry.text === "k");
                const centre = sheet.keyboard.mapToItem(stage, key.x + key.width / 2, key.y + key.height / 2);
                const at = onScreen(turn, centre.x, centre.y);
                const before = InputFocus.field.text;
                mouseClick(harness, at.x, at.y);
                compare(InputFocus.field.text, before + "k", "turn " + turn + ": the key under the finger types");
            }
            compare(harness.frameFaults, []);
        }

        function test_list_of_the_sections_becomes_a_section_in_the_wide_layout() {
            stage.openSettings();
            tryVerify(() => stage.sheet !== null && stage.covered);
            const sheet = stage.sheet;
            compare(sheet.section, "", "narrow: the settings open with the list");
            turnTo(90);
            verify(!sheet.narrow);
            verify(sheet.section !== "", "wide: a section is always showing");
            verify(sheet.sections.visible);
        }

        function test_picture_takes_no_touch_while_it_turns() {
            harness.actions.post("/api/v2/settings", {
                "rotation": 90
            });
            tryVerify(() => harness.surface.changing);
            mouseClick(harness, 400, 400);
            verify(!stage.controls.shown);
            tryVerify(() => !harness.surface.changing, 10000);
            turnTo(0);
        }

        function test_turn_before_anything_is_to_be_seen_applies_at_once() {
            bare.live = false;
            bare.turn = 90;
            compare(bare.shownTurn, 90);
            verify(!bare.changing);
            compare(bare.scene.width, 64);
            compare(bare.scene.height, 40);
            bare.turn = 45;
            compare(bare.shownTurn, 0, "a value that is no turn counts as none");
        }

        function test_turn_waits_for_the_picture_but_not_for_ever() {
            bare.live = true;
            bare.ready = false;
            bare.turn = 180;
            tryCompare(bare, "shownTurn", 180);
            wait(Style.delayTurnSettle + 200);
            verify(bare.changing, "black until the picture is ready");
            bare.ready = true;
            tryCompare(bare, "changing", false);
            bare.ready = false;
            bare.turn = 270;
            tryCompare(bare, "changing", false, Style.durationShort + Style.timeoutTurn + Style.durationCalm + 1000);
            compare(bare.shownTurn, 270);
        }

        function test_quick_changes_end_at_the_last_turn() {
            bare.live = true;
            bare.ready = true;
            bare.turn = 90;
            bare.turn = 180;
            wait(Style.durationShort + 50);
            bare.turn = 0;
            tryCompare(bare, "changing", false);
            compare(bare.shownTurn, 0);
            compare(bare.scene.parent.opacity, 1);
        }
    }
}
