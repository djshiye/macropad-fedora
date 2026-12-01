import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Shapes
import QtQuick.Dialogs
import QtQuick.Controls.Basic as C
import Macropad

Window {
    id: win
    readonly property bool maximized: visibility === Window.Maximized || visibility === Window.FullScreen
    readonly property int margin: maximized ? 0 : 14
    readonly property int radius: maximized ? 0 : Theme.windowRadius
    readonly property bool wide: frame.width >= 900
    readonly property bool compact: frame.width < 700

    width: 1180
    height: 800
    minimumWidth: 560 + 2 * margin
    minimumHeight: 480 + 2 * margin
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint
    title: "Macropad"

    Binding { target: Theme; property: "dark"; value: appearance.dark }
    Binding { target: Theme; property: "gnomeAccent"; value: appearance.accent }
    Binding { target: Theme; property: "reduceMotion"; value: appearance.reduceMotion }
    Binding { target: Theme; property: "glass"; value: liquidGlass }
    Binding { target: Theme; property: "backdrop"; value: content }

    Shortcut { sequences: [StandardKey.Quit]; onActivated: Qt.quit() }
    Shortcut { sequences: [StandardKey.Close]; onActivated: win.close() }

    // ------------------------------------------------------------ dialogs (also used by the screenshot harness)
    function openDialog(name) {
        closeDialogs()
        if (name === "identify") { backend.startIdentify(); identifySheet.open() }
        else if (name === "record") recordSheet.open()
        else if (name === "apps") { appSheet.current = backend.currentAction(backend.revision).value || ""; appSheet.open() }
        else if (name === "store") storeSheet.ask(false)
        else if (name === "rename") renameSheet.open()
        else if (name === "delete") deleteSheet.open()
    }
    function closeDialogs() {
        for (const d of [identifySheet, recordSheet, appSheet, storeSheet, renameSheet, addSheet, deleteSheet])
            if (d.opened || d.visible) d.close()
    }

    // ------------------------------------------------------------ window shadow (layered, cheap)
    Item {
        anchors.fill: parent
        visible: !win.maximized
        Repeater {
            model: 10
            delegate: Rectangle {
                required property int index
                anchors.fill: parent
                anchors.margins: win.margin - 1 - index * 1.3
                anchors.topMargin: win.margin - 1 - index * 1.3 + 4
                radius: win.radius + index * 1.3
                color: "black"
                opacity: Theme.dark ? 0.05 : 0.022
            }
        }
    }

    Rectangle {
        id: frame
        anchors.fill: parent
        anchors.margins: win.margin
        radius: win.radius
        color: Theme.bg
        border.width: win.maximized ? 0 : 1
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.09) : Qt.rgba(0, 0, 0, 0.10)
        Behavior on color { ColorAnimation { duration: Theme.tMed } }

        Item {
            id: content            // everything glass surfaces may blur
            anchors.fill: parent
            anchors.margins: 1
            clip: true

            // radial accent glow from above the title bar (audius body background)
            Shape {
                anchors.fill: parent
                preferredRendererType: Shape.GeometryRenderer
                ShapePath {
                    strokeColor: "transparent"
                    fillGradient: RadialGradient {
                        centerX: content.width / 2; centerY: -180
                        centerRadius: 820
                        focalX: centerX; focalY: centerY
                        GradientStop { position: 0.0; color: Theme.bgGlow }
                        GradientStop { position: 0.55; color: Theme.alpha(Theme.bgGlow, Theme.bgGlow.a * 0.4) }
                        GradientStop { position: 1.0; color: "transparent" }
                    }
                    PathRectangle { x: 0; y: 0; width: content.width; height: Math.min(content.height, 520) }
                }
            }

            // -------------------------------------------------------- integrated header
            Item {
                id: header
                width: parent.width
                height: Theme.titlebar
                DragHandler {
                    target: null
                    grabPermissions: PointerHandler.CanTakeOverFromAnything
                    onActiveChanged: if (active) win.startSystemMove()
                }
                TapHandler {
                    gesturePolicy: TapHandler.DragThreshold
                    onDoubleTapped: win.visibility = win.maximized ? Window.Windowed : Window.Maximized
                }

                Row {
                    id: leftGroup
                    x: 16
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 16
                    WindowButtons { anchors.verticalCenter: parent.verticalCenter; window: win; buttons: appearance.buttonsLeft; visible: buttons.length > 0 }
                    Row {      // .device-chip
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 9
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: 8; height: 8; radius: 4
                            color: backend.padConnected ? Theme.ok : Theme.text3
                            Rectangle {
                                visible: backend.padConnected
                                anchors.centerIn: parent
                                width: 14; height: 14; radius: 7
                                color: Theme.alpha(Theme.ok, 0.22)
                                z: -1
                            }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            visible: !win.compact
                            text: backend.statusText
                            font.pixelSize: Theme.fsCallout
                            font.weight: Font.DemiBold
                            color: Theme.text2
                        }
                    }
                }

                // centred layer switcher; becomes a drop-down when the names don't fit
                Item {
                    id: centre
                    readonly property real room: Math.max(0, 2 * Math.min(header.width / 2 - leftGroup.x - leftGroup.width, rightGroup.x - header.width / 2) - 24)
                    readonly property bool fits: seg.implicitWidth + addLayerBtn.width + 8 <= room
                    anchors.centerIn: parent
                    width: fits ? seg.implicitWidth + addLayerBtn.width + 8 : Math.max(addLayerBtn.width + 48, Math.min(260, room))
                    height: 40
                    Row {
                        id: layerSwitch
                        visible: centre.fits
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 8
                        Segmented {
                            id: seg
                            anchors.verticalCenter: parent.verticalCenter
                            model: backend.layers.map(function (l) { return { label: l.name, dot: l.active } })
                            currentIndex: backend.layerIndex
                            onActivated: (i) => backend.selectLayer(i)
                        }
                    }
                    RowLayout {
                        visible: !centre.fits
                        anchors.fill: parent
                        spacing: 8
                        Select {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            model: !centre.fits ? backend.layers.map(function (l, i) { return { id: String(i), label: l.name + (l.active ? "  ·  active" : ""), icon: "layers" } }) : []
                            currentId: String(backend.layerIndex)
                            onPicked: (id) => backend.selectLayer(parseInt(id))
                        }
                        Item { Layout.preferredWidth: addLayerBtn.width }
                    }
                    Btn {
                        id: addLayerBtn
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        kind: "plain"
                        iconName: "plus"
                        tip: "Add layer"
                        onClicked: addSheet.open()
                    }
                }

                Row {
                    id: rightGroup
                    x: header.width - width - 16
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 16
                    Btn {
                        anchors.verticalCenter: parent.verticalCenter
                        iconName: "wand"
                        text: win.compact ? "" : "Identify keys"
                        tip: "Tell the app which physical key is which"
                        onClicked: win.openDialog("identify")
                    }
                    WindowButtons { anchors.verticalCenter: parent.verticalCenter; window: win; buttons: appearance.buttonsRight; visible: buttons.length > 0 }
                }
            }

            // -------------------------------------------------------- "service isn't running" banner
            Item {
                id: bannerSlot
                y: header.height
                width: parent.width
                height: banner.shown ? banner.height + 10 : 0
                visible: height > 0
                clip: true
                Behavior on height { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
                Rectangle {
                    id: banner
                    readonly property bool shown: backend.statusKnown && !backend.daemonRunning
                    visible: bannerSlot.height > 0
                    x: 24; width: parent.width - 48
                    height: bannerRow.implicitHeight + 18
                    radius: 14
                    color: Theme.alpha(Theme.warning, Theme.dark ? 0.14 : 0.12)
                    border.width: 1
                    border.color: Theme.alpha(Theme.warning, 0.25)
                    RowLayout {
                        id: bannerRow
                        x: 16; width: parent.width - 26
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 12
                        Icon { name: "warning"; size: 18; color: Theme.warning }
                        Text {
                            Layout.fillWidth: true
                            text: "The macropad background service isn't running, so the pad does nothing yet."
                            wrapMode: Text.WordWrap
                            font.pixelSize: Theme.fsBody
                            font.weight: Font.Medium
                            color: Theme.text
                        }
                        Btn { kind: "accent"; iconName: "power"; text: "Start service"; onClicked: backend.startService() }
                    }
                }
            }

            // -------------------------------------------------------- page
            Item {
                id: page
                y: bannerSlot.y + bannerSlot.height
                width: parent.width
                height: parent.height - y
                readonly property real maxW: 1320
                readonly property real side: win.compact ? 16 : 24
                readonly property real inner: Math.min(maxW, width - 2 * side)
                readonly property real x0: (width - inner) / 2
                readonly property real padW: Math.min(520, Math.max(420, inner * 0.42))

                Flickable {
                    id: leftScroll
                    visible: win.wide
                    x: page.x0
                    width: page.padW
                    height: parent.height
                    contentHeight: leftHost.height + 42
                    boundsBehavior: Flickable.StopAtBounds
                    clip: true
                    C.ScrollBar.vertical: Scroller {}
                    Item { id: leftHost; y: 6; width: leftScroll.width; height: childrenRect.height }
                }
                Flickable {
                    id: rightScroll
                    x: win.wide ? page.x0 + page.padW + Theme.gap : page.x0
                    width: win.wide ? page.inner - page.padW - Theme.gap : page.inner
                    height: parent.height
                    contentHeight: rightHost.height + 42
                    boundsBehavior: Flickable.StopAtBounds
                    clip: true
                    C.ScrollBar.vertical: Scroller {}
                    Column {
                        id: rightHost
                        y: 6
                        width: rightScroll.width
                        spacing: Theme.gap
                        Item { id: narrowPadHost; width: parent.width; height: childrenRect.height; visible: !win.wide }
                        EditorPanel {
                            id: editorPanel
                            width: parent.width
                            onConfirmWrite: (f) => storeSheet.ask(f)
                        }
                    }
                }
                PadPanel {
                    parent: win.wide ? leftHost : narrowPadHost
                    width: parent ? parent.width : 0
                    onRenameLayer: renameSheet.open()
                    onDeleteLayer: deleteSheet.open()
                }

                // .page.entering: a short fade-and-rise when the layer changes
                Connections {
                    target: backend
                    function onLayersChanged() {
                        if (page.lastLayer !== backend.layerIndex) { page.lastLayer = backend.layerIndex; enter.restart() }
                    }
                }
                property int lastLayer: 0
                ParallelAnimation {
                    id: enter
                    NumberAnimation { target: page; property: "opacity"; from: 0.4; to: 1; duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
                    NumberAnimation { target: pageShift; property: "y"; from: 6; to: 0; duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut }
                }
                transform: Translate { id: pageShift }
            }
        }

        Toasts { id: toasts; anchors.fill: parent }
    }

    // ------------------------------------------------------------ dialogs
    NameSheet {
        id: addSheet
        title: "New layer"
        body: "A layer gives the six keys and the wheel a whole new set of actions. Keys you leave alone keep the base layer's action."
        okText: "Add"
        onAboutToShow: initial = backend.suggestLayerName()
        onAccepted: (name) => backend.addLayer(name)
    }
    NameSheet {
        id: renameSheet
        title: "Rename layer"
        okText: "Rename"
        onAboutToShow: initial = (backend.layers[backend.layerIndex] || { name: "" }).name
        onAccepted: (name) => backend.renameLayer(name)
    }
    ConfirmSheet {
        id: deleteSheet
        title: "Delete “" + ((backend.layers[backend.layerIndex] || { name: "" }).name) + "”?"
        body: "All bindings on this layer will be lost."
        confirmText: "Delete"
        confirmKind: "destructive"
        onConfirmed: backend.deleteLayer()
    }
    ConfirmSheet {
        id: storeSheet
        property bool factory: false
        function ask(f) {
            factory = f
            const p = backend.writePreview()
            body = p.label + " will be set to " + (f ? "its factory default" : "“" + p.combo + "”")
                 + " in the pad's own memory. Only this key's entry is changed; you can put it back with “Factory default”."
            open()
        }
        title: "Write to the pad's memory?"
        confirmText: "Write"
        onConfirmed: backend.boardWrite(factory)
    }
    RecordSheet { id: recordSheet }
    AppPickerSheet { id: appSheet }
    IdentifySheet { id: identifySheet }

    FileDialog {
        id: fileDialog
        property var done: null
        title: "Choose a file"
        onAccepted: { const cb = done; done = null; if (cb) cb(backend.localPath(selectedFile)) }
        onRejected: done = null
    }
    FolderDialog {
        id: folderDialog
        property var done: null
        title: "Choose a folder"
        onAccepted: { const cb = done; done = null; if (cb) cb(backend.homeRelative(backend.localPath(selectedFolder))) }
        onRejected: done = null
    }

    Connections {
        target: Ui
        function onRecordShortcut(done) { recordSheet.done = done; recordSheet.open() }
        function onPickApp(current, done) { appSheet.current = current; appSheet.done = done; appSheet.open() }
        function onPickFile(done) { fileDialog.done = done; fileDialog.open() }
        function onPickFolder(start, done) {
            folderDialog.done = done
            folderDialog.currentFolder = backend.folderUrl(start)
            folderDialog.open()
        }
        function onToast(text) { toasts.show(text) }
    }
    Connections {
        target: backend
        function onToast(text) { toasts.show(text) }
    }

    component Scroller: C.ScrollBar {
        id: sb
        width: 10
        policy: C.ScrollBar.AsNeeded
        contentItem: Rectangle {
            implicitWidth: 4
            radius: 2
            color: sb.pressed || sb.hovered ? Theme.fill3 : Theme.fill2
            opacity: sb.active ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.tMed } }
        }
        background: Item {}
    }


    // ------------------------------------------------------------ edge resize handles
    component EdgeHandle: MouseArea {
        required property int edges
        visible: !win.maximized
        hoverEnabled: true
        onPressed: win.startSystemResize(edges)
    }
    readonly property int grip: 10
    EdgeHandle { edges: Qt.TopEdge; x: win.grip; y: 0; width: win.width - 2 * win.grip; height: win.grip - 4; cursorShape: Qt.SizeVerCursor }
    EdgeHandle { edges: Qt.BottomEdge; x: win.grip; y: win.height - height; width: win.width - 2 * win.grip; height: win.grip - 4; cursorShape: Qt.SizeVerCursor }
    EdgeHandle { edges: Qt.LeftEdge; x: 0; y: win.grip; width: win.grip - 4; height: win.height - 2 * win.grip; cursorShape: Qt.SizeHorCursor }
    EdgeHandle { edges: Qt.RightEdge; x: win.width - width; y: win.grip; width: win.grip - 4; height: win.height - 2 * win.grip; cursorShape: Qt.SizeHorCursor }
    EdgeHandle { edges: Qt.TopEdge | Qt.LeftEdge; x: 0; y: 0; width: win.grip; height: win.grip; cursorShape: Qt.SizeFDiagCursor }
    EdgeHandle { edges: Qt.TopEdge | Qt.RightEdge; x: win.width - width; y: 0; width: win.grip; height: win.grip; cursorShape: Qt.SizeBDiagCursor }
    EdgeHandle { edges: Qt.BottomEdge | Qt.LeftEdge; x: 0; y: win.height - height; width: win.grip; height: win.grip; cursorShape: Qt.SizeBDiagCursor }
    EdgeHandle { edges: Qt.BottomEdge | Qt.RightEdge; x: win.width - width; y: win.height - height; width: win.grip; height: win.grip; cursorShape: Qt.SizeFDiagCursor }
}
