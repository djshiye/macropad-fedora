import QtQuick
import QtQuick.Templates as T

// .btn from audius: 32px, radius 9, fill background, weight 600.
// kind: "default" | "plain" | "accent" | "danger" (red text) | "destructive" (red fill); small: 26px.
T.AbstractButton {
    id: root
    property string kind: "default"
    property bool small: false
    property string iconName: ""
    property bool iconOnly: text === ""
    property string tip: ""

    implicitHeight: small ? 26 : 32
    implicitWidth: iconOnly ? implicitHeight : row.implicitWidth + (small ? 20 : 26)
    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    opacity: enabled ? 1 : 0.38
    Accessible.name: text !== "" ? text : tip

    scale: pressed ? 0.97 : 1
    Behavior on scale { NumberAnimation { duration: Theme.tFast } }

    background: Rectangle {
        radius: root.small ? 8 : 9
        color: root.kind === "accent" ? (root.hovered ? Theme.accentHover : Theme.accent)
             : root.kind === "destructive" ? (root.hovered ? Theme.mix(Theme.danger, "#ffffff", 0.12) : Theme.danger)
             : root.kind === "plain" ? (root.hovered ? Theme.fill : "transparent")
             : (root.hovered ? Theme.fill2 : Theme.fill)
        Behavior on color { ColorAnimation { duration: Theme.tFast } }
        FocusRing { shown: root.visualFocus; baseRadius: parent.radius }
    }
    contentItem: Item {
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 7
            Icon {
                visible: root.iconName !== ""
                anchors.verticalCenter: parent.verticalCenter
                name: root.iconName
                size: root.small ? 14 : 16
                color: label.color
            }
            Text {
                id: label
                visible: !root.iconOnly
                anchors.verticalCenter: parent.verticalCenter
                text: root.text
                font.pixelSize: root.small ? Theme.fsCallout : Theme.fsBody
                font.weight: Font.DemiBold
                color: root.kind === "accent" || root.kind === "destructive" ? Theme.accentFg : root.kind === "danger" ? Theme.danger : Theme.text
            }
        }
    }
    ToolTipLite { text: root.tip; shown: root.tip !== "" && root.hovered && root.iconOnly }
}
