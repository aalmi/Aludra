pragma Singleton
import QtQuick

// Which field the on-screen keyboard writes to. There is one keyboard, so there is one such field.
// Null means the keyboard is away.
QtObject {
    id: root

    property InputField field: null

    // Takes the keyboard away from `field` if it has it.
    function release(field: InputField) {
        if (root.field === field)
            root.field = null;
    }
}
