.pragma library

// The requests under way that have not been delivered: [{xhr, deliver}].
let pending = [];

// One asynchronous request to the service. `body` is sent as JSON (null: no body).
// `done(error, object, status)` is called exactly once unless the request is given up with
// `abort()` of the returned object: `error` is null or a short reason for the log, `object` the
// parsed JSON answer (also for an error answer of the service, which carries a sentence for the
// user) or null. An answer "304 not modified" is no error and has no object. Answers above
// `maxChars` are rejected.
// Not the XMLHttpRequest itself: its `abort()` reports the request as finished without an answer,
// at once, so whoever gave it up was told "no answer" (and a page that was being closed said
// "not saved").
// Every request ends: the network gives up on an answer that does not come (time limit per route,
// display/src/network_guard.cpp). Its end can still be lost: the watchdog of the display aborts
// the JavaScript that runs in the same pass of the event loop as a blocking display part
// (src/script_watchdog.h), and that may be the handler of this answer. deliverLost() then hands
// it on later.
function request(method, url, body, maxChars, done) {
    const xhr = new XMLHttpRequest();
    const entry = {
        "xhr": xhr,
        "deliver": function () {
            pending = pending.filter(other => other !== entry);
            deliver(xhr, maxChars, done);
        }
    };
    xhr.onreadystatechange = function () {
        if (xhr.readyState === XMLHttpRequest.DONE && pending.includes(entry))
            entry.deliver();
    };
    xhr.open(method, url);
    pending.push(entry);
    if (body === null) {
        xhr.send();
    } else {
        xhr.setRequestHeader("Content-Type", "application/json");
        xhr.send(JSON.stringify(body));
    }
    return {
        "abort": function () {
            pending = pending.filter(other => other !== entry);
            xhr.abort();
        }
    };
}

// Hands on the answers that have ended without being delivered (see request()). Called at the
// regular pace of the state sync (ServiceState.qml): a lost answer arrives a few seconds late
// instead of never.
function deliverLost() {
    for (const entry of pending.filter(candidate => candidate.xhr.readyState === XMLHttpRequest.DONE))
        entry.deliver();
}

function deliver(xhr, maxChars, done) {
    if (xhr.status === 304) {
        done(null, null, xhr.status);
        return;
    }
    if (xhr.responseText.length > maxChars) {
        done("answer too large", null, xhr.status);
        return;
    }
    let object = null;
    try {
        object = JSON.parse(xhr.responseText);
    } catch (error) {
        done(xhr.status === 0 ? "no answer" : "status " + xhr.status + ", not JSON: " + error, null, xhr.status);
        return;
    }
    done(xhr.status === 200 ? null : "status " + xhr.status, object, xhr.status);
}
