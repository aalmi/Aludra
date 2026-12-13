import QtQuick
import ".."
import "../../qml/app/Http.js" as Http

// The display against the real service (test mode, mock sources, display/tests/real_service.py):
// what the mock service of the other tests only claims is checked here against the service itself.
Harness {
    id: harness

    FrameTestCase {
        name: "RealService"
        harness: harness

        readonly property var shipped: ["clock", "weather", "stocks", "news", "waste", "sky"]

        function plugin(id: string): var {
            return harness.serviceState.plugin(id);
        }

        function initTestCase() {
            harness.serviceState.service = harness.service;
            tryVerify(() => harness.serviceState.known, 20000);
            tryVerify(() => stage.catalog.settled, 20000);
        }

        function test_state_is_understood() {
            compare(harness.serviceState.revision > 0, true);
            verify(shipped.every(id => plugin(id) !== null), "all shipped plugins are listed");
            compare(stage.mainId, "", "the large area shows the photos");
            verify(stage.barShown);
        }

        function test_every_shipped_plugin_loads_its_card() {
            compare(stage.catalog.entries.map(entry => entry.id).sort(), shipped.slice().sort());
            compare(stage.catalog.entries.find(entry => entry.id === "clock").slot, "header");
            compare(stage.catalog.entries.find(entry => entry.id === "weather").slot, "fixed");
            verify(cell("clock").visible);
        }

        function test_plugins_get_data_from_their_sources() {
            for (const id of ["weather", "stocks", "news", "waste", "sky"])
                tryVerify(() => plugin(id).status === "ok" && plugin(id).data !== null, 60000, id + ": " + plugin(id).status + " " + plugin(id).message);
            tryVerify(() => cell("weather").opens);
            tryVerify(() => stage.bar.stack.shownIds.length === 4, 10000, "stack: " + stage.bar.stack.shownIds);
        }

        function test_photos_are_listed_and_shown() {
            tryVerify(() => stage.slideshow.count === 4, 20000);
            tryVerify(() => stage.photos.front.ready, 30000);
            verify(/^[0-9a-f]{24}$/.test(stage.slideshow.current.id));
        }

        // The stand-in sources name pictures that cannot be fetched, so the items have none. The
        // way of a picture through the service is covered with the mock service (tst_shaders, shots).
        function test_news_items_arrive_without_their_pictures() {
            tryVerify(() => plugin("news").status === "ok", 60000);
            const items = plugin("news").data.categories.headlines;
            verify(items.length > 0);
            verify(items.every(item => item.image === null || item.image.startsWith("file:")));
            tryVerify(() => stage.bar.stack.shownIds.includes("news"));
        }

        function test_pinning_a_photo_and_a_plugin() {
            tryVerify(() => stage.slideshow.current !== null, 20000);
            const id = stage.slideshow.current.id;
            harness.actions.pinPhoto(id);
            tryVerify(() => stage.slideshow.pinned, 10000);
            harness.actions.pinPhoto(null);
            tryVerify(() => !stage.slideshow.pinned, 10000);
            harness.actions.setMainPlugin("sky");
            tryCompare(stage, "mainId", "sky", 10000);
            tryCompare(stage, "detailId", "sky", 10000);
            harness.actions.setMainPlugin(null);
            tryCompare(stage, "mainId", "", 10000);
        }

        function test_setting_of_a_plugin_is_changed_through_the_frame() {
            harness.actions.changePluginSettings("news", {
                "category": "tech"
            });
            tryVerify(() => plugin("news").settings.category === "tech", 10000);
            harness.actions.changePluginSettings("news", {
                "category": "headlines"
            });
            tryVerify(() => plugin("news").settings.category === "headlines", 10000);
        }

        // The service announces the change in its event stream. The regular question (every four
        // seconds) could explain one such change, not four in a row.
        function test_change_from_elsewhere_shows_at_once() {
            tryVerify(() => harness.serviceState.eventsConnected, 10000);
            for (const side of ["left", "right", "left", "right"]) {
                Http.request("POST", harness.service + "/api/v2/settings", {
                    "bar_side": side
                }, harness.maxResponseChars, (error, answer) => {
                    if (error !== null)
                        console.warn("service: " + error);
                });
                tryCompare(stage, "barLeft", side === "left", 1000);
            }
        }

        function test_refused_wish_is_told_to_the_user() {
            ignoreWarning(/service: POST \/api\/v2\/slideshow failed/);
            harness.actions.pinPhoto("000000000000000000000000");
            tryVerify(() => stage.notice.text !== "", 10000);
        }
    }
}
