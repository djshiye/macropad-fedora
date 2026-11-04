import QtQuick
import QtQuick.Templates as T

// .switch: 40x24, accent when on, thumb slides with the ease-out curve.
T.AbstractButton {
    id: root
    checkable: true
    implicitWidth: 40
    implicitHeight: 24
    focusPolicy: Qt.StrongFocus
    Accessible.role: Accessible.CheckBox
    background: Rectangle {
        radius: 12
        color: root.checked ? Theme.accent : Theme.fill3
        border.width: root.checked ? 0 : 1
        border.color: Theme.hairlineStrong
        Behavior on color { ColorAnimation { duration: Theme.tMed } }
        FocusRing { shown: root.visualFocus; baseRadius: 12 }
    }
    contentItem: Item {
        Rectangle {
            width: 20; height: 20; radius: 10
            y: 2
            x: root.checked ? 18 : 2
            color: "white"
            border.width: 0.5
            border.color: Qt.rgba(0, 0, 0, 0.05)
            Behavior on x { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        }
    }
}
