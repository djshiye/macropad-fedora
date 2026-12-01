import QtQuick
import QtQuick.Layouts

// The editor for one action (or one chain step). Edits leave through edit(field, value).
ColumnLayout {
    id: root
    property string type: "none"
    property var action: ({})
    property var layerTargets: []
    property int stepIndex: -1
    signal edit(string field, var value)
    spacing: 14

    function val(k, d) { return root.action && root.action[k] !== undefined ? root.action[k] : d }

    readonly property var liveAction: (root.type === "app" || root.type === "layer" || root.type === "terminal" || root.type === "wait")
        ? (root.stepIndex >= 0 ? backend.stepAction(root.stepIndex, backend.revision) : backend.currentAction(backend.revision))
        : ({})
    function liveVal(k, d) { return root.liveAction && root.liveAction[k] !== undefined ? root.liveAction[k] : d }

    function guardedEdit(layerIdx, ctrlId, stepIdx, expectedType, field, value, syncFn) {
        if (!root)
            return
        if (backend.layerIndex !== layerIdx || backend.selected !== ctrlId || root.stepIndex !== stepIdx || root.type !== expectedType)
            return
        if (syncFn)
            syncFn()
        root.edit(field, value)
    }

    Loader {
        id: loader
        Layout.fillWidth: true
        active: root.type !== "none" && root.type !== "inherit" && root.type !== "sequence"
        visible: active
        sourceComponent: root.type === "shortcut" ? shortcutComp
            : root.type === "text" ? textComp
            : root.type === "command" ? commandComp
            : root.type === "app" ? appComp
            : root.type === "open" ? openComp
            : root.type === "layer" ? layerComp
            : root.type === "terminal" ? terminalComp
            : root.type === "wait" ? waitComp
            : null
    }

    // ---------------------------------------------------------------- shortcut
    Component {
        id: shortcutComp
        Labeled {
            id: shortcutLabeled
            label: "Keys"
            readonly property var check: backend.validateShortcut(keysField.text)
            hintError: !check.ok
            hint: !check.ok
                ? "Invalid shortcut: " + check.error
                : (check.preview !== ""
                    ? "Sends: " + check.preview
                    : "Examples: ctrl+shift+t · super+e · playpause · print\nSequences: separate with spaces, e.g. “ctrl+a ctrl+c sleep:100 alt+tab ctrl+v”")
            Field {
                id: keysField
                Layout.fillWidth: true
                mono: true
                text: String(root.val("value", ""))
                placeholderText: "ctrl+shift+t"
                onTextEdited: root.edit("value", text)
                Connections {
                    target: root
                    function onActionChanged() { keysField.text = String(root.val("value", "")) }
                }
            }
            Btn {
                iconName: "record"
                text: "Record"
                onClicked: {
                    const l = backend.layerIndex, c = backend.selected, s = root.stepIndex, t = root.type
                    Ui.recordShortcut(function (combo) {
                        root.guardedEdit(l, c, s, t, "value", combo, function () { if (keysField) keysField.text = combo })
                    })
                }
            }
        }
    }

    // ---------------------------------------------------------------- text
    Component {
        id: textComp
        Labeled {
            label: "Text to type"
            hint: "ASCII is typed directly. Text with other characters (emoji, accents) goes through the clipboard and Ctrl+V."
            TextBox {
                id: textBox
                property bool syncing: false
                Layout.fillWidth: true
                text: String(root.val("value", ""))
                onTextChanged: if (activeFocus && !syncing) root.edit("value", text)
                Connections {
                    target: root
                    function onActionChanged() {
                        textBox.syncing = true
                        textBox.text = String(root.val("value", ""))
                        textBox.syncing = false
                    }
                }
            }
        }
    }

    // ---------------------------------------------------------------- command
    Component {
        id: commandComp
        Labeled {
            label: "Shell command"
            hint: "Runs via sh -c in your home directory, e.g. “nautilus ~/Downloads” or “playerctl next”."
            Field {
                id: cmdField
                Layout.fillWidth: true
                mono: true
                text: String(root.val("value", ""))
                placeholderText: "playerctl next"
                onTextEdited: root.edit("value", text)
                Connections {
                    target: root
                    function onActionChanged() { cmdField.text = String(root.val("value", "")) }
                }
            }
        }
    }

    // ---------------------------------------------------------------- app
    Component {
        id: appComp
        SettingRow {
            divider: false
            title: "Application"
            description: root.liveVal("value", "") === "" ? "No app chosen yet" : ""
            Btn {
                id: appBtn
                readonly property string appId: String(root.liveVal("value", ""))
                readonly property string appIcon: appId !== "" ? backend.appIcon(appId) : ""
                text: appId !== "" ? backend.appName(appId) : "Choose an app…"
                implicitWidth: Math.min(280, Math.max(160, appRow.implicitWidth + 28))
                contentItem: Item {
                    Row {
                        id: appRow
                        anchors.centerIn: parent
                        spacing: 9
                        Image {
                            visible: appBtn.appIcon !== ""
                            width: 20; height: 20
                            anchors.verticalCenter: parent.verticalCenter
                            sourceSize: Qt.size(40, 40)
                            source: appBtn.appIcon !== "" ? "image://appicon/" + appBtn.appIcon : ""
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, 200)
                            elide: Text.ElideRight
                            text: appBtn.text
                            font.pixelSize: Theme.fsBody
                            font.weight: Font.DemiBold
                            color: Theme.text
                        }
                        Icon { anchors.verticalCenter: parent.verticalCenter; name: "chevronDown"; size: 14; color: Theme.text2 }
                    }
                }
                onClicked: {
                    const l = backend.layerIndex, c = backend.selected, s = root.stepIndex, t = root.type
                    Ui.pickApp(appId, function (id) {
                        root.guardedEdit(l, c, s, t, "value", id, null)
                    })
                }
            }
        }
    }

    // ---------------------------------------------------------------- open
    Component {
        id: openComp
        Labeled {
            label: "URL, file or folder"
            Field {
                id: openField
                Layout.fillWidth: true
                text: String(root.val("value", ""))
                placeholderText: "https://… or ~/Documents/notes.md"
                onTextEdited: root.edit("value", text)
                Connections {
                    target: root
                    function onActionChanged() { openField.text = String(root.val("value", "")) }
                }
            }
            Btn {
                iconName: "file"
                tip: "Choose a file"
                onClicked: {
                    const l = backend.layerIndex, c = backend.selected, s = root.stepIndex, t = root.type
                    Ui.pickFile(function (path) {
                        root.guardedEdit(l, c, s, t, "value", path, function () { if (openField) openField.text = path })
                    })
                }
            }
        }
    }

    // ---------------------------------------------------------------- layer
    Component {
        id: layerComp
        SettingRow {
            divider: false
            title: "Switch to"
            Select {
                implicitWidth: 230
                model: root.layerTargets.map(function (t) { return { id: t.value, label: t.label, icon: "layers" } })
                currentId: String(root.liveVal("value", "next"))
                onPicked: (id) => root.edit("value", id)
            }
        }
    }

    // ---------------------------------------------------------------- terminal
    Component {
        id: terminalComp
        ColumnLayout {
            spacing: 14
            Labeled {
                Layout.fillWidth: true
                label: "Folder"
                Field {
                    id: dirField
                    Layout.fillWidth: true
                    mono: true
                    text: String(root.val("dir", "~"))
                    onTextEdited: root.edit("dir", text)
                    Connections {
                        target: root
                        function onActionChanged() { dirField.text = String(root.val("dir", "~")) }
                    }
                }
                Btn {
                    iconName: "folder"
                    tip: "Choose a folder"
                    onClicked: {
                        const l = backend.layerIndex, c = backend.selected, s = root.stepIndex, t = root.type
                        Ui.pickFolder(dirField.text, function (path) {
                            root.guardedEdit(l, c, s, t, "dir", path, function () { if (dirField) dirField.text = path })
                        })
                    }
                }
            }
            Labeled {
                Layout.fillWidth: true
                label: "Command to run there (optional)"
                hint: "Opens a new terminal window in the folder and runs the command, e.g. folder “~/Coding/macropad”, command “claude”."
                Field {
                    id: termCmdField
                    Layout.fillWidth: true
                    mono: true
                    text: String(root.val("command", ""))
                    onTextEdited: root.edit("command", text)
                    Connections {
                        target: root
                        function onActionChanged() { termCmdField.text = String(root.val("command", "")) }
                    }
                }
            }
            SettingRow {
                Layout.fillWidth: true
                title: "Keep the terminal open afterwards"
                description: "Leaves you at a shell prompt when the command exits"
                Switch {
                    id: keepOpenSwitch
                    onToggled: root.edit("keep_open", checked)
                    Binding { target: keepOpenSwitch; property: "checked"; value: !!root.liveVal("keep_open", true) }
                }
            }
        }
    }

    // ---------------------------------------------------------------- wait
    Component {
        id: waitComp
        SettingRow {
            divider: false
            title: "Wait"
            description: "Gives a window time to open before the next step, e.g. 800 ms."
            Stepper {
                id: waitStepper
                onEdited: (v) => root.edit("value", v)
                Binding { target: waitStepper; property: "value"; value: parseInt(root.liveVal("value", 0)) || 0 }
            }
        }
    }
}
