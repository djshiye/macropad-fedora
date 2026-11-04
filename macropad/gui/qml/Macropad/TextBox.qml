import QtQuick
import QtQuick.Templates as T

// Multi-line .field for "Type text".
T.TextArea {
    id: root
    implicitHeight: Math.max(110, contentHeight + topPadding + bottomPadding)
    padding: 11
    wrapMode: TextEdit.Wrap
    font.pixelSize: Theme.fsBody
    color: Theme.text
    selectionColor: Theme.alpha(Theme.accent, 0.45)
    selectedTextColor: Theme.text
    selectByMouse: true
    background: Rectangle {
        radius: 11
        color: Theme.fill
        border.width: 1
        border.color: root.activeFocus ? Theme.accent : Theme.hairline
        Rectangle {
            anchors.fill: parent; anchors.margins: -3; radius: parent.radius + 3
            color: "transparent"; border.width: 3; border.color: Theme.alpha(Theme.accent, 0.30)
            opacity: root.activeFocus ? 1 : 0
        }
    }
}
