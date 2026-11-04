import QtQuick
import QtQuick.Layouts

// A settings row like audius' Device page: title and description on the left, a control on the right.
// Rows after the first get a hairline above them.
ColumnLayout {
    id: root
    property string title: ""
    property string description: ""
    property bool divider: true
    default property alias control: slot.data
    spacing: 0

    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.hairline; visible: root.divider }
    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: 12
        Layout.bottomMargin: 12
        spacing: 16
        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            spacing: 3
            Text {
                Layout.fillWidth: true
                text: root.title
                wrapMode: Text.WordWrap
                font.pixelSize: Theme.fsBody
                font.weight: Font.Medium
                color: Theme.text
            }
            Text {
                Layout.fillWidth: true
                visible: root.description !== ""
                text: root.description
                wrapMode: Text.WordWrap
                font.pixelSize: Theme.fsCallout
                lineHeight: 1.25
                color: Theme.text2
            }
        }
        RowLayout { id: slot; spacing: 8; Layout.alignment: Qt.AlignVCenter }
    }
}
