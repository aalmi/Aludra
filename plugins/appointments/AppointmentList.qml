pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Appointments below each other, from the top, each at its natural height. How many fit is worked
// out beforehand (`fitting`), because a row with its day above it is higher than one without.
RowList {
    id: root

    required property AppointmentsLook look
    required property AppointmentsWords words
    required property AppointmentsModel model
    required property var metrics
    property bool stacked: false
    // The first appointment and how many are shown.
    property int first: 0
    property int count: 0

    // How many appointments from `from` on fit into a height, at least one.
    function fitting(from: int, available: real): int {
        const rows = model.appointments;
        let used = 0;
        let fits = 0;
        for (let at = from; at < rows.length; at++) {
            used += heightOf(rows[at], at === from);
            if (used > available + 0.5 && fits > 0)
                break;
            fits += 1;
        }
        return fits;
    }

    function lineBox(font: var): real {
        return font.size * font.lineHeight;
    }

    // The height of a row, as AppointmentRow has it.
    function heightOf(row: var, leading: bool): real {
        const day = !leading && !row.heading ? 0 : lineBox(metrics.fontDay) + (leading ? 0 : metrics.dayTop);
        const second = metrics.lines || (stacked && words.shortTime(row, model.today) !== "");
        return day + lineBox(metrics.fontTitle) + (second ? lineBox(metrics.fontLine) : 0) + 2 * metrics.padding;
    }

    natural: true
    separated: false

    Repeater {
        model: root.model.from(root.first, root.count)

        AppointmentRow {
            required property var modelData
            required property int index

            metrics: root.metrics
            stacked: root.stacked
            leading: index === 0
            day: modelData.heading ? Texts.relativeDay(modelData.dayMs, root.model.today) : ""
            barColor: modelData.color
            title: root.words.name(modelData)
            line: root.words.line(modelData, root.model.today, root.model.calendars.length > 1)
            value: root.metrics.lines ? root.words.time(modelData, root.model.today) : root.words.shortTime(modelData, root.model.today)
            valueLine: root.metrics.lines ? root.words.end(modelData) : ""
        }
    }
}
