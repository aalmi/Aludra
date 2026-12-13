import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The code in the large view of the guests plugin: its size and quiet zone in both shapes, the
// fullest view, a matrix that is none, and the layout rules at every size a part can get.
Item {
    id: root

    width: 900
    height: 660

    GuestsSamples {
        id: samples
    }

    GuestsWords {
        id: words
    }

    Card {
        id: card

        width: 259
        height: 170
    }

    Detail {
        id: detail

        x: 300
        width: 587
        height: 543
        active: true
    }

    PluginTestCase {
        name: "GuestsCode"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.pixelScale = 1;
            card.width = 259;
            card.height = 170;
            card.content = samples.network({});
            card.settings = samples.chosen({});
            detail.width = 587;
            detail.height = 543;
            detail.content = samples.network({});
            detail.settings = samples.chosen({});
        }

        function cleanup() {
            Frame.Device.pixelScale = 1;
        }

        // The white surface of the code in the units of the large view: {x, y, width, height}.
        function surfaceBox(): var {
            const surface = findChild(findChild(detail, "code"), "surface");
            return surface.mapToItem(detail, 0, 0, surface.width, surface.height);
        }

        function overlap(first: var, second: var): bool {
            return first.x < second.x + second.width && second.x < first.x + first.width && first.y < second.y + second.height && second.y < first.y + first.height;
        }

        function test_code_is_large_enough_and_keeps_its_quiet_zone_data(): var {
            return [
                {
                    "tag": "landscape, usual code",
                    "width": 587,
                    "height": 543,
                    "size": 33,
                    "atLeast": 9
                },
                {
                    "tag": "portrait, usual code",
                    "width": 543,
                    "height": 641,
                    "size": 33,
                    "atLeast": 9
                },
                {
                    "tag": "landscape, largest code",
                    "width": 587,
                    "height": 543,
                    "size": 61,
                    "atLeast": 6
                },
                {
                    "tag": "portrait, largest code",
                    "width": 543,
                    "height": 641,
                    "size": 61,
                    "atLeast": 6
                }
            ];
        }

        function test_code_is_large_enough_and_keeps_its_quiet_zone(view: var) {
            const code = findChild(detail, "code");
            Frame.Device.pixelScale = samples.deviceScale;
            detail.width = view.width;
            detail.height = view.height;
            detail.content = samples.network({}, view.size);
            settle();
            verify(code.valid && code.readable && code.visible);
            compare(code.modules, view.size);
            verify(code.modulePixels >= view.atLeast, code.modulePixels + " screen pixels per module");
            // The light surface is the code and four light modules on every side, nothing more.
            const box = surfaceBox();
            fuzzyCompare(box.width * samples.deviceScale, (view.size + 8) * code.modulePixels, 0.01);
            fuzzyCompare(box.height, box.width, 0.01);
            const first = findChild(code, "surface").children[0];
            fuzzyCompare(first.width / code.moduleSize, Math.round(first.width / code.moduleSize), 0.001);
            verify(first.x >= 4 * code.moduleSize - 0.001 && first.y >= 4 * code.moduleSize - 0.001);
            // Next to the words it begins where the title does, to the pixel.
            if (view.width > view.height)
                verify(Math.abs(box.x - Frame.Style.largeViewPaddingLeft) * samples.deviceScale < 1, "left edge at " + box.x);
            // It lies within the padding of the view, and no text touches it.
            verify(box.x >= Frame.Style.largeViewPaddingLeft - 1 && box.x + box.width <= detail.width - Frame.Style.largeViewPaddingRight + 1);
            verify(box.y > Frame.Style.largeViewPaddingTop && box.y + box.height <= detail.height - Frame.Style.largeViewPaddingBottom + 1);
            for (const text of textBoxes(detail))
                verify(!overlap(text.rect, box), text.item.text + " lies on the code");
        }

        function test_fullest_view_still_shows_a_readable_code_data(): var {
            return [
                {
                    "tag": "landscape, device",
                    "width": 587,
                    "height": 543,
                    "scale": samples.deviceScale
                },
                {
                    "tag": "portrait, device",
                    "width": 543,
                    "height": 641,
                    "scale": samples.deviceScale
                },
                {
                    "tag": "portrait, one pixel per point",
                    "width": 543,
                    "height": 641,
                    "scale": 1
                }
            ];
        }

        function test_fullest_view_still_shows_a_readable_code(view: var) {
            const code = findChild(detail, "code");
            Frame.Device.pixelScale = view.scale;
            detail.width = view.width;
            detail.height = view.height;
            detail.content = samples.fullest;
            detail.settings = samples.fullestSettings;
            settle();
            verify(code.readable, code.modulePixels + " screen pixels per module");
            verify(texts(detail).includes(samples.longSecret));
            compare(layoutFaults(detail), []);
            const box = surfaceBox();
            for (const text of textBoxes(detail))
                verify(!overlap(text.rect, box), text.item.text + " lies on the code");
        }

        function test_matrix_that_is_no_code_gives_a_sentence_instead() {
            const content = samples.network({
                "password": samples.secret
            });
            content.qr.rows = ["0101", "1010"];
            detail.content = content;
            detail.settings = samples.chosen({
                "show_password": true,
                "greeting": "Willkommen"
            });
            verify(!findChild(detail, "code").visible);
            compare(texts(detail), ["Gäste-WLAN", "Gaeste-Beispiel", words.noCode]);
            compare(layoutFaults(detail), []);
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get_data(): var {
            return [
                {
                    "tag": "card in the stack, landscape",
                    "part": card,
                    "width": 259,
                    "height": 170
                },
                {
                    "tag": "card in the bar, portrait",
                    "part": card,
                    "width": 132,
                    "height": 220
                },
                {
                    "tag": "card, lowest",
                    "part": card,
                    "width": 255,
                    "height": 120
                },
                {
                    "tag": "card, narrow and low",
                    "part": card,
                    "width": 140,
                    "height": 120
                },
                {
                    "tag": "card alone in the bar, portrait",
                    "part": card,
                    "width": 495,
                    "height": 220
                },
                {
                    "tag": "card alone in the stack, landscape",
                    "part": card,
                    "width": 259,
                    "height": 511
                },
                {
                    "tag": "large view, landscape",
                    "part": detail,
                    "width": 587,
                    "height": 543
                },
                {
                    "tag": "large view, portrait",
                    "part": detail,
                    "width": 543,
                    "height": 641
                }
            ];
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get(size: var) {
            size.part.width = size.width;
            size.part.height = size.height;
            for (const content of [samples.network({}), samples.fullest]) {
                size.part.content = content;
                size.part.settings = samples.fullestSettings;
                compare(layoutFaults(size.part), []);
            }
        }
    }
}
