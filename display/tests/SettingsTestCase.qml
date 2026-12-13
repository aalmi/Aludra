import QtQuick
import Frame

// A test case with the steps the tests of the settings share: opening the sheet, going to a
// section, finding the parts of the showing page by their object names, and typing.
FrameTestCase {
    id: root

    readonly property var sheet: stage.sheet
    readonly property var page: sheet?.stack.current ?? null

    // Starts the mock with `scenario` and opens the settings at `section`.
    function openAt(scenario: var, section: string) {
        start(scenario);
        InputFocus.field = null;
        stage.settingsOpen = false;
        stage.openSettings();
        tryVerify(() => stage.sheet !== null && stage.covered);
        // Keeps the request that holds the screen awake out of what the tests count.
        sheet.keptAwakeAt = Device.elapsedMs();
        if (section === "")
            return;
        if (sheet.narrow)
            sheet.choose(section);
        else
            sheet.select(section, 2);
        tryVerify(() => sheet.stack.current !== null);
        // The page has moved in and laid itself out before anything is tapped.
        tryVerify(() => sheet.stack.settled, 5000, "the page has moved in");
        arranged();
    }

    // A part once the rows and columns have placed it (rows built anew are placed a step later:
    // until then a row has no size, and a tap on something in it lands beside it).
    function placed(path: string): var {
        const found = part(path);
        tryVerify(() => found.visible && found.width > 0 && found.height > 0, 5000, path + " has its place");
        arranged();
        return found;
    }

    // The part of the showing page with this object name. "a/b" is the part b inside the part a.
    function part(path: string): var {
        let found = sheet.stack.current;
        for (const name of path.split("/")) {
            const inside = found;
            tryVerify(() => findChild(inside, name) !== null, 5000, "part " + path + " is there");
            found = findChild(inside, name);
        }
        return found;
    }

    function hasPart(name: string): bool {
        const found = findChild(sheet.stack.current, name);
        return found !== null && found.visible;
    }

    // Scrolls the showing page so that `target` is in sight.
    function scrollTo(target: var) {
        const flickable = sheet.stack.current;
        const top = target.mapToItem(flickable.contentItem, 0, 0).y;
        if (top + target.height > flickable.contentY + flickable.height || top < flickable.contentY)
            flickable.contentY = Math.max(0, top - flickable.height / 2);
    }

    // A part of the showing page, scrolled into sight.
    function inSight(path: string): var {
        const found = part(path);
        scrollTo(found);
        return found;
    }

    // Taps a part of the showing page, scrolling it into sight first.
    function tap(path: string) {
        const target = part(path);
        tryVerify(() => target.visible && target.height > 0, 5000, path + " is to be seen");
        arranged();
        scrollTo(target);
        mouseClick(target);
        // A page that was entered has moved in and laid itself out before the next step.
        tryVerify(() => sheet.stack.settled, 5000, "the page has moved in");
        arranged();
    }

    // The middle of a key of the keyboard, named by its character or its kind ("action", "shift" ...).
    function keyCentre(wanted: string): point {
        const key = sheet.keyboard.keys.find(entry => entry.kind === wanted || entry.text === wanted);
        verify(key !== undefined, "the keyboard has the key " + wanted);
        return Qt.point(key.x + key.width / 2, key.y + key.height / 2);
    }

    function pressKey(wanted: string) {
        const centre = keyCentre(wanted);
        mouseClick(sheet.keyboard, centre.x, centre.y);
    }

    // Types a text key by key, changing the layer of the keyboard where a character needs it.
    function type(text: string) {
        for (const sign of Array.from(text)) {
            if (sign === " ") {
                pressKey("space");
                continue;
            }
            const rows = Texts.keyboardRows;
            const layer = ["lower", "upper", "symbols"].find(name => rows[name].some(row => row.includes(sign)) && (name !== "upper" || !rows.lower.some(row => row.includes(sign))));
            if (layer === "upper")
                pressKey("shift");
            else if ((layer === "symbols") !== (sheet.keyboard.layerName === "symbols"))
                pressKey("layer");
            pressKey(sign);
        }
    }

    // The latest POST the mock got for `path`, once there is one that `fits`.
    // Each question to the mock is waited for until its answer is there: a fixed short wait for it
    // read nothing whenever the answer took longer (under load), however often it was asked.
    function posted(path: string, fits = body => true): var {
        const until = Date.now() + 5000;
        let found = null;
        while (found === null && Date.now() < until) {
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null, 5000, "the mock answers");
            found = harness.lastCalls.filter(call => call.path === path && fits(call.body)).pop() ?? null;
            if (found === null)
                wait(50);
        }
        verify(found !== null, "POST " + path);
        return found.body;
    }
}
