pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Frame
import "../../tests"
import "Views.js" as Views
import "SettingsViews.js" as SettingsViews

// Not a test: takes a picture of every view listed in Views.js and SettingsViews.js and saves it
// as shots/landscape-<name>.png or shots/portrait-<name>.png in the working directory. Run by
// tools/compare.sh, which puts the pictures next to the reference pictures. Every view starts
// from a fresh display that is as large as the item this case stands in.
TestCase {
    id: root

    required property Item area
    readonly property bool portrait: area.height > area.width
    // Long enough for pictures to load and for every movement of 5.2 to come to rest.
    readonly property int settleMs: 1800
    readonly property int stepMs: 600
    readonly property PluginViews pluginViews: PluginViews {}
    // The part and the key that are held down for the picture.
    property Item heldPart: null
    property var heldKey: null
    // A key held until its variants show, let go after the picture.
    property var variantsKey: null

    name: "Shots"
    when: windowShown

    Component {
        id: fresh

        Harness {
            width: root.area.width
            height: root.area.height
        }
    }

    // The part of the showing page with this object name. "a/b" is the part b inside the part a.
    function part(sheet: var, path: string): Item {
        let found = sheet.stack.current;
        for (const name of path.split("/")) {
            const inside = found;
            tryVerify(() => findChild(inside, name) !== null, 5000, "part " + path);
            found = findChild(inside, name);
        }
        return found;
    }

    // Scrolls the showing page so that a part of it is in sight, and returns the part.
    function reveal(sheet: var, path: string): Item {
        const target = part(sheet, path);
        const page = sheet.stack.current;
        const top = target.mapToItem(page.contentItem, 0, 0).y;
        if (top + target.height > page.contentY + page.height)
            page.contentY = Math.min(page.contentHeight - page.height, top);
        return target;
    }

    function keyCentre(sheet: var, wanted: string): point {
        const key = sheet.keyboard.keys.find(entry => entry.kind === wanted || entry.text === wanted);
        return Qt.point(key.x + key.width / 2, key.y + key.height / 2);
    }

    function holdForVariants(sheet: var, sign: string) {
        variantsKey = keyCentre(sheet, sign);
        mousePress(sheet.keyboard, variantsKey.x, variantsKey.y);
        tryVerify(() => sheet.keyboard.variants !== null, 5000, "the variants of " + sign);
    }

    // One step on the way to a view of the settings (see SettingsViews.js).
    function step(sheet: var, verb: string, argument: string) {
        if (verb === "section" && sheet.narrow)
            mouseClick(findChild(sheet.sections, "section:" + argument));
        else if (verb === "section")
            sheet.select(argument, 2);
        else if (verb === "tap")
            mouseClick(reveal(sheet, argument));
        else if (verb === "reveal")
            reveal(sheet, argument);
        else if (verb === "hold")
            heldPart = part(sheet, argument);
        else if (verb === "type")
            Array.from(argument).forEach(sign => InputFocus.field.insert(sign));
        else if (verb === "layer")
            sheet.keyboard.layerName = argument;
        else if (verb === "show")
            InputFocus.field.revealed = true;
        else if (verb === "notice")
            sheet.notice.show(argument);
        else if (verb === "key")
            mouseClick(sheet.keyboard, keyCentre(sheet, argument).x, keyCentre(sheet, argument).y);
        else if (verb === "connection-fails")
            sheet.stack.current.connection.fail(Texts.connectFailed);
        else if (verb === "hold-key")
            heldKey = keyCentre(sheet, argument);
        else if (verb === "variants")
            holdForVariants(sheet, argument);
        wait(stepMs);
    }

    function prepareSettings(stage: var, view: var) {
        stage.openSettings();
        tryVerify(() => stage.sheet !== null && stage.covered);
        for (const entry of view.steps)
            step(stage.sheet, entry[0], entry[1] ?? "");
    }

    function initTestCase() {
        failOnWarning(/.?/);
        pluginViews.load();
        tryVerify(() => pluginViews.views !== null, 10000);
    }

    // Any warning or error QML prints while a view is prepared fails that picture: a card left
    // empty by an exception would be photographed as if it were right.
    function init() {
        failOnWarning(/.?/);
    }

    // The views of the reference pictures, then what every plugin brings: its own views and the
    // settings page the frame generates for it (plugin-<id>-<view>, plugin-<id>-settings).
    function test_views_data(): var {
        const settings = SettingsViews.VIEWS.filter(view => root.portrait || !view.portraitOnly);
        const own = pluginViews.views.map(view => Views.ofPlugin(view));
        const ids = pluginViews.views.map(view => view.plugin).filter((id, at, all) => all.indexOf(id) === at);
        return Views.VIEWS.concat(settings, own, ids.map(id => Views.settingsOfPlugin(id))).map(view => Object.assign({
                "tag": view.name
            }, view));
    }

    function test_views(view: var) {
        const harness = createTemporaryObject(fresh, area);
        heldPart = null;
        heldKey = null;
        variantsKey = null;
        harness.apply(view.scenario);
        tryVerify(() => harness.settled, 10000);
        wait(stepMs);
        if (view.steps === undefined) {
            Views.arrange(harness.stage, view);
            wait(stepMs);
            Views.finish(harness.stage, view);
        } else {
            prepareSettings(harness.stage, view);
        }
        harness.powerDialog.phase = view.question ?? "";
        wait(settleMs);
        const cell = view.pressed === undefined ? heldPart : harness.stage.bar.cell(view.pressed);
        if (cell !== null)
            mousePress(cell);
        if (heldKey !== null)
            mousePress(harness.stage.sheet.keyboard, heldKey.x, heldKey.y);
        const picture = grabImage(area);
        if (cell !== null)
            mouseRelease(cell);
        if (heldKey !== null)
            mouseRelease(harness.stage.sheet.keyboard, heldKey.x, heldKey.y);
        if (variantsKey !== null)
            mouseRelease(harness.stage.sheet.keyboard, variantsKey.x, variantsKey.y);
        compare(picture.width, area.width, "the window is as large as the picture");
        compare(picture.height, area.height, "the window is as large as the picture");
        picture.save("shots/" + (portrait ? "portrait-" : "landscape-") + view.name + ".png");
    }
}
