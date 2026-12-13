import QtQuick
import QtTest
import Frame

// The soft shadow under a caption really draws (headless Wayland, software GL): white text stays
// readable on a white photo, the shadow stays the gentle one of the design on a dark photo, and a
// standing caption draws no frame.
Rectangle {
    id: root

    property int frames: 0
    // Relative luminance a ground may have at most for white text to stand out 4.5 to 1 (WCAG).
    readonly property real darkEnough: 1.05 / 4.5 - 0.05

    width: 400
    height: 200
    color: Style.colorBackground

    Component.onCompleted: Device.pixelScale = 1
    GraphicsInfo.onApiChanged: Device.shadersAvailable = GraphicsInfo.api !== GraphicsInfo.Software

    Connections {
        target: root.Window.window

        function onFrameSwapped() {
            root.frames += 1;
        }
    }

    // A caption as the slideshow draws it, on a ground of one colour.
    component Sample: Item {
        id: sample

        property alias ground: ground.color
        readonly property alias caption: caption
        readonly property list<Item> lines: [place, date]

        width: 200
        height: 200

        Rectangle {
            id: ground

            anchors.fill: parent
        }

        TextShadow {
            source: caption
            ground: ground
        }

        TextShadow {
            source: caption
            ground: ground
            blur: Style.captionShadowBlur
            offsetY: Style.captionShadowOffset
            color: Style.colorCaptionShadow
        }

        Column {
            id: caption

            x: 40
            y: 80

            Label {
                id: place

                text: "Berlin"
                textStyle: Style.fontCaptionPrimary
            }

            Label {
                id: date

                text: "3. Mai 2025"
                textStyle: Style.fontCaptionSecondary
            }
        }
    }

    Sample {
        id: bright

        ground: "#ffffff"
    }

    Sample {
        id: dark

        x: 200
        ground: "#404040"
    }

    TestCase {
        name: "TextShadow"
        when: windowShown

        // The smoothed edge of a glyph reaches this far. The ground is looked at up to `around` away.
        readonly property int edge: 2
        readonly property int around: 4
        // Luminance from which a pixel counts as part of a glyph (thin strokes are not pure white).
        readonly property real glyphFrom: 0.45

        function luminance(pixel: color): real {
            const linear = value => value <= 0.04045 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
            return 0.2126 * linear(pixel.r) + 0.7152 * linear(pixel.g) + 0.0722 * linear(pixel.b);
        }

        // The luminance of every pixel of a line of text and a little around it, row by row.
        function rows(image: var, line: Item): var {
            const box = line.mapToItem(root, -around, -around, line.width + 2 * around, line.height + 2 * around);
            const found = [];
            for (let y = Math.round(box.y); y < box.y + box.height; y++) {
                const row = [];
                for (let x = Math.round(box.x); x < box.x + box.width; x++)
                    row.push(luminance(image.pixel(x, y)));
                found.push(row);
            }
            return found;
        }

        // Whether one of the pixels up to `reach` away from (x, y) is glyph (nearly white).
        function glyphNear(grid: var, x: int, y: int, reach: int): bool {
            for (let dy = -reach; dy <= reach; dy++) {
                const row = grid[y + dy] ?? [];
                for (let dx = -reach; dx <= reach; dx++) {
                    if ((row[x + dx] ?? 0) > glyphFrom)
                        return true;
                }
            }
            return false;
        }

        // How many pixels are glyph, and how light the ground right around the glyphs is: up to
        // `around` pixels away, without the smoothed edge of the glyphs. The lightest twentieth
        // is left out: dots and hairlines are smoothed edge all over and never reach `glyphFrom`.
        function measure(image: var, sample: Item): var {
            let glyphs = 0;
            const ground = [];
            for (const line of sample.lines) {
                const grid = rows(image, line);
                grid.forEach((row, y) => row.forEach((value, x) => {
                        if (glyphNear(grid, x, y, 0))
                            glyphs += 1;
                        else if (!glyphNear(grid, x, y, edge) && glyphNear(grid, x, y, around))
                            ground.push(value);
                    }));
            }
            ground.sort((first, second) => first - second);
            return {
                "glyphs": glyphs,
                "lightest": ground[Math.floor(ground.length * 0.95)] ?? 1
            };
        }

        function test_white_text_stays_readable_on_a_white_photo() {
            verify(Device.shadersAvailable, "this test needs a renderer that runs shaders");
            wait(300);
            const image = grabImage(root);
            const onWhite = measure(image, bright);
            const onDark = measure(image, dark);
            verify(onDark.glyphs > 200, "the text is there: " + onDark.glyphs + " pixels");
            verify(Math.abs(onWhite.glyphs - onDark.glyphs) < onDark.glyphs * 0.3, "on white only the glyphs are white: " + onWhite.glyphs + " pixels, on dark " + onDark.glyphs);
            verify(onWhite.lightest <= root.darkEnough, "around the letters the ground is dark enough for 4.5 to 1: luminance " + onWhite.lightest);
        }

        function test_shadow_stays_gentle_on_a_dark_photo() {
            wait(300);
            const image = grabImage(root);
            const plain = luminance(image.pixel(dark.x + 5, 5));
            // Just above the caption, inside the shadow: darker than the ground, but no black patch.
            const shaded = luminance(image.pixel(dark.x + 60, dark.caption.y - 4));
            verify(shaded < plain, "there is a shadow: " + shaded + " against " + plain);
            verify(shaded > plain * 0.4, "and it is the soft one of the design: " + shaded + " against " + plain);
        }

        function test_standing_caption_draws_no_frame() {
            wait(500);
            root.frames = 0;
            wait(1000);
            compare(root.frames, 0);
        }
    }
}
