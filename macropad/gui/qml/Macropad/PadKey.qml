import QtQuick
import QtQuick.Templates as T

// One keycap of the pad replica: key name, action icon and a two-line summary. Flashes on a live press.
T.AbstractButton {
    id: root
    property var item: ({})
    property bool selected: false
    property real k: 1.0                  // scale factor of the whole replica
    function flash() { flashAnim.restart() }

    implicitWidth: 108 * k
    implicitHeight: 94 * k
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: item.tooltip || ""
    transform: Translate { y: root.pressed ? 1 : 0 }

    background: Item {
        Rectangle {      // skirt: the key's side, under the cap
            anchors.fill: parent
            anchors.topMargin: 3
            radius: 14 * root.k
            color: Theme.dark ? "#07080a" : "#c9cbd2"
            opacity: root.pressed ? 0.6 : 1
        }
        Rectangle {
            id: cap
            anchors.fill: parent
            anchors.bottomMargin: root.pressed ? 1 : 3
            radius: 14 * root.k
            gradient: Gradient {
                GradientStop { position: 0; color: root.hovered ? Theme.mix(Theme.keyTop, Theme.text, 0.04) : Theme.keyTop }
                GradientStop { position: 1; color: root.hovered ? Theme.mix(Theme.keyBottom, Theme.text, 0.04) : Theme.keyBottom }
            }
            border.width: 1
            border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.07) : Qt.rgba(0, 0, 0, 0.08)
            Rectangle {   // top highlight
                x: parent.radius; width: parent.width - 2 * parent.radius; y: 1; height: 1
                color: Qt.rgba(1, 1, 1, Theme.dark ? 0.06 : 0.9)
            }
            Rectangle {   // live press flash
                id: flashRect
                anchors.fill: parent
                radius: parent.radius
                color: Theme.alpha(Theme.accent, 0.45)
                opacity: 0
            }
        }
        Rectangle {      // selection: 2px accent ring
            anchors.fill: cap
            anchors.margins: -3
            radius: cap.radius + 3
            color: "transparent"
            border.width: 2
            border.color: Theme.accent
            opacity: root.selected ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.tFast } }
        }
        FocusRing { shown: root.visualFocus && !root.selected; baseRadius: cap.radius; anchors.margins: -4 }
    }
    SequentialAnimation {
        id: flashAnim
        NumberAnimation { target: flashRect; property: "opacity"; to: 1; duration: 40 }
        PauseAnimation { duration: 140 }
        NumberAnimation { target: flashRect; property: "opacity"; to: 0; duration: Math.max(Theme.tMed, 180); easing.type: Easing.OutQuad }
    }

    contentItem: Item {
        Column {
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -1
            width: parent.width - 14 * root.k
            spacing: 3 * root.k
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: root.item.label || ""
                elide: Text.ElideRight
                font.pixelSize: Math.max(10, Theme.fsCaption * root.k)
                font.weight: Font.Medium
                color: Theme.text3
            }
            Icon {
                anchors.horizontalCenter: parent.horizontalCenter
                name: root.item.icon || ""
                size: 19 * root.k
                color: root.selected ? Theme.accentText : Theme.text2
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                visible: text !== ""
                text: root.item.summary || ""
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
                font.pixelSize: Math.max(11, Theme.fsBody * root.k)
                font.weight: Font.DemiBold
                lineHeight: 0.95
                color: Theme.text
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                visible: !!root.item.inherited
                text: root.item.fromLabel || ""
                elide: Text.ElideRight
                font.pixelSize: Math.max(10, Theme.fsCaption * root.k)
                font.weight: Font.DemiBold
                color: Theme.accentText
            }
        }
    }
    ToolTipLite { text: root.item.tooltip || ""; shown: root.hovered }
}
