import QtQuick
import QtQuick.Layouts

// .card-head: a 34px glyph tile, title (15/600) and subtitle (12, text-2), with trailing items.
RowLayout {
    id: root
    property string icon: ""
    property string title: ""
    property string subtitle: ""
    property bool accentTile: false
    default property alias trailing: tail.data
    spacing: 12

    Rectangle {
        visible: root.icon !== ""
        Layout.preferredWidth: 34
        Layout.preferredHeight: 34
        radius: 10
        color: root.accentTile ? Theme.alpha(Theme.accent, 0.16) : Theme.fill
        Icon { anchors.centerIn: parent; name: root.icon; size: 19; color: root.accentTile ? Theme.accentText : Theme.text }
    }
    ColumnLayout {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        spacing: 0
        Text {
            Layout.fillWidth: true
            text: root.title
            elide: Text.ElideRight
            font.pixelSize: Theme.fsTitle
            font.weight: Font.DemiBold
            font.letterSpacing: -0.15
            color: Theme.text
        }
        Text {
            Layout.fillWidth: true
            visible: root.subtitle !== ""
            text: root.subtitle
            elide: Text.ElideRight
            font.pixelSize: Theme.fsCallout
            color: Theme.text2
        }
    }
    RowLayout { id: tail; spacing: 8 }
}
