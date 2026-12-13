import QtQuick

// The time of the device, renewed once per `period` (a second, a minute) just after the period
// began. `now` only changes when a new period has begun, so bindings on it cost nothing in between.
// Rests while not `active`.
Timer {
    id: root

    property int period: 1000
    property bool active: false
    // Start of the current period in ms since 1970.
    property double now: currentPeriod()

    function currentPeriod(): double {
        const time = Device.now();
        return time - time % period;
    }

    function renew() {
        now = currentPeriod();
        interval = period - Device.now() % period + Style.clockTickDelay;
        if (active)
            restart();
    }

    running: active
    onActiveChanged: renew()
    onPeriodChanged: renew()
    onTriggered: renew()
    Component.onCompleted: renew()
}
