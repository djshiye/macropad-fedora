import QtQuick
import QtQuick.Layouts

// A number field with − and + buttons (for "Wait").
RowLayout {
    id: root
    property int value: 0
    property int from: 0
    property int to: 60000
    property int step: 100
    property string suffix: "ms"
    signal edited(int value)
    spacing: 6
    onValueChanged: input.text = String(value)
    function commit(v) {
        v = Math.max(from, Math.min(to, Math.round(v)))
        if (v !== value) { value = v; edited(v) }
        input.text = String(value)
    }
    Btn { iconName: "minimize"; tip: "Less"; enabled: root.value > root.from; onClicked: root.commit(root.value - root.step) }
    Field {
        id: input
        Layout.preferredWidth: 92
        horizontalAlignment: TextInput.AlignHCenter
        text: String(root.value)
        validator: IntValidator { bottom: root.from; top: root.to }
        inputMethodHints: Qt.ImhDigitsOnly
        onEditingFinished: root.commit(parseInt(text) || 0)
        onActiveFocusChanged: if (!activeFocus) root.commit(parseInt(text) || 0)
        Component.onDestruction: if (activeFocus) root.commit(parseInt(text) || 0)
        Keys.onUpPressed: root.commit(root.value + root.step)
        Keys.onDownPressed: root.commit(root.value - root.step)
    }
    Btn { iconName: "plus"; tip: "More"; enabled: root.value < root.to; onClicked: root.commit(root.value + root.step) }
    Text { text: root.suffix; color: Theme.text2; font.pixelSize: Theme.fsBody }
}
