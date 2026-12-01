import QtQuick
import QtQuick.Layouts

// The left-hand card: the current layer, whether it is active, and the pad replica.
Card {
    id: root
    signal renameLayer()
    signal deleteLayer()
    readonly property var cur: backend.layers[backend.layerIndex] || ({ name: "", active: false })
    readonly property real k: Math.min(1, Math.max(0.62, (width - 2 * padX) / 494))
    implicitHeight: col.implicitHeight + padTop + padBottom

    ColumnLayout {
        id: col
        width: parent.width
        spacing: 0

        CardHead {
            Layout.fillWidth: true
            icon: "layers"
            title: root.cur.name
            subtitle: !backend.statusKnown ? "Connecting to the service…"
                      : !backend.daemonRunning ? "Service not running"
                      : root.cur.active ? "Active on the pad" : "Not the pad's active layer"
            Rectangle {
                visible: root.cur.active
                Layout.preferredHeight: 26
                Layout.preferredWidth: activeRow.implicitWidth + 22
                radius: 13
                color: Theme.alpha(Theme.ok, 0.14)
                Row {
                    id: activeRow
                    anchors.centerIn: parent
                    spacing: 7
                    Rectangle { width: 7; height: 7; radius: 3.5; color: Theme.ok; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: "Active"; font.pixelSize: Theme.fsCallout; font.weight: Font.DemiBold; color: Theme.ok; anchors.verticalCenter: parent.verticalCenter }
                }
            }
            Btn {
                visible: backend.daemonRunning && backend.statusKnown && !root.cur.active
                small: true
                text: "Make active"
                onClicked: backend.makeActive()
            }
            Btn {
                id: more
                kind: "plain"
                iconName: "more"
                tip: "More layer options"
                onClicked: layerMenu.opened ? layerMenu.close() : layerMenu.open()
                Popover {
                    id: layerMenu
                    x: more.width - width
                    y: more.height + 6
                    width: 220
                    onOpened: renameItem.forceActiveFocus()
                    contentItem: Column {
                        MenuItem {
                            id: renameItem
                            width: parent.width
                            text: "Rename layer…"
                            iconName: "pencil"
                            highlighted: activeFocus
                            KeyNavigation.down: deleteItem.enabled ? deleteItem : null
                            onClicked: { layerMenu.close(); root.renameLayer() }
                        }
                        MenuSep { width: parent.width }
                        MenuItem {
                            id: deleteItem
                            width: parent.width
                            text: "Delete layer…"
                            iconName: "trash"
                            danger: true
                            enabled: backend.layerIndex !== 0
                            opacity: enabled ? 1 : 0.4
                            meta: backend.layerIndex === 0 ? "Base layer" : ""
                            highlighted: activeFocus
                            KeyNavigation.up: renameItem
                            onClicked: { layerMenu.close(); root.deleteLayer() }
                        }
                    }
                }
            }
        }

        PadReplica {
            id: replica
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 22
            items: backend.pad
            selected: backend.selected
            k: root.k
            onPicked: (id) => backend.selectControl(id)
            Connections {
                target: backend
                function onFlash(id) { replica.flash(id) }
            }
        }

        Text {
            Layout.fillWidth: true
            Layout.topMargin: 16
            text: "Click a key to edit it. Pressing a key on the pad flashes it here, so you can see which is which. Changes save automatically."
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: Theme.fsCallout
            lineHeight: 1.25
            color: Theme.text3
        }
    }
}
