import QtQuick

// A list for a Repeater that is computed from the state of the service. The state changes often
// (every plugin that fetched data) while such a list rarely does. `value` is replaced only when
// the content of `source` differs, so rows are not built anew under the finger.
QtObject {
    property var source: []
    property var value: []

    onSourceChanged: {
        if (JSON.stringify(source) !== JSON.stringify(value))
            value = source;
    }
}
