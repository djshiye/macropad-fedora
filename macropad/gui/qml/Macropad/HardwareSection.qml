import QtQuick
import QtQuick.Layouts

// "Pad hardware", folded away: the key's signal (with Re-detect) and the pad's own memory
// (stored entry, Factory default, Store on pad).
ColumnLayout {
    id: root
    property var editor: ({})
    property var hw: backend.hardware
    readonly property bool isShortcut: editor.type === "shortcut"
    signal confirmWrite(bool factoryDefault)
    spacing: 0

    Disclosure {
        Layout.fillWidth: true
        text: "Pad hardware"
        meta: "Sends " + (root.editor.signature || "") + (root.isShortcut && root.hw.state === "ok" ? " · can be stored on the pad" : "")
        expanded: backend.hardwareOpen
        onClicked: backend.hardwareOpen = !backend.hardwareOpen
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.topMargin: 6
        visible: backend.hardwareOpen
        spacing: 0

        SettingRow {
            Layout.fillWidth: true
            divider: false
            title: "Signal: " + (root.editor.signature || "")
            description: "How the app recognises this key. It is intercepted, so only the action above runs."
            Btn { text: "Re-detect"; iconName: "refresh"; onClicked: backend.relearn() }
        }
        SettingRow {
            Layout.fillWidth: true
            visible: root.hw.state === "loading"
            title: "Reading the pad's memory…"
        }
        SettingRow {
            Layout.fillWidth: true
            visible: root.hw.state === "unreachable"
            title: "Pad memory not reachable"
            description: root.hw.message || ""
        }
        SettingRow {
            Layout.fillWidth: true
            visible: root.hw.state === "nomatch"
            title: "Couldn't match this key to the pad's memory"
            description: "Use “Identify keys” first."
        }
        SettingRow {
            Layout.fillWidth: true
            visible: root.hw.state === "ok"
            title: "Stored in the pad's memory"
            description: root.hw.stored || ""
            Btn { text: "Factory default"; iconName: "reset"; onClicked: root.confirmWrite(true) }
        }
        SettingRow {
            id: store
            readonly property var st: (backend.hardwareOpen && root.hw.state === "ok" && root.isShortcut)
                ? backend.storeState(backend.revision)
                : ({ title: "", subtitle: "", ok: false })
            Layout.fillWidth: true
            visible: root.hw.state === "ok" && root.isShortcut
            title: st.title
            description: st.subtitle
            Btn { kind: "accent"; text: "Store on pad"; iconName: "chip"; enabled: store.st.ok; onClicked: root.confirmWrite(false) }
        }
        SettingRow {
            Layout.fillWidth: true
            visible: root.hw.state === "ok" && !root.isShortcut && root.editor.type !== "passthrough"
            title: "A shortcut stored on the pad works on any computer, without this app"
            description: "Only keyboard shortcuts and media keys can be stored. Commands, apps, text and layers need the background service."
        }
    }
}
