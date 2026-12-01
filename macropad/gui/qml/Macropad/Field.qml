import QtQuick
import QtQuick.Templates as T

// .field: 30px, radius 8, fill with a hairline; focus draws an accent ring with a soft halo.
T.TextField {
    id: root
    property bool mono: false
    implicitHeight: 34
    implicitWidth: 200
    leftPadding: 11
    rightPadding: 11
    verticalAlignment: TextInput.AlignVCenter
    font.pixelSize: Theme.fsBody
    font.family: mono ? "Adwaita Mono" : font.family
    color: Theme.text
    selectionColor: Theme.alpha(Theme.accent, 0.45)
    selectedTextColor: Theme.text
    placeholderTextColor: Theme.text3
    selectByMouse: true

    background: Rectangle {
        radius: 9
        color: Theme.fill
        border.width: 1
        border.color: root.activeFocus ? Theme.accent : Theme.hairline
        Behavior on border.color { ColorAnimation { duration: Theme.tFast } }
        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 3
            border.color: Theme.alpha(Theme.accent, 0.30)
            opacity: root.activeFocus ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.tFast } }
        }
    }
    // placeholder
    Text {
        x: root.leftPadding
        width: Math.max(0, root.width - root.leftPadding - root.rightPadding)
        anchors.verticalCenter: parent.verticalCenter
        visible: root.text === ""
        text: root.placeholderText
        elide: Text.ElideRight
        color: root.placeholderTextColor
        font: root.font
    }
}
