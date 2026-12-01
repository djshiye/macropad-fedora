import QtQuick
import QtQuick.Controls.Basic as C

// .popover: glass, radius 14, 6px padding; pops in (scale 0.96 -> 1, ease-out, 140 ms).
C.Popup {
    id: root
    padding: 6
    modal: false
    focus: true
    closePolicy: C.Popup.CloseOnEscape | C.Popup.CloseOnPressOutsideParent
    background: Glass { id: bg; radius: 14 }
    onOpened: bg.sync()
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.tFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
            NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: Theme.tFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
        }
    }
    exit: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; to: 0; duration: Theme.reduceMotion ? 0 : 110; easing.type: Easing.InQuad }
            NumberAnimation { property: "scale"; to: 0.97; duration: Theme.reduceMotion ? 0 : 110; easing.type: Easing.InQuad }
        }
    }
}
