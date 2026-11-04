import QtQuick
import QtQuick.Controls.Basic as C

// A small glass tooltip after a short hover.
C.ToolTip {
    id: tip
    property bool shown: false
    visible: shown && text !== ""
    delay: 600
    padding: 0
    contentItem: Text {
        text: tip.text
        leftPadding: 10; rightPadding: 10; topPadding: 6; bottomPadding: 6
        font.pixelSize: Theme.fsCallout
        font.weight: Font.Medium
        color: Theme.text
    }
    background: Rectangle { radius: 8; color: Theme.glassFill; border.width: 1; border.color: Theme.hairline }
}
