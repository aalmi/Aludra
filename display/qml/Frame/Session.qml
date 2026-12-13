import QtQuick

// What the card and the large view of one plugin share (for example which news item is showing).
// The frame creates one per plugin. It lives until the plugin is switched off.
QtObject {
    // Read with `session.values.<key>`. Replaced as a whole on every change, so bindings follow.
    property var values: ({})

    function set(key: string, value: var) {
        if (values[key] === value)
            return;
        const next = Object.assign({}, values);
        next[key] = value;
        values = next;
    }
}
