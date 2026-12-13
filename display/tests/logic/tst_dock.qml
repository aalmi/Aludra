import QtQuick
import Frame
import ".."

// The dock: after a tap a symbol for every widget with a large view in the order of the settings,
// the one shown large marked, a tap on a symbol shows its widget, and the settings symbol at the
// end opens the settings, also when no widget is on.
Harness {
    id: harness

    FrameTestCase {
        name: "Dock"
        harness: harness

        readonly property var dock: stage.dock

        function init() {
            stage.settingsOpen = false;
            stage.openedId = "";
            stage.controls.dismiss();
        }

        function symbol(id: string): var {
            return findChild(dock, "dock:" + id);
        }

        function box(item: Item): rect {
            return item.mapToItem(stage, 0, 0, item.width, item.height);
        }

        // The widgets of the dock from left to right, and the settings symbol as "settings".
        function order(): list<string> {
            const symbols = dock.widgets.children.filter(child => child.visible && child.objectName.startsWith("dock:"));
            symbols.sort((a, b) => a.x - b.x);
            return symbols.map(child => child.objectName.slice("dock:".length)).concat(["settings"]);
        }

        function showDock() {
            stage.controls.show();
            tryCompare(dock, "opacity", 1);
        }

        function tapSymbol(id: string) {
            const item = symbol(id);
            const at = item.mapToItem(harness, item.width / 2, item.height / 2);
            mouseClick(harness, at.x, at.y);
        }

        function test_a_tap_on_the_photo_shows_the_dock_below_the_control_bar() {
            start({});
            tryVerify(() => !dock.visible, 1000, "the dock is only there after a tap");
            mouseClick(stage.photos);
            verify(stage.controls.shown);
            tryCompare(dock, "opacity", 1);
            compare(order(), ["clock", "weather", "stocks", "news", "waste", "sky", "settings"]);
            const photos = box(stage.photos);
            const place = box(dock);
            fuzzyCompare(place.x + place.width / 2, photos.x + photos.width / 2, 0.5);
            fuzzyCompare(place.y + place.height, photos.y + photos.height - Style.dockOffset, 0.5);
            const bar = box(stage.controlBar);
            verify(bar.y + bar.height <= place.y, "the control bar stands above the dock");
            verify(symbol("clock").width >= Style.minimumHitSize && symbol("clock").height >= Style.minimumHitSize);
            compare(symbol("clock").Accessible.name, Texts.showWidget("Uhr"));
            compare(symbol("settings").Accessible.name, Texts.settings);
            tryCompare(dock, "opacity", 0, Style.timeoutControls + 2000, "and goes away by itself");
        }

        function test_a_symbol_shows_its_widget_and_marks_it() {
            start({});
            showDock();
            for (const id of order())
                verify(!findChild(symbol(id), "mark").visible, "over the photos nothing is marked");
            tapSymbol("news");
            compare(stage.detailId, "news");
            verify(stage.controls.shown, "the dock stays for the next choice");
            verify(findChild(symbol("news"), "mark").visible);
            verify(!findChild(symbol("clock"), "mark").visible);
            tapSymbol("weather");
            compare(stage.detailId, "weather");
            verify(!findChild(symbol("news"), "mark").visible);
            // Over a large view the dock stands as low as over the photos, and the view makes room.
            tryVerify(() => stage.detail.settled);
            const view = box(stage.detail);
            tryVerify(() => Math.abs(box(dock).y + dock.height - (view.y + view.height - Style.dockOffset)) < 0.5, 3000, "dock bottom " + (box(dock).y + dock.height) + ", view bottom " + (view.y + view.height));
            tryVerify(() => box(stage.detail.slot).y + box(stage.detail.slot).height <= box(dock).y + 0.5, 3000, "the content of the view ends above the dock");
        }

        function test_the_view_gets_its_room_back_when_the_dock_goes() {
            start({});
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            stage.controls.dismiss();
            tryCompare(stage.detail, "dockRoom", 0, 3000);
            const view = box(stage.detail);
            const slot = box(stage.detail.slot);
            fuzzyCompare(slot.y + slot.height, view.y + view.height, 0.5);
        }

        function test_the_swipe_between_widgets_stays() {
            start({});
            stage.open("weather");
            tryVerify(() => stage.detail.settled);
            drag(430, 300, 0, -120, 120);
            compare(stage.detailId, "stocks");
            verify(findChild(symbol("stocks"), "mark").visible);
        }

        function test_the_settings_symbol_opens_the_settings() {
            start({});
            showDock();
            tapSymbol("settings");
            tryVerify(() => stage.covered);
            verify(stage.settingsOpen);
            verify(!stage.controls.shown);
        }

        function test_without_widgets_the_settings_symbol_is_there_alone() {
            start({
                "only": []
            });
            showDock();
            compare(order(), ["settings"]);
            tapSymbol("settings");
            tryVerify(() => stage.covered);
        }

        function test_new_data_does_not_build_the_symbols_anew() {
            start({});
            const clock = symbol("clock");
            const before = harness.serviceState.plugins;
            start({
                "plugins": {
                    "weather": {
                        "message": "Neu geholt"
                    }
                }
            });
            verify(harness.serviceState.plugins !== before, "the state has changed");
            verify(symbol("clock") === clock, "the symbol is the same");
        }

        function test_a_widget_without_data_has_no_symbol() {
            start({
                "plugins": {
                    "stocks": {
                        "status": "empty",
                        "data": null
                    }
                }
            });
            showDock();
            compare(order(), ["clock", "weather", "news", "waste", "sky", "settings"]);
        }
    }
}
