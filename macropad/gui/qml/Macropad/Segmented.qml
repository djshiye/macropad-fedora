import QtQuick
import QtQuick.Templates as T

// .seg: a sliding thumb behind the checked item. model: [{label, dot}] (dot = small green LED).
Item {
    id: root
    property var model: []
    property int currentIndex: 0
    property bool large: false
    signal activated(int index)

    readonly property int itemHeight: large ? 34 : 28
    readonly property int inset: large ? 4 : 3
    implicitWidth: row.implicitWidth + 2 * inset
    implicitHeight: itemHeight + 2 * inset

    Rectangle {
        anchors.fill: parent
        radius: root.large ? 15 : 12
        color: Theme.fill
        border.width: 1
        border.color: Theme.hairline
    }
    Rectangle {
        id: thumb
        readonly property Item target: rep.count > root.currentIndex && root.currentIndex >= 0 ? rep.itemAt(root.currentIndex) : null
        visible: target !== null
        x: target ? row.x + target.x : 0
        y: root.inset
        width: target ? target.width : 0
        height: root.itemHeight
        radius: root.large ? 11 : 9
        color: Theme.dark ? Theme.fill3 : "white"
        border.width: Theme.dark ? 0 : 0.5
        border.color: Qt.rgba(0, 0, 0, 0.05)
        Behavior on x { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Behavior on width { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        Rectangle {   // the thumb's drop shadow
            z: -1
            anchors.fill: parent
            anchors.topMargin: 1
            anchors.bottomMargin: -1
            radius: parent.radius
            color: Qt.rgba(0, 0, 0, Theme.dark ? 0.32 : 0.10)
        }
    }
    Row {
        id: row
        x: root.inset
        y: root.inset
        Repeater {
            id: rep
            model: root.model.length
            delegate: T.AbstractButton {
                id: item
                required property int index
                readonly property var modelData: index < root.model.length ? root.model[index] : ({ label: "", dot: false })
                readonly property bool current: index === root.currentIndex
                height: root.itemHeight
                implicitWidth: Math.max(root.large ? 72 : 60, lbl.implicitWidth + (dot.visible ? 15 : 0) + (root.large ? 36 : 28))
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.label || ""
                onClicked: root.activated(index)
                background: FocusRing { shown: item.visualFocus; baseRadius: 9; anchors.margins: -1 }
                contentItem: Item {
                    Row {
                        anchors.centerIn: parent
                        spacing: 8
                        Rectangle {
                            id: dot
                            visible: !!item.modelData.dot
                            anchors.verticalCenter: parent.verticalCenter
                            width: 7; height: 7; radius: 3.5
                            color: Theme.ok
                        }
                        Text {
                            id: lbl
                            anchors.verticalCenter: parent.verticalCenter
                            text: item.modelData.label || ""
                            font.pixelSize: Theme.fsBody
                            font.weight: Font.Medium
                            color: item.current || item.hovered ? Theme.text : Theme.text2
                            Behavior on color { ColorAnimation { duration: Theme.tFast } }
                        }
                    }
                }
            }
        }
    }
}
