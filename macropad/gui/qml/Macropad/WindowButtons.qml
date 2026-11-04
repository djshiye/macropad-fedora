import QtQuick
import QtQuick.Templates as T
import QtQuick.Window

// Title-bar buttons in GNOME's order and style (round, 24px, on a faint fill), following the
// org.gnome.desktop.wm.preferences button-layout setting.
Row {
    id: root
    property var buttons: []
    property Window window: null
    readonly property bool maximized: window && (window.visibility === Window.Maximized || window.visibility === Window.FullScreen)
    spacing: 12
    Repeater {
        model: root.buttons
        delegate: T.AbstractButton {
            id: b
            required property string modelData
            width: 24; height: 24
            hoverEnabled: true
            focusPolicy: Qt.NoFocus
            Accessible.name: modelData === "close" ? "Close" : modelData === "minimize" ? "Minimize" : (root.maximized ? "Restore" : "Maximize")
            background: Rectangle {
                radius: 12
                color: b.pressed ? Theme.fill3 : b.hovered ? Theme.fill2 : Theme.fill
                Behavior on color { ColorAnimation { duration: Theme.tFast } }
            }
            contentItem: Item {
                Icon {
                    anchors.centerIn: parent
                    size: 16
                    strokeWidth: 1.7
                    color: Theme.text
                    name: b.modelData === "maximize" && root.maximized ? "restore" : b.modelData
                }
            }
            onClicked: {
                if (!root.window) return
                if (modelData === "close") root.window.close()
                else if (modelData === "minimize") root.window.showMinimized()
                else root.window.visibility = root.maximized ? Window.Windowed : Window.Maximized
            }
        }
    }
}
