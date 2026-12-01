import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as C

// A centred modal dialog on a glass card: title, body text, optional content, and an action row.
C.Popup {
    id: root
    property string title: ""
    property string body: ""
    default property alias content: slot.data
    property alias actions: actionRow.data
    property int preferredWidth: 420

    parent: C.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(preferredWidth, (parent ? parent.width : 480) - 32)
    modal: true
    focus: true
    padding: 22
    topPadding: 20
    closePolicy: C.Popup.CloseOnEscape | C.Popup.CloseOnPressOutside

    C.Overlay.modal: Rectangle {
        color: Theme.scrim
        Behavior on opacity { NumberAnimation { duration: Theme.tMed } }
    }
    background: Glass { id: bg; radius: Theme.cardRadius }
    onOpened: bg.sync()
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
            NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.spring }
        }
    }
    exit: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; to: 0; duration: Theme.reduceMotion ? 0 : 140; easing.type: Easing.InQuad }
            NumberAnimation { property: "scale"; to: 0.97; duration: Theme.reduceMotion ? 0 : 140; easing.type: Easing.InQuad }
        }
    }

    contentItem: ColumnLayout {
        spacing: 0
        Text {
            Layout.fillWidth: true
            visible: root.title !== ""
            text: root.title
            wrapMode: Text.WordWrap
            font.pixelSize: 17
            font.weight: Font.Bold
            font.letterSpacing: -0.2
            color: Theme.text
        }
        Text {
            Layout.fillWidth: true
            Layout.topMargin: 6
            visible: root.body !== ""
            text: root.body
            wrapMode: Text.WordWrap
            font.pixelSize: Theme.fsBody
            lineHeight: 1.3
            color: Theme.text2
        }
        Item {
            id: slot
            Layout.fillWidth: true
            Layout.topMargin: childrenRect.height > 0 ? 16 : 0
            implicitHeight: childrenRect.height
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 20
            Item { Layout.fillWidth: true }
            RowLayout { id: actionRow; spacing: 8 }
        }
    }
}
