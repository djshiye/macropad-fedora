import QtQuick
import QtQuick.Effects

// The audius --glass surface: what lies behind is blurred (28px, saturated) and covered with the
// translucent glass colour, plus the popover shadow. Theme.backdrop is the window content to blur.
Item {
    id: root
    property real radius: 14
    property bool shadow: true
    property bool live: visible

    function sync() {
        if (!Theme.backdrop || !visible || width <= 0)
            return
        const p = root.mapToItem(Theme.backdrop, 0, 0)
        src.sourceRect = Qt.rect(p.x, p.y, width, height)
    }
    onXChanged: sync()
    onYChanged: sync()
    onWidthChanged: sync()
    onHeightChanged: sync()
    onVisibleChanged: sync()
    Timer { interval: 16; repeat: true; running: root.live; onTriggered: root.sync() }

    Rectangle {      // popover shadow (0 18px 50px)
        visible: root.shadow
        anchors.fill: parent
        radius: root.radius
        color: Theme.surface2
        layer.enabled: root.shadow
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: Qt.rgba(0, 0, 0, Theme.popShadow)
            shadowVerticalOffset: 18
            shadowBlur: 1.0
            blurMax: 50
        }
    }
    ShaderEffectSource {
        id: src
        visible: false
        anchors.fill: parent
        sourceItem: Theme.backdrop
        live: root.live
        recursive: false
    }
    Item {
        id: blurred
        anchors.fill: parent
        layer.enabled: true
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: mask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }
        MultiEffect {
            anchors.fill: parent
            source: src
            visible: Theme.backdrop !== null
            blurEnabled: true
            blur: 1.0
            blurMax: 28
            saturation: 0.7
            autoPaddingEnabled: false
        }
    }
    Item {
        id: mask
        anchors.fill: parent
        visible: false
        layer.enabled: true
        Rectangle { anchors.fill: parent; radius: root.radius; color: "black" }
    }
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: Theme.glassFill
        border.width: 1
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.06)
    }
}
