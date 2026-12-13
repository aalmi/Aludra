import QtQuick

// Which keys the on-screen keyboard has and where they lie: five
// rows, the keys of a row as wide as their share allows up to their largest width, the row centred.
// Draws nothing. Keyboard shows `keys(layer)` and asks `keyAt()` which key a finger hit.
QtObject {
    id: root

    property real width: 0
    readonly property real height: Style.keyboardPaddingTop + rowCount * Style.keyHeight + (rowCount - 1) * Style.keyRowSpacing + Style.keyboardPaddingBottom
    readonly property int rowCount: 5
    // A language with letters of its own (Arabic) has the layer `own` first, and a key to change
    // between its letters and the Latin ones (passwords, names of networks).
    readonly property bool hasOwn: Texts.keyboardRows.own !== undefined
    readonly property list<string> layers: hasOwn ? ["own", "lower", "upper", "symbols"] : ["lower", "upper", "symbols"]
    // A field for a web address (InputField.address): Latin letters first, and the signs of an
    // address beside the space key, on the layers of letters.
    property bool address: false
    readonly property list<string> addressBefore: [".", "/", ":"]
    readonly property list<string> addressAfter: ["-", "@"]
    readonly property string firstLetters: hasOwn && !address ? "own" : "lower"
    // Signs in the rows of Texts.keyboardRows that stand for a key which is not a character.
    readonly property var special: ({
            "⇧": "shift",
            "⌫": "backspace"
        })
    readonly property list<string> bottomRow: hasOwn ? ["layer", "script", "space", "hide", "action"] : ["layer", "space", "hide", "action"]
    // Share of the row and largest width by kind of key. A character key has share 1.
    readonly property var shares: ({
            "space": Style.keyShareSpace,
            "action": Style.keyShareAction
        })
    readonly property var limits: ({
            "character": Style.keyMaxWidth,
            "space": Infinity,
            "action": Style.keyActionMaxWidth
        })

    // The keys of a layer with their places: [{id, kind, text, row, x, y, width, height}].
    // A layer the language does not have (a sheet of the language before, while it goes) has none.
    function keys(layer: string): var {
        const rows = (Texts.keyboardRows[layer] ?? []).map(row => Array.from(row).map(sign => root.described(sign)));
        rows.push(bottom(layer));
        const placed = [];
        rows.forEach((row, index) => {
            for (const key of root.laidOut(row, index))
                placed.push(Object.assign(key, {
                    "id": layer + ":" + index + ":" + placed.length
                }));
        });
        return placed;
    }

    // The row at the bottom: the keys that are no character, with an address the signs of one.
    function bottom(layer: string): var {
        const signs = address && layer !== "symbols";
        const row = [];
        for (const kind of bottomRow) {
            if (kind === "space" && signs)
                row.push(...addressBefore.map(sign => described(sign)));
            row.push({
                "kind": kind,
                "text": ""
            });
            if (kind === "space" && signs)
                row.push(...addressAfter.map(sign => described(sign)));
        }
        return row;
    }

    function described(sign: string): var {
        const kind = special[sign] ?? "character";
        return {
            "kind": kind,
            "text": kind === "character" ? sign : ""
        };
    }

    // Widths as a flexible row gives them: by share, and what a key cannot take because of its
    // largest width goes to the others.
    function widths(row: var, available: real): var {
        const share = row.map(key => shares[key.kind] ?? (key.kind === "character" ? 1 : Style.keyShareWide));
        const limit = row.map(key => limits[key.kind] ?? Style.keyWideMaxWidth);
        const result = row.map(() => -1);
        for (let round = 0; round < row.length; round++) {
            const open = result.map((width, index) => index).filter(index => result[index] < 0);
            const left = available - result.filter(width => width >= 0).reduce((sum, width) => sum + width, 0);
            const unit = left / open.reduce((sum, index) => sum + share[index], 0);
            const capped = open.filter(index => share[index] * unit > limit[index]);
            if (capped.length === 0) {
                open.forEach(index => result[index] = share[index] * unit);
                break;
            }
            capped.forEach(index => result[index] = limit[index]);
        }
        return result;
    }

    function laidOut(row: var, rowIndex: int): var {
        const inner = width - 2 * Style.keyboardPaddingSide;
        const sizes = widths(row, inner - (row.length - 1) * Style.keySpacing);
        const used = sizes.reduce((sum, size) => sum + size, 0) + (row.length - 1) * Style.keySpacing;
        let x = Style.keyboardPaddingSide + (inner - used) / 2;
        return row.map((key, index) => {
            const placed = Object.assign({
                "row": rowIndex,
                "x": x,
                "y": Style.keyboardPaddingTop + rowIndex * (Style.keyHeight + Style.keyRowSpacing),
                "width": sizes[index],
                "height": Style.keyHeight
            }, key);
            x += sizes[index] + Style.keySpacing;
            return placed;
        });
    }

    // The signs a held key offers besides its own (Texts.keyboardVariants). A capital takes those of
    // its small letter in capitals, as far as each has one capital.
    function variantsOf(sign: string): var {
        const small = sign.toLowerCase();
        const own = Texts.keyboardVariants.find(item => Array.from(item)[0] === sign);
        const entry = own ?? Texts.keyboardVariants.find(item => Array.from(item)[0] === small);
        if (entry === undefined)
            return [];
        const others = Array.from(entry).slice(1);
        return own !== undefined ? others : others.map(other => other.toUpperCase()).filter(other => Array.from(other).length === 1);
    }

    // The row of variants over a held key: its own sign over the key, the others after it in the
    // direction of writing (to the left in Arabic), the whole row inside the keyboard. Null for a
    // key without variants. `base` is the place of the key's own sign.
    function variantRow(key: var, rightToLeft: bool): var {
        const others = variantsOf(key.text);
        if (others.length === 0)
            return null;
        const signs = rightToLeft ? others.slice().reverse().concat([key.text]) : [key.text].concat(others);
        const cell = Math.min(key.width, Style.keyMaxWidth);
        const padding = Style.keyVariantsPadding;
        const rowWidth = signs.length * cell + 2 * padding;
        const overKey = key.x + (key.width - cell) / 2 - padding;
        const start = rightToLeft ? overKey + cell + 2 * padding - rowWidth : overKey;
        const rowHeight = Style.keyHeight + 2 * padding;
        return {
            "signs": signs,
            "base": rightToLeft ? signs.length - 1 : 0,
            "cell": cell,
            "x": Math.max(Style.keyboardPaddingSide, Math.min(width - Style.keyboardPaddingSide - rowWidth, start)),
            "y": key.y - Style.keyVariantsGap - rowHeight,
            "width": rowWidth,
            "height": rowHeight
        };
    }

    // The sign of a row of variants a finger at (x, y) points at: the nearest one while the finger
    // is over the row, over the key below it or a little beside them. -1 farther away (nothing).
    function variantAt(row: var, key: var, x: real, y: real): int {
        const slack = Style.keyVariantsSlack;
        const near = x >= row.x - slack && x <= row.x + row.width + slack && y >= row.y - slack && y <= key.y + key.height + slack;
        if (!near)
            return -1;
        return Math.max(0, Math.min(row.signs.length - 1, Math.floor((x - row.x - Style.keyVariantsPadding) / row.cell)));
    }

    // The key a finger at (x, y) means: the nearest one of the nearest row, so that a touch
    // between two keys or at the edge is never lost.
    function keyAt(keys: var, x: real, y: real): var {
        const pitch = Style.keyHeight + Style.keyRowSpacing;
        const row = Math.max(0, Math.min(rowCount - 1, Math.floor((y - Style.keyboardPaddingTop + Style.keyRowSpacing / 2) / pitch)));
        let best = null;
        let bestDistance = Infinity;
        for (const key of keys) {
            const distance = key.row !== row ? Infinity : Math.max(key.x - x, x - key.x - key.width, 0);
            if (distance < bestDistance) {
                best = key;
                bestDistance = distance;
            }
        }
        return best;
    }
}
