import QtQuick
import Frame
import ".."

// The question box as the pages of the settings use it: `ask()` puts a question with what
// happens on "yes". Without an answer it closes by itself. `announce()` leaves only a title
// standing (the device is going down).
ConfirmDialog {
    id: root

    property var action: null

    // `question`: {title, text, confirm, destructive (default true)}. `action()` runs on "yes".
    function ask(question: var, action: var) {
        title = question.title;
        text = question.text ?? "";
        confirmLabel = question.confirm;
        destructive = question.destructive ?? true;
        answerable = true;
        root.action = action;
        show(Style.timeoutDialog);
    }

    function announce(title: string) {
        root.title = title;
        text = "";
        answerable = false;
        action = null;
        show(Style.timeoutDialogAfterConfirm);
    }

    function show(forMs: int) {
        timeout.interval = forMs;
        timeout.restart();
        open = true;
    }

    function close() {
        open = false;
        action = null;
        timeout.stop();
    }

    onCancelled: close()
    onConfirmed: {
        const wanted = action;
        close();
        if (wanted !== null)
            wanted();
    }

    Timer {
        id: timeout

        onTriggered: root.close()
    }
}
