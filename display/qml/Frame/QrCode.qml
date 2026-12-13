pragma ComponentBehavior: Bound
import QtQuick

// A machine-readable code (QR) drawn from its matrix of modules: dark modules on a light surface,
// never the other way round, with the quiet zone around it that a reader needs. The one light
// surface inside a card. The code is as large as fits into the
// item with a whole number of screen pixels per module, and stands in its middle. Place the item
// on whole screen pixels. Which modules are dark is the business of whoever uses it: the block
// does not encode anything.
Item {
    id: root

    // The matrix without the quiet zone: one string per row, "1" a dark module, "0" a light one.
    property var rows: []
    // A QR code has 21 (version 1) to 177 (version 40) modules a side and needs four light
    // modules around it.
    readonly property int smallestSize: 21
    readonly property int largestSize: 177
    readonly property int quietModules: 4
    // The matrix is square, of a size a QR code can have, and holds nothing but 0 and 1. An
    // invalid matrix draws nothing.
    readonly property bool valid: isMatrix(rows)
    readonly property int modules: valid ? rows.length : 0
    // Screen pixels per module. 0 when the code does not fit or is invalid. Below
    // `Style.codeMinModulePixels` a camera may not read it: `readable` says so, and whoever uses
    // the block shows something else then (the text the code stands for).
    readonly property int modulePixels: valid ? Math.floor(Math.min(width, height) * Device.pixelScale / (modules + 2 * quietModules)) : 0
    readonly property bool readable: modulePixels >= Style.codeMinModulePixels
    readonly property real moduleSize: modulePixels / Device.pixelScale
    // The side of the light surface, quiet zone included.
    readonly property real side: (modules + 2 * quietModules) * moduleSize
    // Dark modules that lie side by side in a row are one rectangle: {column, row, length}.
    readonly property var runs: modulePixels > 0 ? darkRuns(rows) : []

    function isMatrix(matrix: var): bool {
        if (!Array.isArray(matrix) || matrix.length < smallestSize || matrix.length > largestSize)
            return false;
        return matrix.every(row => typeof row === "string" && row.length === matrix.length && /^[01]+$/.test(row));
    }

    function darkRuns(matrix: var): var {
        const found = [];
        matrix.forEach((row, at) => {
            const dark = /1+/g;
            for (let run = dark.exec(row); run !== null; run = dark.exec(row))
                found.push({
                    "column": run.index,
                    "row": at,
                    "length": run[0].length
                });
        });
        return found;
    }

    // A length of this item moved onto the nearest whole screen pixel.
    function onPixel(length: real): real {
        return Math.round(length * Device.pixelScale) / Device.pixelScale;
    }

    Rectangle {
        id: surface

        objectName: "surface"
        visible: root.modulePixels > 0
        x: root.onPixel((root.width - root.side) / 2)
        y: root.onPixel((root.height - root.side) / 2)
        width: root.side
        height: root.side
        // The rounding stays inside the quiet zone.
        radius: Math.min(Style.codeRadius, root.quietModules * root.moduleSize)
        color: Style.colorCodeSurface

        Repeater {
            model: root.runs

            Rectangle {
                required property var modelData

                x: (root.quietModules + modelData.column) * root.moduleSize
                y: (root.quietModules + modelData.row) * root.moduleSize
                width: modelData.length * root.moduleSize
                height: root.moduleSize
                color: Style.colorCodeModule
            }
        }
    }
}
