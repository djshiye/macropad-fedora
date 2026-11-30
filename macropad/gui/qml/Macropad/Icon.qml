import QtQuick
import QtQuick.Shapes

// Stroked vector icons on a 24x24 grid (the audius icon style: 1.8px round strokes).
Item {
    id: root
    property string name: ""
    property color color: Theme.text
    property real size: 18
    property real strokeWidth: 1.8
    property bool filled: false

    layer.enabled: true
    layer.samples: 4
    implicitWidth: size
    implicitHeight: size

    readonly property var paths: ({
        "block": "M3 12 A9 9 0 1 1 21 12 A9 9 0 1 1 3 12 Z M6 6 L18 18",
        "keyboard": "M3 7 H21 V17 H3 Z M7 10.5 H7.1 M10.3 10.5 H10.4 M13.6 10.5 H13.7 M17 10.5 H17.1 M8 14 H16",
        "inherit": "M12 20 V8 M7 12 L12 7 L17 12 M5 4 H19",
        "command": "M9 9 H15 V15 H9 Z M9 9 V6.5 A2.5 2.5 0 1 0 6.5 9 H9 M15 9 V6.5 A2.5 2.5 0 1 1 17.5 9 H15 M9 15 V17.5 A2.5 2.5 0 1 1 6.5 15 H9 M15 15 V17.5 A2.5 2.5 0 1 0 17.5 15 H15",
        "text": "M5 6 H19 M12 6 V19 M9 19 H15",
        "terminal": "M3.5 5 H20.5 V19 H3.5 Z M7 9.5 L10 12 L7 14.5 M12 15 H17",
        "apps": "M4.5 4.5 H10 V10 H4.5 Z M14 4.5 H19.5 V10 H14 Z M4.5 14 H10 V19.5 H4.5 Z M14 14 H19.5 V19.5 H14 Z",
        "link": "M10 14 L14 10 M9 7.5 L10.8 5.7 A3.6 3.6 0 0 1 16 5.7 L18.3 8 A3.6 3.6 0 0 1 18.3 13.2 L16.5 15 M15 16.5 L13.2 18.3 A3.6 3.6 0 0 1 8 18.3 L5.7 16 A3.6 3.6 0 0 1 5.7 10.8 L7.5 9",
        "layers": "M12 4 L21 8.5 L12 13 L3 8.5 Z M3 12.5 L12 17 L21 12.5 M3 16.5 L12 21 L21 16.5",
        "list": "M9 6 H20 M9 12 H20 M9 18 H20 M4.5 6 H5 M4.5 12 H5 M4.5 18 H5",
        "clock": "M3 12 A9 9 0 1 1 21 12 A9 9 0 1 1 3 12 Z M12 7 V12 L15.5 14",
        "play": "M8 5.5 L18.5 12 L8 18.5 Z",
        "plus": "M12 5 V19 M5 12 H19",
        "more": "M5.5 12 H5.6 M12 12 H12.1 M18.5 12 H18.6",
        "chevron": "M9 6 L15 12 L9 18",
        "chevronDown": "M6 9 L12 15 L18 9",
        "close": "M7 7 L17 17 M17 7 L7 17",
        "minimize": "M7 12.5 H17",
        "maximize": "M6.5 6.5 H17.5 V17.5 H6.5 Z",
        "restore": "M8.5 8.5 H17.5 V17.5 H8.5 Z M6 15 V6 H15",
        "check": "M5 12.5 L10 17.5 L19 7",
        "trash": "M4.5 7 H19.5 M9.5 7 V4.5 H14.5 V7 M6.5 7 L7.5 20 H16.5 L17.5 7 M10 11 V16 M14 11 V16",
        "arrowUp": "M12 19 V5 M6 11 L12 5 L18 11",
        "arrowDown": "M12 5 V19 M6 13 L12 19 L18 13",
        "record": "M3 12 A9 9 0 1 1 21 12 A9 9 0 1 1 3 12 Z M8.5 12 A3.5 3.5 0 1 1 15.5 12 A3.5 3.5 0 1 1 8.5 12 Z",
        "file": "M6 3.5 H14 L18.5 8 V20.5 H6 Z M14 3.5 V8 H18.5",
        "folder": "M3.5 6 H9.5 L11.5 8 H20.5 V19 H3.5 Z",
        "search": "M4 10.5 A6.5 6.5 0 1 1 17 10.5 A6.5 6.5 0 1 1 4 10.5 Z M15.3 15.3 L20 20",
        "refresh": "M19.5 12 A7.5 7.5 0 1 1 17 6.4 M19.5 4 V8.5 H15",
        "reset": "M4.5 12 A7.5 7.5 0 1 0 7 6.4 M4.5 4 V8.5 H9",
        "chip": "M7 7 H17 V17 H7 Z M10 3.5 V7 M14 3.5 V7 M10 17 V20.5 M14 17 V20.5 M3.5 10 H7 M3.5 14 H7 M17 10 H20.5 M17 14 H20.5",
        "pencil": "M15.5 4.5 L19.5 8.5 L8.5 19.5 H4.5 V15.5 Z M13 7 L17 11",
        "warning": "M12 4 L21 19.5 H3 Z M12 10 V14 M12 16.6 V16.7",
        "power": "M12 3.5 V11.5 M7 6.5 A7.5 7.5 0 1 0 17 6.5",
        "info": "M3 12 A9 9 0 1 1 21 12 A9 9 0 1 1 3 12 Z M12 11 V16.5 M12 7.7 V7.8",
        "wand": "M4 20 L14 10 M14 10 L16.5 7.5 L18 9 L15.5 11.5 Z M17 3.5 V5.5 M20.5 7 H18.5 M19.5 4.5 L18.2 5.8 M10 4.5 V6 M7.5 7.5 H9",
        "pad": "M3.5 6 H20.5 V18 H3.5 Z M6.5 9 H9 V11 H6.5 Z M10.75 9 H13.25 V11 H10.75 Z M6.5 13 H9 V15 H6.5 Z M10.75 13 H13.25 V15 H10.75 Z M17 12 A1.6 1.6 0 1 1 17 12.01 Z",
        "rotateLeft": "M4.5 12 A7.5 7.5 0 1 0 7 6.4 M4.5 4 V8.5 H9",
        "rotateRight": "M19.5 12 A7.5 7.5 0 1 1 17 6.4 M19.5 4 V8.5 H15",
        "copy": "M9 9 H19 V19 H9 Z M5 15 H4.5 V4.5 H15 V5"
    })

    Shape {
        width: 24
        height: 24
        scale: root.size / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.GeometryRenderer

        ShapePath {
            strokeColor: root.color
            strokeWidth: root.strokeWidth
            fillColor: root.filled ? root.color : "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: root.paths[root.name] || "" }
        }
    }
}
