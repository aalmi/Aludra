import QtQuick
import Frame
import ".."

// The settings against the real service (test mode, mock sources): what the mock service of the
// other tests only claims is checked here against the service itself. The test machine has no
// Wi-Fi adapter, no clock to set and no diagnosis program. Those ways are followed as far as the
// service goes without them.
Harness {
    id: harness

    SettingsTestCase {
        name: "RealSettings"
        harness: harness

        readonly property var state: harness.serviceState

        function plugin(id: string): var {
            return state.plugin(id);
        }

        function openSection(section: string) {
            InputFocus.field = null;
            stage.settingsOpen = false;
            stage.openSettings();
            tryVerify(() => stage.sheet !== null && stage.covered);
            sheet.select(section, 2);
            tryVerify(() => sheet.stack.current !== null);
            wait(150);
        }

        function initTestCase() {
            state.service = harness.service;
            tryVerify(() => state.known, 20000);
            tryVerify(() => stage.catalog.settled, 20000);
        }

        function test_slideshow_settings_reach_the_service() {
            openSection("slideshow");
            const before = state.slideshow.shuffle;
            tap("shuffle");
            tryVerify(() => state.slideshow.shuffle === !before, 10000);
            const fit = state.slideshow.fit;
            tap("fit");
            tryVerify(() => state.slideshow.fit === (fit === "cover" ? "contain" : "cover"), 10000);
            const slider = page.durationRow.slider;
            mouseClick(slider, slider.width - 2, slider.height / 2);
            tryVerify(() => state.slideshow.interval_s === 3600, 10000);
            mouseClick(slider, 14 + (slider.width - 28) / 9, slider.height / 2);
            tryVerify(() => state.slideshow.interval_s === 10, 10000);
            tap("shuffle");
            tap("fit");
            tryVerify(() => state.slideshow.shuffle === before && state.slideshow.fit === fit, 10000);
        }

        function test_night_rest_and_bar_side() {
            // Switched on during its hours (23:00 to 07:00) the night rest would darken the screen
            // under the test. Hours half a day away keep the test apart from the time it runs at.
            const far = (new Date().getHours() + 12) % 24;
            const hours = {
                "night_from": String(far).padStart(2, "0") + ":00",
                "night_until": String((far + 1) % 24).padStart(2, "0") + ":00"
            };
            harness.actions.post("/api/v2/settings", hours);
            tryVerify(() => state.device.night_rest.from === hours.night_from, 10000);
            openSection("display");
            const enabled = state.device.night_rest.enabled;
            tap("night");
            tryVerify(() => state.device.night_rest.enabled === !enabled, 10000);
            tap("night");
            tryVerify(() => state.device.night_rest.enabled === enabled, 10000);
            openSection("widgets");
            const control = part("barSide");
            // Every plugin of the service has a row above it: on a landscape screen it is out of sight.
            scrollTo(control);
            mouseClick(control, 20, control.height / 2);
            tryVerify(() => state.layout.bar_side === "left", 10000);
            mouseClick(control, control.width - 20, control.height / 2);
            tryVerify(() => state.layout.bar_side === "right", 10000);
        }

        function test_widget_pages_come_from_the_descriptions_of_the_service() {
            openSection("widgets");
            for (const id of ["clock", "weather", "stocks", "news", "waste", "sky"])
                tryVerify(() => part("plugin:" + id).symbol !== Symbols.tileNeutral, 10000, id + " has its drawing");
            tryCompare(page.away, "value", [], 10000, "the country is Germany: the waste collection is at home");
            verify(page.local.value.includes("waste"), "the waste collection is listed for Germany");
            tap("plugin:news");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("note").text, "Schlagzeilen im Wechsel, mit Foto, wo die Quelle es erlaubt.");
            tryVerify(() => hasPart("setting:category"));
            wait(150);
            tap("setting:category/option:tech");
            tryVerify(() => plugin("news").settings.category === "tech", 10000);
            tap("setting:category/option:headlines");
            tryVerify(() => plugin("news").settings.category === "headlines", 10000);
            compare(part("setting:sources").form, "entries", "the chosen sources stand as entries");
        }

        function test_plugin_is_switched_off_and_on() {
            openSection("widgets");
            tap("plugin:sky");
            tryCompare(sheet.stack, "depth", 2);
            wait(150);
            tap("mainButton");
            tryVerify(() => plugin("sky").enabled === false, 10000);
            tryVerify(() => !stage.catalog.entries.some(entry => entry.id === "sky"), 10000);
            tap("mainButton");
            tryVerify(() => plugin("sky").enabled === true, 10000);
        }

        function test_place_is_found_by_the_service_and_stored() {
            openSection("widgets");
            tap("plugin:weather");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("framePlace"));
            wait(150);
            tap("framePlace");
            tryVerify(() => sheet.keyboard.shown);
            type("München");
            pressKey("action");
            tryVerify(() => hasPart("hit:0"), 10000);
            compare(part("hit:0").title, "München");
            tap("hit:0");
            tryVerify(() => state.context.place?.name === "München", 10000);
            harness.actions.post("/api/v2/settings", {
                "place": {
                    "name": "Berlin",
                    "lat": 52.52,
                    "lon": 13.405
                }
            });
            tryVerify(() => state.context.place?.name === "Berlin", 10000);
        }

        function test_secret_is_stored_and_a_refused_one_is_told() {
            openSection("widgets");
            tap("plugin:stocks");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("setting:key"));
            wait(150);
            compare(part("setting:key/row").value, "Gespeichert");
            tap("setting:key/row");
            tryVerify(() => sheet.keyboard.shown);
            type("a b");
            ignoreWarning(/service: POST \/api\/v2\/plugins\/stocks failed/);
            pressKey("action");
            tryCompare(part("problem"), "text", "Diese Angabe passt nicht.", 10000);
            page.field.clear();
            mouseClick(page.field, 10, 10);
            type("testschluessel");
            pressKey("action");
            tryCompare(sheet.stack, "depth", 2, 10000);
            compare(plugin("stocks").settings.key, true);
        }

        function test_order_of_the_plugins() {
            openSection("widgets");
            tap("order");
            tryCompare(sheet.stack, "depth", 2);
            wait(150);
            const first = state.plugins[0].id;
            const stepper = findChild(part("order:" + first), "stepper");
            mouseClick(stepper, stepper.width - 10, stepper.height / 2);
            tryVerify(() => state.plugins[1].id === first, 10000);
            // The rows are built anew in the new order.
            tryVerify(() => page.plugins.value[1]?.id === first);
            wait(200);
            const back = findChild(part("order:" + first), "stepper");
            mouseClick(back, 10, back.height / 2);
            tryVerify(() => state.plugins[0].id === first, 10000);
        }

        function test_wifi_without_an_adapter_says_so() {
            openSection("wifi");
            compare(state.device.wifi.present, false);
            compare(part("status").text, "In diesem Gerät wurde kein WLAN-Adapter gefunden.");
        }

        function test_clock_is_accepted_and_report_fails_without_its_program() {
            openSection("general");
            tap("dateTime");
            tryCompare(sheet.stack, "depth", 2);
            wait(150);
            mouseClick(page.applyButton);
            tryCompare(sheet.stack, "depth", 1, 10000, "the service took the moment");
            wait(150);
            tap("diagnosis");
            tryCompare(part("diagnosisNote"), "text", Texts.diagnosisFailed, 15000);
        }
    }
}
