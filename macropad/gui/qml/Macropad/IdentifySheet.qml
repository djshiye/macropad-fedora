import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as C

// "Identify keys": press each physical control in turn so the on-screen pad matches the real one.
Sheet {
    id: root
    property var lastActive: ({ active: false, prompt: "", note: "", cells: [], step: 0, total: 9 })
    readonly property var st: backend.identify.active ? backend.identify : lastActive
    title: "Identify keys"
    preferredWidth: 440
    closePolicy: C.Popup.CloseOnEscape
    onOpened: if (backend.identify.active) lastActive = backend.identify
    onClosed: backend.cancelIdentify()
    Connections {
        target: backend
        function onIdentifyChanged() {
            const id = backend.identify
            if (id.active) root.lastActive = id
            else if (root.opened) root.close()
        }
    }

    function cellState(id) {
        const c = st.cells || []
        for (let i = 0; i < c.length; i++) if (c[i].id === id) return c[i].state
        return "todo"
    }
    component Cell: Rectangle {
        property string cid: ""
        property string label: ""
        readonly property string cstate: root.cellState(cid)
        width: 52; height: 40; radius: 9
        color: cstate === "current" ? Theme.accent : Theme.fill2
        opacity: cstate === "done" ? 0.45 : 1
        border.width: 1
        border.color: cstate === "current" ? "transparent" : Theme.hairline
        Behavior on color { ColorAnimation { duration: Theme.tMed } }
        Text {
            anchors.centerIn: parent
            text: parent.cstate === "done" ? "✓" : parent.label
            font.pixelSize: Theme.fsBody
            font.weight: Font.DemiBold
            color: parent.cstate === "current" ? Theme.accentFg : Theme.text
        }
    }

    ColumnLayout {
        width: parent.width
        spacing: 16
        Text {
            Layout.fillWidth: true
            text: root.st.prompt || ""
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: 19
            font.weight: Font.Bold
            color: Theme.text
        }
        Row {
            Layout.alignment: Qt.AlignHCenter
            spacing: 14
            Grid {
                columns: 3
                spacing: 6
                anchors.verticalCenter: parent.verticalCenter
                Repeater {
                    model: ["k1", "k2", "k3", "k4", "k5", "k6"]
                    delegate: Cell { required property int index; required property string modelData; cid: modelData; label: String(index + 1) }
                }
            }
            Column {
                spacing: 4
                Cell { cid: "wheel_left"; label: "⟲"; height: 30 }
                Cell { cid: "wheel_press"; label: "●"; height: 30 }
                Cell { cid: "wheel_right"; label: "⟳"; height: 30 }
            }
        }
        Text {
            Layout.fillWidth: true
            text: root.st.note || ""
            visible: text !== ""
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: Theme.fsCallout
            color: Theme.text2
        }
        Text {
            Layout.alignment: Qt.AlignHCenter
            text: "Step " + Math.min((root.st.step || 0) + 1, root.st.total || 9) + " of " + (root.st.total || 9)
            font.pixelSize: Theme.fsCaption
            font.weight: Font.DemiBold
            color: Theme.text3
        }
    }
    actions: [
        Btn { text: "Cancel"; onClicked: root.close() },
        Btn { text: "Skip (keep as is)"; onClicked: backend.skipIdentify() }
    ]
}
