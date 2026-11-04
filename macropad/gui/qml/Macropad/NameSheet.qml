import QtQuick
import QtQuick.Layouts

// Asks for a name (New layer / Rename layer). accepted(name) on OK or Enter.
Sheet {
    id: root
    property string initial: ""
    property string okText: "OK"
    signal accepted(string name)
    preferredWidth: 380
    onOpened: { field.text = initial; field.selectAll(); field.forceActiveFocus() }
    function accept() {
        const v = field.text.trim()
        if (v === "") return
        close()
        accepted(v)
    }

    Field {
        id: field
        width: parent.width
        onAccepted: root.accept()
    }
    actions: [
        Btn { text: "Cancel"; onClicked: root.close() },
        Btn { kind: "accent"; text: root.okText; enabled: field.text.trim() !== ""; onClicked: root.accept() }
    ]
}
