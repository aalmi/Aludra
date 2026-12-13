// What the start program and the test program do alike before any QML is loaded.
#pragma once

#include "options.h"

#include <QStringList>

class QQmlEngine;

namespace frame {

// Limits what QML can reach (on the network the service, of the files the program, Qt and
// plugin directories, plus `extraDirectories`) and makes the module `Frame` importable.
void prepareEngine(QQmlEngine &engine, const Options &options,
                   const QStringList &extraDirectories = {});

// Settings of the application that the surface relies on. Call once the application exists.
void prepareApplication();

// Logs what was wrong with the environment (Options::problems) and what is used.
void logOptions(const Options &options);

} // namespace frame
