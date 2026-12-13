import QtQuick
import QtTest
import Frame
import "../LayoutProbe.js" as Probe

// A test case for the display part of a plugin (plugins/<id>/tests/tst_*.qml) with what such
// tests share: the texts a part shows, and the rules every card and large view has to keep at
// any size: no text smaller than 10, no touch area smaller than
// 44, no text outside its part or on another text.
TestCase {
    id: root

    // The smallest text of the surface, and the smallest area a finger hits.
    readonly property real smallestText: 10
    readonly property real smallestTouch: Style.minimumHitSize

    when: windowShown

    // The texts that are to be seen below `part`, in the order of the items.
    function texts(part: Item): var {
        const found = [];
        const visit = item => {
            if (!item.visible || item.opacity === 0)
                return;
            if (item.text !== undefined)
                found.push(item.text);
            for (const child of item.children)
                visit(child);
        };
        visit(part);
        return found;
    }

    // Rows, columns and RowList arrange their items a step after the change that moved them
    // (another size, another text): waits until that has happened.
    function settle() {
        wait(0);
        if (isPolishScheduled(Window.window))
            verify(waitForPolish(Window.window, 2000), "the items were arranged");
        wait(0);
    }

    // The texts that are to be seen below `part` with where they lie: [{item, rect}], the
    // rectangle in the units of `part`.
    function textBoxes(part: Item): var {
        settle();
        return Probe.collect(part, part).texts;
    }

    // What is wrong with the texts of `part` as it stands, as sentences: outside the part, on
    // another text, or set too small. [] if nothing is.
    function textFaults(part: Item): var {
        settle();
        return Probe.textFaults(part, part, Qt.rect(0, 0, part.width, part.height), smallestText);
    }

    // The same with the touch areas: none may be smaller than a finger needs.
    function layoutFaults(part: Item): var {
        return textFaults(part).concat(Probe.touchFaults(part, part, smallestTouch));
    }
}
