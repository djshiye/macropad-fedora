import QtQuick
import QtQuick.Templates as T

// .disclosure: a chevron that turns 90° and a 600-weight label.
T.AbstractButton {
    id: root
    property bool expanded: false
    property string meta: ""
    implicitHeight: 32
    implicitWidth: row.implicitWidth + 8
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: text
    background: FocusRing { shown: root.visualFocus; baseRadius: 8; anchors.margins: -2 }
    contentItem: Item {
        Row {
            id: row
            x: 4
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                name: "chevron"; size: 14
                color: label.color
                rotation: root.expanded ? 90 : 0
                Behavior on rotation { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
            }
            Text {
                id: label
                anchors.verticalCenter: parent.verticalCenter
                text: root.text
                font.pixelSize: Theme.fsBody
                font.weight: Font.DemiBold
                color: root.hovered ? Theme.text : Theme.text2
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                visible: root.meta !== ""
                text: root.meta
                font.pixelSize: Theme.fsBody
                font.weight: Font.Medium
                color: Theme.text3
                elide: Text.ElideRight
            }
        }
    }
}
