.pragma library

// Looks at what is really laid out: collects the texts and touch areas that are to be seen below
// an item and says what is wrong with them (a text outside its card, two texts on top of each
// other, a text too small to read, a touch area too small to hit). All sizes in the units of
// `target`, the item everything is mapped to (the stage: layout points).

const ALIGN_RIGHT = 2;
const ALIGN_CENTER = 4;
// Rounding of positions, and the overlap of two line boxes that is still no overlap of glyphs.
const SLACK = 0.75;
const TOUCHING = 1.5;

function isText(item) {
    return typeof item.text === "string" && item.contentWidth !== undefined && item.font !== undefined;
}

function isTouchArea(item) {
    return item.held !== undefined && item.pressedButtons !== undefined;
}

function seen(item) {
    return item.visible && item.opacity > 0;
}

// Where the glyphs of a text lie: a text without a width of its own, or with a word wider than
// its item, reaches beyond the item on the side its alignment leaves open.
function textRect(text, target) {
    const width = text.contentWidth;
    const align = text.effectiveHorizontalAlignment;
    const left = align === ALIGN_RIGHT ? text.width - width : align === ALIGN_CENTER ? (text.width - width) / 2 : 0;
    return text.mapToItem(target, left, 0, width, text.height);
}

// All texts with something in them and all enabled touch areas that are to be seen below `root`.
function collect(root, target, found) {
    const result = found ?? {
        "texts": [],
        "touches": []
    };
    if (!seen(root))
        return result;
    if (isText(root) && root.text !== "")
        result.texts.push({
            "item": root,
            "rect": textRect(root, target)
        });
    if (isTouchArea(root) && root.enabled)
        result.touches.push({
            "item": root,
            "rect": root.mapToItem(target, 0, 0, root.width, root.height)
        });
    for (const child of root.children)
        collect(child, target, result);
    return result;
}

function inside(inner, outer) {
    return inner.x >= outer.x - SLACK && inner.y >= outer.y - SLACK && inner.x + inner.width <= outer.x + outer.width + SLACK && inner.y + inner.height <= outer.y + outer.height + SLACK;
}

function overlap(first, second) {
    const width = Math.min(first.x + first.width, second.x + second.width) - Math.max(first.x, second.x);
    const height = Math.min(first.y + first.height, second.y + second.height) - Math.max(first.y, second.y);
    return width > TOUCHING && height > TOUCHING;
}

function describe(rect) {
    return "(" + [rect.x, rect.y, rect.width, rect.height].map(value => Math.round(value)).join(", ") + ")";
}

// What is wrong with the texts below `root`, which all have to lie inside `box`.
function textFaults(root, target, box, minimumSize) {
    const texts = collect(root, target).texts;
    const faults = [];
    texts.forEach((text, index) => {
        if (!inside(text.rect, box))
            faults.push("\"" + text.item.text + "\" " + describe(text.rect) + " leaves its box " + describe(box));
        if (text.item.font.pixelSize < minimumSize)
            faults.push("\"" + text.item.text + "\" is set in " + text.item.font.pixelSize);
        for (const other of texts.slice(index + 1)) {
            if (overlap(text.rect, other.rect))
                faults.push("\"" + text.item.text + "\" " + describe(text.rect) + " lies on \"" + other.item.text + "\" " + describe(other.rect));
        }
    });
    return faults;
}

// What is wrong with the touch areas below `root`: each has to be `minimumSize` in both directions.
function touchFaults(root, target, minimumSize) {
    return collect(root, target).touches.filter(touch => touch.rect.width < minimumSize - SLACK || touch.rect.height < minimumSize - SLACK).map(touch => "touch area " + describe(touch.rect) + " is smaller than " + minimumSize);
}

// What is wrong with boxes that must not share room: [{name, rect}].
function boxFaults(boxes, outer) {
    const faults = [];
    boxes.forEach((box, index) => {
        if (!inside(box.rect, outer))
            faults.push(box.name + " " + describe(box.rect) + " leaves " + describe(outer));
        for (const other of boxes.slice(index + 1)) {
            if (overlap(box.rect, other.rect))
                faults.push(box.name + " " + describe(box.rect) + " lies on " + other.name + " " + describe(other.rect));
        }
    });
    return faults;
}
