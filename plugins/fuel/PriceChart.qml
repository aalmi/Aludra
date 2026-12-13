pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The course of a price over the last 24 hours as a coloured area under a strong line of steps
// (a price holds until it jumps): a few hours below and "Jetzt" at the right end, the highest and
// the lowest price named at the line, now as a glowing dot with the price in a bubble, and below
// all what it shows ("Spreetank, letzte 24 Stunden"). Behind the curve a fixed scale of colours
// over the height, green at the lowest price of the window and red at the highest, which the
// curve cuts out. The line, the dot and the bubble in the colour of their price. Drawn anew only
// when the steps or the minute change.
Item {
    id: root

    required property FuelLook look
    required property FuelWords words
    // Steps {at, price} of FuelModel.course from `from` to `until` (ms since 1970).
    property var steps: []
    property real from: 0
    property real until: 0
    property string caption: ""

    readonly property var prices: steps.map(step => step.price)
    readonly property real highest: prices.length > 0 ? Math.max(...prices) : NaN
    readonly property real lowest: prices.length > 0 ? Math.min(...prices) : NaN
    // The prices widened to the least span around their middle.
    readonly property real span: Math.max(look.chartMinSpan, highest - lowest)
    readonly property real spanLow: (highest + lowest - span) / 2
    readonly property real spanHigh: spanLow + span
    // Each step with its end: {at, until, price}.
    readonly property var blocks: steps.map((step, position) => ({
                "at": step.at,
                "until": position + 1 < steps.length ? steps[position + 1].at : until,
                "price": step.price
            }))
    // The highest and the lowest step, each only if the window had more than one price, not the
    // one of now, which the bubble names. The latest of equal ones.
    readonly property var high: extreme(highest, true)
    readonly property var low: extreme(lowest, false)
    readonly property var points: {
        const found = [];
        blocks.forEach(block => {
            found.push(Qt.point(axes.xOf(block.at), axes.yOf(block.price)));
            found.push(Qt.point(axes.xOf(block.until), axes.yOf(block.price)));
        });
        return found;
    }
    readonly property point end: points.length > 0 ? points[points.length - 1] : Qt.point(0, 0)
    // The colour of the price of now.
    readonly property color nowTone: steps.length > 0 ? tone(steps[steps.length - 1].price) : Style.colorTextPrimary
    // A colour per stretch of the line: a step in the colour of its price, the jump after it in
    // the colour of the price it jumps to.
    readonly property var stretchColors: {
        const found = [];
        blocks.forEach((block, index) => {
            found.push(tone(block.price));
            if (index + 1 < blocks.length)
                found.push(tone(blocks[index + 1].price));
        });
        return found;
    }
    // The scale behind the curve, from the top of the plot to its bottom: the colour of the
    // highest price at its height and above, the scale down to the lowest price, then fading.
    readonly property var scale: {
        if (isNaN(highest))
            return [];
        const strength = look.areaStrength;
        const top = axes.yOf(highest) / Math.max(1, axes.plotHeight);
        const bottom = axes.yOf(lowest) / Math.max(1, axes.plotHeight);
        const found = [
            {
                "position": 0,
                "color": Qt.alpha(tone(highest), strength)
            }
        ];
        look.priceScale.slice().reverse().forEach(stop => found.push({
                "position": top + (bottom - top) * (1 - stop.at),
                "color": Qt.alpha(highest > lowest ? stop.color : tone(lowest), strength * (look.areaStrengthLow + (1 - look.areaStrengthLow) * stop.at))
            }));
        found.push({
            "position": 1,
            "color": Qt.alpha(tone(lowest), strength * look.areaStrengthBottom)
        });
        return found;
    }

    function tone(price: real): color {
        return look.tone(price, lowest, highest);
    }

    function extreme(price: real, above: bool): var {
        if (isNaN(price) || highest === lowest)
            return null;
        const found = blocks.filter(block => block.price === price);
        const last = found[found.length - 1];
        return last === undefined || last.until >= until ? null : Object.assign({
            "above": above
        }, last);
    }

    // The hours named below: every few hours, none too close to the start, then "Jetzt", which
    // the scale keeps where an hour would come too close to it (ChartAxes leaves that hour out).
    function hours(): var {
        const step = look.chartHourStep;
        const clearance = (until - from) * look.chartHourClearance / Math.max(1, axes.plotWidth);
        const start = new Date(from);
        const found = [];
        for (let day = 0; day <= 1; day++) {
            for (let hour = 0; hour < 24; hour += step) {
                const at = new Date(start.getFullYear(), start.getMonth(), start.getDate() + day, hour).getTime();
                if (at > from + clearance && at < until)
                    found.push({
                        "at": at,
                        "text": words.chartHour(at)
                    });
            }
        }
        return found.concat([
            {
                "at": until,
                "text": words.chartNow,
                "keep": true
            }
        ]);
    }

    ChartAxes {
        id: axes

        objectName: "axes"
        // Time runs from left to right in every language: the chart does not mirror.
        LayoutMirroring.enabled: false
        LayoutMirroring.childrenInherit: true
        width: parent.width
        height: parent.height - captionLabel.height - root.look.chartCaptionTop
        xFrom: root.from
        xTo: root.until
        // Room above the highest price for the bubble, below the lowest for its name.
        yHigh: root.spanHigh + root.span * root.look.chartRoomAbove / Math.max(1, plotHeight - root.look.chartRoomAbove - root.look.chartRoomBelow)
        yLow: root.spanLow - root.span * root.look.chartRoomBelow / Math.max(1, plotHeight - root.look.chartRoomAbove - root.look.chartRoomBelow)
        xLines: false
        labelStyle: root.look.fontChartHour
        xTicks: root.steps.length > 0 ? root.hours() : []

        ChartArea {
            objectName: "area"
            anchors.fill: parent
            points: root.points
            scale: root.scale
        }

        ChartLine {
            objectName: "line"
            anchors.fill: parent
            points: root.points
            colors: root.stretchColors
            color: root.nowTone
            thickness: Style.chartAreaLineWidth
        }

        Repeater {
            model: [root.high, root.low].filter(mark => mark !== null)

            PriceMark {
                required property var modelData
                readonly property real middle: (axes.xOf(modelData.at) + axes.xOf(modelData.until)) / 2
                readonly property rect bubble: Qt.rect(pin.x + pin.bubbleRect.x, pin.y + pin.bubbleRect.y, pin.bubbleRect.width, pin.bubbleRect.height)

                objectName: modelData.above ? "high" : "low"
                // Left out where it would lie under the bubble of now.
                visible: !(x < bubble.x + bubble.width && x + width > bubble.x && y < bubble.y + bubble.height && y + height > bubble.y)
                look: root.look
                words: root.words
                x: Math.max(0, Math.min(axes.plotWidth - width, middle - width / 2))
                y: axes.yOf(modelData.price) + (modelData.above ? -root.look.markGap - height : root.look.markGap)
                prefix: modelData.above ? root.words.chartHigh : root.words.chartLow
                value: modelData.price
                // The name of the lowest price lies on the area: a field in the colour of the
                // surface keeps its contrast.
                backing: Style.colorSurface
            }
        }

        ChartPin {
            id: pin

            objectName: "pin"
            visible: root.points.length > 0
            x: root.end.x
            y: root.end.y
            color: root.nowTone

            FuelPrice {
                anchors.verticalCenter: parent.verticalCenter
                look: root.look
                words: root.words
                value: root.steps.length > 0 ? root.steps[root.steps.length - 1].price : NaN
                textStyle: Style.fontChartPin
                raisedStyle: root.look.fontChartPinRaised
                color: Style.colorOnChartPin
            }
        }
    }

    Label {
        id: captionLabel

        anchors.bottom: parent.bottom
        width: parent.width
        elide: Text.ElideRight
        text: root.caption
        textStyle: root.look.fontChartCaption
        color: Style.colorTextSecondary
    }
}
