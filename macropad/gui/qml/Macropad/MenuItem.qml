import QtQuick
import QtQuick.Templates as T

// .menu-item: 32px rows; hover and keyboard focus fill with the accent.
T.AbstractButton {
    id: root
    property string iconName: ""
    property string meta: ""
    property bool danger: false
    property bool current: false
    property url imageSource: ""
    property bool highlighted: false
    readonly property bool lit: hovered || visualFocus || highlighted
    implicitHeight: 34
    implicitWidth: Math.max(200, row.implicitWidth + 20)
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Keys.onReturnPressed: clicked()
    Keys.onEnterPressed: clicked()

    background: Rectangle { radius: 8; color: root.lit ? Theme.accent : "transparent" }
    contentItem: Item {
        Row {
            id: row
            x: 10
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - 20
            spacing: 10
            Image {
                visible: root.imageSource.toString() !== ""
                width: 18; height: 18
                sourceSize: Qt.size(36, 36)
                source: root.imageSource
                anchors.verticalCenter: parent.verticalCenter
            }
            Icon {
                visible: root.iconName !== ""
                anchors.verticalCenter: parent.verticalCenter
                name: root.iconName
                size: 16
                color: root.lit ? Theme.accentFg : root.danger ? Theme.danger : Theme.text2
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - x - (metaText.visible ? metaText.width + 10 : 0) - (tick.visible ? 26 : 0)
                text: root.text
                elide: Text.ElideRight
                font.pixelSize: Theme.fsBody
                font.weight: root.current ? Font.DemiBold : Font.Normal
                color: root.lit ? Theme.accentFg : root.danger ? Theme.danger : Theme.text
            }
        }
        Text {
            id: metaText
            visible: root.meta !== ""
            width: Math.min(implicitWidth, Math.max(0, parent.width * 0.45))
            elide: Text.ElideRight
            anchors.right: tick.visible ? tick.left : parent.right
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            text: root.meta
            font.pixelSize: Theme.fsCaption
            color: root.lit ? Theme.alpha(Theme.accentFg, 0.75) : Theme.text3
        }
        Icon {
            id: tick
            visible: root.current
            anchors.right: parent.right
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            name: "check"
            size: 15
            color: root.lit ? Theme.accentFg : Theme.accentText
        }
    }
}
