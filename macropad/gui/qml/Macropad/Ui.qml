pragma Singleton
import QtQuick

// App-wide requests that the window answers with one of its dialogs.
QtObject {
    signal recordShortcut(var done)            // done(combo)
    signal pickApp(string current, var done)   // done(appId)
    signal pickFile(var done)                  // done(path)
    signal pickFolder(string start, var done)  // done(path)
    signal toast(string text)
}
