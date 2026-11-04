import QtQuick

// The audius 2px accent focus ring, drawn 2px outside its parent; shown for keyboard focus only.
Rectangle {
    property bool shown: false
    property real baseRadius: 8
    anchors.fill: parent
    anchors.margins: -4
    radius: baseRadius + 4
    color: "transparent"
    border.width: 2
    border.color: Theme.accent
    visible: shown
}
