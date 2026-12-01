import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T

// .disclosure: a chevron that turns 90° and a 600-weight label.
T.AbstractButton {
    id: root
    property bool expanded: false
    property string meta: ""
    implicitHeight: 32
    implicitWidth: row.implicitWidth + leftPadding + rightPadding
    leftPadding: 4
    rightPadding: 4
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: text
    background: FocusRing { shown: root.visualFocus; baseRadius: 8; anchors.margins: -2 }
    contentItem: RowLayout {
        id: row
        spacing: 8
        Icon {
            Layout.alignment: Qt.AlignVCenter
            name: "chevron"; size: 14
            color: label.color
            rotation: root.expanded ? 90 : 0
            Behavior on rotation { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        }
        Text {
            id: label
            Layout.alignment: Qt.AlignVCenter
            text: root.text
            font.pixelSize: Theme.fsBody
            font.weight: Font.DemiBold
            color: root.hovered ? Theme.text : Theme.text2
        }
        Text {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.alignment: Qt.AlignVCenter
            visible: root.meta !== ""
            text: root.meta
            font.pixelSize: Theme.fsBody
            font.weight: Font.Medium
            color: Theme.text3
            elide: Text.ElideRight
        }
    }
}
