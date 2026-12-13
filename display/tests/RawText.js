.pragma library

// A plain request for the checks of the guards: `done(text)` gets what came back, without
// parsing it. Qt refuses some requests without ever finishing them: then `done` is not called.
function get(url, done) {
    const request = new XMLHttpRequest();
    request.onreadystatechange = function () {
        if (request.readyState === XMLHttpRequest.DONE)
            done(request.responseText);
    };
    request.open("GET", url);
    request.send();
}
