import QtQuick
import QtTest
import Frame

// The machine-readable code (QrCode): whole screen pixels per module, the quiet zone, runs of dark
// modules as one rectangle, a code too small to read, and matrices that are no code.
Item {
    id: root

    // A matrix of the size of the smallest QR code: the first row holds five runs of dark
    // modules, the last row one, all rows between none.
    readonly property var matrix: ["111111101010101111111"].concat(Array(19).fill("0".repeat(21)), ["1".repeat(21)])

    width: 400
    height: 200

    QrCode {
        id: code

        width: 100
        height: 100
    }

    TestCase {
        name: "QrCode"
        when: windowShown

        // The rectangles a repeater put below `part`, each as [x, y, width, height].
        function drawn(part: Item): var {
            const found = Array.from(part.children).filter(child => child.modelData !== undefined);
            return found.map(box => [box.x, box.y, box.width, box.height].map(value => Math.round(value * 100) / 100));
        }

        function init() {
            failOnWarning(/.?/);
            Device.pixelScale = 1;
            code.rows = root.matrix;
            code.width = 100;
        }

        function test_code_has_whole_pixels_per_module_and_stands_in_the_middle() {
            const surface = findChild(code, "surface");
            verify(code.valid);
            compare(code.modules, 21);
            // 21 modules and a quiet zone of 4 on each side in 100 pixels: 3 pixels per module.
            compare(code.modulePixels, 3);
            verify(code.readable);
            verify(surface.visible);
            compare([surface.x, surface.y, surface.width, surface.height], [7, 7, 87, 87]);
            compare(surface.color, Style.colorCodeSurface);
            Device.pixelScale = 1.42;
            compare(code.modulePixels, 4);
            fuzzyCompare(surface.width * 1.42, 29 * 4, 0.001);
            fuzzyCompare(surface.x * 1.42, 13, 0.001);
        }

        function test_dark_modules_side_by_side_are_one_rectangle() {
            const surface = findChild(code, "surface");
            tryCompare(code.runs, "length", 6);
            // The quiet zone is 12 wide. Then the runs of the first row, and the whole last row.
            compare(drawn(surface), [[12, 12, 21, 3], [36, 12, 3, 3], [42, 12, 3, 3], [48, 12, 3, 3], [54, 12, 21, 3], [12, 72, 63, 3]]);
            for (const module of Array.from(surface.children).filter(child => child.modelData !== undefined))
                compare(module.color, Style.colorCodeModule);
        }

        function test_code_too_small_to_read_says_so() {
            code.width = 60;
            compare(code.modulePixels, 2);
            verify(!code.readable, "below " + Style.codeMinModulePixels + " pixels per module");
            verify(findChild(code, "surface").visible, "it is drawn all the same");
            code.width = 20;
            compare(code.modulePixels, 0);
            verify(!findChild(code, "surface").visible);
            compare(code.runs, []);
        }

        function test_invalid_matrix_draws_nothing_data(): var {
            const row = "0".repeat(21);
            return [
                {
                    "tag": "too few rows",
                    "rows": Array(20).fill("0".repeat(20))
                },
                {
                    "tag": "too many rows",
                    "rows": Array(178).fill("0".repeat(178))
                },
                {
                    "tag": "not square",
                    "rows": Array(20).fill(row).concat([row + "1"])
                },
                {
                    "tag": "another character",
                    "rows": Array(20).fill(row).concat(["2".repeat(21)])
                },
                {
                    "tag": "a row that is no string",
                    "rows": Array(20).fill(row).concat([21])
                },
                {
                    "tag": "no list",
                    "rows": row
                },
                {
                    "tag": "nothing",
                    "rows": null
                }
            ];
        }

        function test_invalid_matrix_draws_nothing(sample: var) {
            code.rows = sample.rows;
            verify(!code.valid);
            compare(code.modulePixels, 0);
            verify(!code.readable);
            compare(code.runs, []);
            verify(!findChild(code, "surface").visible);
        }

        function test_largest_code_is_valid() {
            code.rows = Array(177).fill("01".repeat(88) + "0");
            verify(code.valid);
            compare(code.modules, 177);
            compare(code.modulePixels, 0, "but does not fit into 100 pixels");
        }
    }
}
