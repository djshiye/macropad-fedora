import QtQuick
import QtQuick.Layouts

// "Press a shortcut": captures the next key combination. Esc (without modifiers) cancels.
Sheet {
    id: root
    property var done: null
    property string held: ""
    property var pressedMods: []
    property bool chordDirty: false
    title: "Press a shortcut"
    body: "Press any key combination (or tap a lone modifier like Super). Esc cancels."
    preferredWidth: 380
    onOpened: { held = ""; pressedMods = []; chordDirty = false; catcher.forceActiveFocus() }
    onClosed: { done = null; pressedMods = []; chordDirty = false }

    function modsText(m) {
        const parts = []
        if (m & Qt.ControlModifier) parts.push("Ctrl")
        if (m & Qt.ShiftModifier) parts.push("Shift")
        if (m & Qt.AltModifier) parts.push("Alt")
        if (m & Qt.MetaModifier) parts.push("Super")
        return parts.join(" + ")
    }

    Item {
        id: catcher
        width: parent.width
        height: 64
        focus: true
        Keys.onShortcutOverride: (e) => e.accepted = true      // no app shortcut may steal the press
        Keys.onPressed: (e) => {
            e.accepted = true
            if (e.isAutoRepeat)
                return
            if (e.key === Qt.Key_Escape && !(e.modifiers & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier | Qt.MetaModifier))) {
                root.close()
                return
            }
            const combo = backend.comboFromKey(e.nativeScanCode, e.modifiers)
            if (combo === "") {
                if (root.pressedMods.indexOf(e.nativeScanCode) === -1)
                    root.pressedMods = root.pressedMods.concat([e.nativeScanCode])
                if (root.pressedMods.length > 1)
                    root.chordDirty = true
                root.held = root.modsText(e.modifiers)
                return
            }
            root.pressedMods = []
            root.chordDirty = false
            const cb = root.done
            root.close()
            if (cb) cb(combo)
        }
        Keys.onReleased: (e) => {
            e.accepted = true
            const hadMods = root.pressedMods.length > 0
            root.pressedMods = root.pressedMods.filter(function (sc) { return sc !== e.nativeScanCode })
            if (hadMods && !root.chordDirty && root.pressedMods.length === 0) {
                const mod = backend.comboFromModifier(e.nativeScanCode)
                if (mod !== "") {
                    const cb = root.done
                    root.close()
                    if (cb) cb(mod)
                    return
                }
            }
            if (root.pressedMods.length === 0)
                root.chordDirty = false
            root.held = root.modsText(e.modifiers)
        }
        Rectangle {
            anchors.fill: parent
            radius: 14
            color: Theme.fill
            border.width: 1
            border.color: Theme.alpha(Theme.accent, 0.6)
            Row {
                anchors.centerIn: parent
                spacing: 10
                Icon { anchors.verticalCenter: parent.verticalCenter; name: "keyboard"; size: 20; color: Theme.accentText }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.held !== "" ? root.held + " + …" : "Waiting for keys…"
                    font.pixelSize: Theme.fsHeadline
                    font.weight: Font.DemiBold
                    color: root.held !== "" ? Theme.text : Theme.text2
                }
            }
        }
    }
    actions: [ Btn { text: "Cancel"; focusPolicy: Qt.NoFocus; onClicked: root.close() } ]
}
