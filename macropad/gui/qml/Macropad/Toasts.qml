import QtQuick
import QtQuick.Layouts

// .toasts: glass pills stacked at the bottom centre; each lives 3 s.
Item {
    id: root
    function show(text) {
        model.append({ text: text, uid: Date.now() + Math.random() })
        if (model.count > 3)
            model.remove(0)
    }
    ListModel { id: model }

    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 22
        spacing: 8
        Repeater {
            model: model
            delegate: Item {
                id: toast
                required property int index
                required property string text
                width: Math.min(label.implicitWidth + 36, root.width - 40)
                height: Math.max(42, label.implicitHeight + 20)
                anchors.horizontalCenter: parent.horizontalCenter
                opacity: 0
                transform: Translate { id: shift; y: 12 }
                Component.onCompleted: enter.start()
                onYChanged: Qt.callLater(toastGlass.sync)
                ParallelAnimation {
                    id: enter
                    NumberAnimation { target: toast; property: "opacity"; to: 1; duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
                    NumberAnimation { target: shift; property: "y"; to: 0; duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
                    onFinished: toastGlass.sync()
                }
                SequentialAnimation {
                    running: true
                    PauseAnimation { duration: 3000 }
                    ParallelAnimation {
                        NumberAnimation { target: toast; property: "opacity"; to: 0; duration: Theme.reduceMotion ? 0 : 180; easing.type: Easing.InQuad }
                        NumberAnimation { target: shift; property: "y"; to: 8; duration: Theme.reduceMotion ? 0 : 180; easing.type: Easing.InQuad }
                    }
                    ScriptAction { script: if (toast.index >= 0 && toast.index < model.count) model.remove(toast.index) }
                }
                Glass { id: toastGlass; anchors.fill: parent; radius: height / 2 }
                Text {
                    id: label
                    anchors.centerIn: parent
                    width: Math.min(implicitWidth, root.width - 76)
                    text: toast.text
                    wrapMode: Text.WordWrap
                    horizontalAlignment: Text.AlignHCenter
                    font.pixelSize: Theme.fsBody
                    font.weight: Font.Medium
                    color: Theme.text
                }
            }
        }
    }
}
