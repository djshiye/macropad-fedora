import QtQuick
import QtQuick.Layouts

// A stacked field: label above, the control full width, an optional hint below.
ColumnLayout {
    id: root
    property string label: ""
    property string hint: ""
    property bool hintError: false
    default property alias control: slot.data
    spacing: 6
    Text {
        visible: root.label !== ""
        text: root.label
        font.pixelSize: Theme.fsCallout
        font.weight: Font.DemiBold
        color: Theme.text2
    }
    RowLayout { id: slot; Layout.fillWidth: true; spacing: 8 }
    Text {
        Layout.fillWidth: true
        visible: root.hint !== ""
        text: root.hint
        wrapMode: Text.WordWrap
        font.pixelSize: Theme.fsCallout
        lineHeight: 1.25
        color: root.hintError ? Theme.danger : Theme.text3
    }
}
