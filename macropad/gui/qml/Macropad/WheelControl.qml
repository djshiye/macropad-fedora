import QtQuick
import QtQuick.Shapes
import QtQuick.Templates as T

// The scroll wheel: a machined aluminium knob (press) or a small round cap (turn left / right).
T.AbstractButton {
    id: root
    property var item: ({})
    property bool selected: false
    property bool knob: false
    property real k: 1.0
    function flash() { flashAnim.restart() }
    readonly property real d: (knob ? 72 : 44) * k

    implicitWidth: 84 * k               // fixed, so captions never change the pad's size
    implicitHeight: d + 18 * k          // room for a caption on every layer, so nothing jumps
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: item.tooltip || ""

    background: Item {
        Item {
            id: disc
            width: root.d; height: root.d
            anchors.horizontalCenter: parent.horizontalCenter
            transform: Translate { y: root.pressed ? 1 : 0 }

            Rectangle {      // shadow
                anchors.fill: parent
                anchors.topMargin: root.knob ? 5 : 3
                anchors.bottomMargin: root.knob ? -5 : -3
                radius: width / 2
                color: Qt.rgba(0, 0, 0, Theme.dark ? 0.45 : 0.14)
            }
            // knob: conic brushed metal with a soft top highlight
            Shape {
                visible: root.knob
                anchors.fill: parent
                preferredRendererType: Shape.GeometryRenderer
                layer.enabled: true
                layer.samples: 4
                ShapePath {
                    strokeColor: Theme.metalEdge
                    strokeWidth: 1.5
                    fillGradient: ConicalGradient {
                        centerX: root.d / 2; centerY: root.d / 2; angle: 70
                        GradientStop { position: 0.00; color: Theme.metalMid }
                        GradientStop { position: 0.10; color: Theme.metalHi }
                        GradientStop { position: 0.24; color: Theme.metalLo }
                        GradientStop { position: 0.38; color: Theme.metalHi }
                        GradientStop { position: 0.50; color: Theme.metalMid }
                        GradientStop { position: 0.62; color: Theme.metalHi }
                        GradientStop { position: 0.76; color: Theme.metalLo }
                        GradientStop { position: 0.90; color: Theme.metalHi }
                        GradientStop { position: 1.00; color: Theme.metalMid }
                    }
                    PathAngleArc { centerX: root.d / 2; centerY: root.d / 2; radiusX: root.d / 2 - 1; radiusY: root.d / 2 - 1; startAngle: 0; sweepAngle: 360 }
                }
                ShapePath {
                    strokeColor: "transparent"
                    fillGradient: RadialGradient {
                        centerX: root.d / 2; centerY: root.d * 0.4; centerRadius: root.d * 0.36
                        focalX: centerX; focalY: centerY
                        GradientStop { position: 0; color: Qt.rgba(1, 1, 1, 0.45) }
                        GradientStop { position: 1; color: Qt.rgba(1, 1, 1, 0) }
                    }
                    PathAngleArc { centerX: root.d / 2; centerY: root.d / 2; radiusX: root.d / 2 - 2; radiusY: root.d / 2 - 2; startAngle: 0; sweepAngle: 360 }
                }
            }
            Rectangle {      // knob centre dimple
                visible: root.knob
                anchors.centerIn: parent
                width: parent.width * 0.3; height: width; radius: width / 2
                color: "transparent"
                border.width: 1.5
                border.color: Theme.groove
                opacity: 0.55
            }
            Rectangle {      // turn caps
                visible: !root.knob
                anchors.fill: parent
                radius: width / 2
                gradient: Gradient {
                    GradientStop { position: 0; color: root.hovered ? Theme.mix(Theme.keyTop, Theme.text, 0.05) : Theme.keyTop }
                    GradientStop { position: 1; color: Theme.keyBottom }
                }
                border.width: 1
                border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.09)
            }
            Icon {
                visible: !root.knob
                anchors.centerIn: parent
                name: root.item.id === "wheel_left" ? "rotateLeft" : "rotateRight"
                size: 18 * root.k
                color: root.selected ? Theme.accentText : Theme.text2
            }
            Rectangle {
                id: flashRect
                anchors.fill: parent
                radius: width / 2
                color: Theme.alpha(Theme.accent, 0.5)
                opacity: 0
            }
            Rectangle {
                anchors.fill: parent
                anchors.margins: -4
                radius: width / 2
                color: "transparent"
                border.width: 2
                border.color: Theme.accent
                opacity: root.selected ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: Theme.tFast } }
            }
            FocusRing { shown: root.visualFocus && !root.selected; baseRadius: width / 2; anchors.margins: -5 }
        }
    }
    contentItem: Item {
        Text {
            id: caption
            visible: text !== ""
            anchors.horizontalCenter: parent.horizontalCenter
            y: root.d + 4
            width: Math.min(implicitWidth, root.width)
            horizontalAlignment: Text.AlignHCenter
            text: root.item.summary || ""
            elide: Text.ElideRight
            font.pixelSize: Math.max(9, Math.round(Theme.fsCaption * root.k))
            font.weight: Font.DemiBold
            color: root.selected ? Theme.accentText : Theme.text2
        }
    }
    SequentialAnimation {
        id: flashAnim
        NumberAnimation { target: flashRect; property: "opacity"; to: 1; duration: 40 }
        PauseAnimation { duration: 140 }
        NumberAnimation { target: flashRect; property: "opacity"; to: 0; duration: Math.max(Theme.tMed, 180); easing.type: Easing.OutQuad }
    }
    ToolTipLite { text: root.item.tooltip || ""; shown: root.hovered }
}
