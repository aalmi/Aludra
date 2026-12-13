import QtQuick
import Frame
import ".."

// The large view: its buttons, moving between plugins and inside one, pinning, and closing.
Harness {
    id: harness

    FrameTestCase {
        name: "Detail"
        harness: harness

        // Places in screen pixels: middle of the large view, and its buttons at the top right.
        readonly property point middle: Qt.point(430, 300)
        readonly property point closeButton: Qt.point(797, 65)
        readonly property point techButton: Qt.point(498, 65)
        // The next button lies at the bottom of the news and moves up by the room the dock takes.
        readonly property real dockRoom: Style.dockTileSize + 2 * Style.dockPadding + Style.dockOffset
        readonly property point nextButton: Qt.point(688, 731 - dockRoom * harness.pixelScale)

        function init() {
            stage.openedId = "";
            stage.controls.dismiss();
        }

        function open(id: string) {
            stage.open(id);
            tryVerify(() => stage.detail.settled);
            tryCompare(stage.detail, "dockRoom", dockRoom, 3000, "the view makes room for the dock");
        }

        // The middle of `item` in screen pixels.
        function centre(item: Item): point {
            return item.mapToItem(harness, item.width / 2, item.height / 2);
        }

        function tapOn(item: Item) {
            tryVerify(() => stage.controls.shown);
            wait(250);
            const at = centre(item);
            mouseClick(harness, at.x, at.y);
        }

        function swipe(dx: real, dy: real) {
            drag(middle.x, middle.y, dx, dy, 120);
        }

        function newsPosition(): int {
            return stage.catalog.entries.find(entry => entry.id === "news").session.values.position ?? 0;
        }

        function test_each_large_view_with_data_gets_a_dot() {
            start({
                "plugins": {
                    "stocks": {
                        "status": "empty",
                        "data": null
                    }
                }
            });
            compare(stage.detail.openable.map(entry => entry.id), ["clock", "weather", "news", "waste", "sky"]);
        }

        function test_swipe_up_and_down_moves_between_plugins() {
            start({});
            open("weather");
            swipe(0, -120);
            compare(stage.detailId, "stocks");
            swipe(0, 120);
            swipe(0, 120);
            compare(stage.detailId, "clock");
            swipe(0, 120);
            compare(stage.detailId, "sky", "the row of large views is a ring");
        }

        function test_tap_toggles_buttons_and_close_closes() {
            start({});
            open("clock");
            verify(stage.controls.shown);
            mouseClick(harness, middle.x, middle.y);
            verify(!stage.controls.shown);
            mouseClick(harness, closeButton.x, closeButton.y);
            compare(stage.detailId, "clock", "a hidden button does nothing");
            verify(stage.controls.shown, "but the tap brings the buttons back");
            tapWhenShown(closeButton.x, closeButton.y);
            compare(stage.detailId, "");
        }

        function test_using_a_button_keeps_the_buttons() {
            start({});
            open("news");
            wait(Style.timeoutControls - 1500);
            mouseClick(harness, nextButton.x, nextButton.y);
            wait(2500);
            verify(stage.controls.shown, "a touch on a button of the plugin counts as use");
        }

        function test_pin_and_release() {
            start({});
            open("weather");
            tapOn(stage.detail.pinButton);
            tryCompare(stage, "mainId", "weather");
            compare(calls()[0], {
                "path": "/api/v2/settings",
                "body": {
                    "main": "weather"
                }
            });
            compare(stage.detailId, "weather");
            stage.openedId = "";
            compare(stage.detailId, "weather", "a pinned plugin stays without having been opened");
            mouseClick(cell("clock"));
            compare(stage.detailId, "clock", "another plugin can still be opened for a while");
            stage.openedId = "";
            compare(stage.detailId, "weather");
            stage.controls.show();
            tapWhenShown(closeButton.x, closeButton.y);
            tryCompare(stage, "mainId", "");
            compare(stage.detailId, "", "closing also releases the pin");
        }

        function test_news_buttons() {
            start({});
            open("news");
            const before = newsPosition();
            tapWhenShown(nextButton.x, nextButton.y);
            compare(newsPosition(), (before + 1) % 5);
            swipe(150, 0);
            compare(newsPosition(), before, "a swipe to the right goes back");
            mouseClick(harness, techButton.x, techButton.y);
            tryVerify(() => harness.serviceState.plugin("news").settings.category === "tech");
            compare(calls()[0], {
                "path": "/api/v2/plugins/news",
                "body": {
                    "settings": {
                        "category": "tech"
                    }
                }
            });
        }

        function test_settings_button_opens_the_settings_of_the_plugin() {
            start({});
            open("clock");
            tapOn(stage.detail.settingsButton);
            tryVerify(() => stage.covered);
            verify(!stage.detail.visible, "the large view rests behind the settings");
            compare(stage.sheet.section, "widgets");
            tryCompare(stage.sheet.stack, "depth", 2);
            compare(stage.sheet.stack.current.pluginId, "clock", "the page of the plugin, not the list");
            stage.settingsOpen = false;
            tryVerify(() => !stage.sheet.visible);
            compare(stage.detailId, "clock", "and is there again afterwards");
        }

        function test_settings_button_stands_beside_close_whether_pinned_or_not() {
            start({});
            open("weather");
            const before = centre(stage.detail.settingsButton);
            fuzzyCompare(before.x, closeButton.x - harness.px(Style.roundButtonSize + Style.largeViewButtonSpacing), 1);
            stage.actions.setMainPlugin("weather");
            tryCompare(stage, "mainId", "weather");
            tryCompare(stage.detail.pinButton, "text", Texts.pinned);
            compare(centre(stage.detail.settingsButton), before, "the longer pill does not move it");
            compare(stage.detail.settingsButton.Accessible.name, Texts.widgetSettings("Wetter"));
            stage.close();
            tryCompare(stage, "mainId", "");
        }

        function test_plugin_that_loses_its_data_closes() {
            start({});
            open("stocks");
            harness.apply({
                "plugins": {
                    "stocks": {
                        "status": "error",
                        "data": null
                    }
                }
            });
            tryCompare(stage, "detailId", "");
        }
    }
}
