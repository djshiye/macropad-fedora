import QtQuick
import QtQuick.Layouts

// "Press a shortcut": captures the next key combination. Esc (without modifiers) cancels.
Sheet {
    id: root
    property var done: null
    property string held: ""
    property int loneModScan: 0
    title: "Press a shortcut"
    body: "Press any key combination (or tap a lone modifier like Super). Esc cancels."
    preferredWidth: 380
    onOpened: { held = ""; loneModScan = 0; catcher.forceActiveFocus() }
    onClosed: { done = null; loneModScan = 0 }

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
            if (e.key === Qt.Key_Escape && !(e.modifiers & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier | Qt.MetaModifier))) {
                root.close()
                return
            }
            const combo = backend.comboFromKey(e.nativeScanCode, e.modifiers)
            if (combo === "") {
                root.loneModScan = e.nativeScanCode
                root.held = root.modsText(e.modifiers)
                return
            }
            root.loneModScan = 0
            const cb = root.done
            root.close()
            if (cb) cb(combo)
        }
        Keys.onReleased: (e) => {
            e.accepted = true
            if (root.loneModScan !== 0 && e.nativeScanCode === root.loneModScan) {
                const mod = backend.comboFromModifier(e.nativeScanCode)
                root.loneModScan = 0
                if (mod !== "") {
                    const cb = root.done
                    root.close()
                    if (cb) cb(mod)
                    return
                }
            }
            root.held = root.modsText(e.modifiers & ~0)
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
    actions: [ Btn { text: "Cancel"; onClicked: root.close() } ]
}
