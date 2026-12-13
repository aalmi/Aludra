pragma ComponentBehavior: Bound
import QtQuick

// The on-screen keyboard. It is there while a field is active
// (InputFocus) and writes to that field. A key acts the moment a finger comes down. Every finger
// counts on its own, so quick typing with two hands loses no key. A character key held a moment
// shows its variants (Texts.keyboardVariants) above it: the finger slides to one, and lifting it
// there puts that one in place of the sign typed when it came down. Lifting it far from the row
// takes that sign back. A layer is built when it is first needed and kept.
Item {
    id: root

    readonly property InputField field: InputFocus.field
    readonly property bool shown: field !== null
    // "own" (letters of the language, where it has its own), "lower", "upper" or "symbols"
    property string layerName: layout.firstLetters
    // The letters the key of the symbols leads back to: "own" or "lower".
    property string letters: layout.firstLetters
    // Keys under a finger right now: touch point -> id of the key.
    property var held: ({})
    readonly property var heldIds: Object.values(held)
    readonly property var keys: layout.keys(layout.layers.includes(layerName) ? layerName : layout.firstLetters)
    readonly property alias layout: layout
    // The finger that holds the backspace key, or -1.
    property int repeatPoint: -1
    // The row of variants over a held key (KeyboardLayout.variantRow, with `point` and `key`),
    // or null, and the place of the sign the finger points at in it (-1: none).
    property var variants: null
    property int chosen: -1
    // Counts what the keys did: a row of variants only offers to change the sign its key typed
    // last, not one another finger typed after it.
    property int acted: 0

    function down(point: int, x: real, y: real) {
        const key = layout.keyAt(keys, x, y);
        if (key === null || field === null)
            return;
        Device.touched();
        held = Object.assign({}, held, {
            [point]: key.id
        });
        if (key.kind === "backspace") {
            repeatPoint = point;
            repeat.interval = Style.holdRepeatDelay;
            repeat.restart();
        }
        act(key);
        if (key.kind === "character" && variants === null && layout.variantsOf(key.text).length > 0) {
            hold.point = point;
            hold.key = key;
            hold.acted = acted;
            hold.restart();
        }
    }

    function up(point: int) {
        const rest = Object.assign({}, held);
        delete rest[point];
        held = rest;
        if (point === repeatPoint) {
            repeatPoint = -1;
            repeat.stop();
        }
        if (point === hold.point)
            hold.stop();
        if (variants !== null && variants.point === point)
            choose();
    }

    // A key held long enough shows its variants, unless another key acted since it typed.
    function offer() {
        if (acted !== hold.acted || !(hold.point in held))
            return;
        const row = layout.variantRow(hold.key, Texts.rightToLeft);
        chosen = row.base;
        variants = Object.assign(row, {
            "point": hold.point,
            "key": hold.key
        });
    }

    // A finger that moves: over a row of variants it points at a sign. One that leaves its key
    // before the row is there wants none.
    function move(point: int, x: real, y: real) {
        if (variants !== null && variants.point === point) {
            chosen = layout.variantAt(variants, variants.key, x, y);
            return;
        }
        const key = hold.key;
        if (hold.running && hold.point === point && (x < key.x || x > key.x + key.width || y < key.y || y > key.y + key.height))
            hold.stop();
    }

    // The finger of a row of variants lifts: the sign it points at takes the place of the one
    // its key typed when it came down. Lifted away from the row, that one goes again.
    function choose() {
        const row = variants;
        variants = null;
        if (chosen === row.base || field === null)
            return;
        field.backspace();
        if (chosen >= 0)
            field.insert(row.signs[chosen]);
        else if (row.key.id.startsWith("upper"))
            layerName = "upper";
    }

    // Forgets every finger that is not on the keyboard any more, however it left.
    function keep(points: var) {
        for (const point in held) {
            if (!points.includes(Number(point)))
                up(Number(point));
        }
    }

    function act(key: var) {
        const kind = key.kind;
        acted += 1;
        if (kind === "character" || kind === "space") {
            field.insert(kind === "space" ? " " : key.text);
            // Capitals hold for one character.
            if (layerName === "upper")
                layerName = "lower";
        } else if (kind === "backspace") {
            field.backspace();
        } else if (kind === "shift") {
            layerName = layerName === "upper" ? "lower" : "upper";
        } else if (kind === "layer") {
            layerName = layerName === "symbols" ? letters : "symbols";
        } else if (kind === "script") {
            letters = letters === "own" ? "lower" : "own";
            layerName = letters;
        } else {
            finish(kind === "action");
        }
    }

    // Puts the keyboard away. With `submit` the field then does what its blue key stands for.
    function finish(submit: bool) {
        const target = field;
        InputFocus.field = null;
        if (submit)
            target.submitted();
    }

    // The keys lie as on a keyboard of the language, also where the picture is mirrored.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true
    implicitHeight: layout.height
    height: implicitHeight
    visible: shown
    onShownChanged: {
        held = {};
        repeat.stop();
        hold.stop();
        variants = null;
        letters = layout.firstLetters;
        layerName = letters;
        if (shown)
            appear.restart();
    }

    KeyboardLayout {
        id: layout

        width: root.width
        address: root.field?.address ?? false
        // Another language may not have the layer in use (Arabic `own`): back to its letters.
        onFirstLettersChanged: {
            root.letters = firstLetters;
            root.layerName = firstLetters;
        }
    }

    Timer {
        id: repeat

        repeat: true
        onTriggered: {
            interval = Style.holdRepeatKey;
            root.field?.backspace();
        }
    }

    // A character key held this long shows its variants (offer).
    Timer {
        id: hold

        property int point: -1
        property var key: null
        property int acted: 0

        interval: Style.keyVariantsDelay
        onTriggered: root.offer()
    }

    // Appears softly from a little below. Disappears at once.
    ParallelAnimation {
        id: appear

        NumberAnimation {
            target: root
            property: "opacity"
            from: 0
            to: 1
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }

        NumberAnimation {
            target: shift
            property: "y"
            from: root.height * Style.keyboardEnterOffsetRatio
            to: 0
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    transform: Translate {
        id: shift
    }

    Rectangle {
        anchors.fill: parent
        color: Style.colorSurface

        Rectangle {
            width: parent.width
            height: Style.lineWidth
            color: Style.colorKeyboardLine
        }
    }

    Repeater {
        model: layout.layers

        Loader {
            id: sheet

            required property string modelData
            readonly property bool current: root.layerName === modelData
            property bool needed: false

            anchors.fill: parent
            active: needed
            visible: current
            onCurrentChanged: needed = needed || current
            Component.onCompleted: needed = current

            sourceComponent: Item {
                Repeater {
                    model: layout.keys(sheet.modelData)

                    KeyCap {
                        required property var modelData

                        key: modelData
                        down: root.heldIds.includes(modelData.id)
                        lit: modelData.kind === "shift" && root.layerName === "upper"
                        actionLabel: root.field?.actionLabel ?? ""
                    }
                }
            }
        }
    }

    // The variants of a held key in a row above it, the one the finger points at in blue. Drawn
    // above the keys. Over the top row it reaches above the keyboard.
    Item {
        id: variantRow

        readonly property var row: root.variants

        visible: row !== null
        x: row?.x ?? 0
        y: row?.y ?? 0
        z: 1
        width: row?.width ?? 0
        height: row?.height ?? 0

        Rectangle {
            y: Style.keyShadowOffset
            width: parent.width
            height: parent.height
            radius: Style.radiusKeyVariants
            color: Style.colorKeyShadow
        }

        Rectangle {
            anchors.fill: parent
            radius: Style.radiusKeyVariants
            color: Style.colorKey
        }

        Repeater {
            model: variantRow.row?.signs ?? []

            Rectangle {
                id: variant

                required property int index
                required property string modelData

                objectName: "variant:" + modelData
                x: Style.keyVariantsPadding + index * (variantRow.row?.cell ?? 0)
                y: Style.keyVariantsPadding
                width: variantRow.row?.cell ?? 0
                height: Style.keyHeight
                radius: Style.radiusKey
                color: index === root.chosen ? Style.colorAccent : "transparent"

                Label {
                    anchors.centerIn: parent
                    text: variant.modelData
                    textStyle: Style.fontKey
                    tabularDigits: false
                }
            }
        }
    }

    MultiPointTouchArea {
        anchors.fill: parent
        maximumTouchPoints: 10
        onPressed: points => {
            for (const point of points)
                root.down(point.pointId, point.x, point.y);
        }
        onUpdated: points => {
            for (const point of points)
                root.move(point.pointId, point.x, point.y);
        }
        onReleased: points => {
            for (const point of points)
                root.up(point.pointId);
        }
        onCanceled: points => {
            for (const point of points)
                root.up(point.pointId);
        }
        onTouchUpdated: points => root.keep(points.map(point => point.pointId))
    }
}
