import QtQuick
import QtQuick.Layouts

// The editor for one action (or one chain step). Edits leave through edit(field, value).
ColumnLayout {
    id: root
    property string type: "none"
    property var action: ({})
    property var layerTargets: []
    signal edit(string field, var value)
    spacing: 14

    function val(k, d) { return root.action && root.action[k] !== undefined ? root.action[k] : d }

    // ---------------------------------------------------------------- shortcut
    Labeled {
        id: shortcutLabeled
        visible: root.type === "shortcut"
        Layout.fillWidth: true
        label: "Keys"
        readonly property var check: root.type === "shortcut" ? backend.validateShortcut(keysField.text, backend.revision) : ({ ok: true, preview: "", error: "" })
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
            text: root.type === "shortcut" ? String(root.val("value", "")) : ""
            placeholderText: "ctrl+shift+t"
            onTextEdited: root.edit("value", text)
        }
        Btn {
            iconName: "record"
            text: "Record"
            onClicked: Ui.recordShortcut(function (combo) { keysField.text = combo; root.edit("value", combo) })
        }
    }

    // ---------------------------------------------------------------- text
    Labeled {
        visible: root.type === "text"
        Layout.fillWidth: true
        label: "Text to type"
        hint: "ASCII is typed directly. Text with other characters (emoji, accents) goes through the clipboard and Ctrl+V."
        TextBox {
            Layout.fillWidth: true
            text: root.type === "text" ? String(root.val("value", "")) : ""
            onTextChanged: if (activeFocus) root.edit("value", text)
        }
    }

    // ---------------------------------------------------------------- command
    Labeled {
        visible: root.type === "command"
        Layout.fillWidth: true
        label: "Shell command"
        hint: "Runs via sh -c in your home directory, e.g. “nautilus ~/Downloads” or “playerctl next”."
        Field {
            Layout.fillWidth: true
            mono: true
            text: root.type === "command" ? String(root.val("value", "")) : ""
            placeholderText: "playerctl next"
            onTextEdited: root.edit("value", text)
        }
    }

    // ---------------------------------------------------------------- app
    SettingRow {
        visible: root.type === "app"
        Layout.fillWidth: true
        divider: false
        title: "Application"
        description: root.type === "app" && root.val("value", "") === "" ? "No app chosen yet" : ""
        Btn {
            id: appBtn
            readonly property string appId: root.type === "app" ? String(root.val("value", "")) : ""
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
            onClicked: Ui.pickApp(appId, function (id) { root.edit("value", id) })
        }
    }

    // ---------------------------------------------------------------- open
    Labeled {
        visible: root.type === "open"
        Layout.fillWidth: true
        label: "URL, file or folder"
        Field {
            id: openField
            Layout.fillWidth: true
            text: root.type === "open" ? String(root.val("value", "")) : ""
            placeholderText: "https://… or ~/Documents/notes.md"
            onTextEdited: root.edit("value", text)
        }
        Btn {
            iconName: "file"
            tip: "Choose a file"
            onClicked: Ui.pickFile(function (path) { openField.text = path; root.edit("value", path) })
        }
    }

    // ---------------------------------------------------------------- layer
    SettingRow {
        visible: root.type === "layer"
        Layout.fillWidth: true
        divider: false
        title: "Switch to"
        Select {
            implicitWidth: 230
            model: root.layerTargets.map(function (t) { return { id: t.value, label: t.label, icon: "layers" } })
            currentId: root.type === "layer" ? String(root.val("value", "next")) : ""
            onPicked: (id) => root.edit("value", id)
        }
    }

    // ---------------------------------------------------------------- terminal
    ColumnLayout {
        visible: root.type === "terminal"
        Layout.fillWidth: true
        spacing: 14
        Labeled {
            Layout.fillWidth: true
            label: "Folder"
            Field {
                id: dirField
                Layout.fillWidth: true
                mono: true
                text: root.type === "terminal" ? String(root.val("dir", "~")) : ""
                onTextEdited: root.edit("dir", text)
            }
            Btn {
                iconName: "folder"
                tip: "Choose a folder"
                onClicked: Ui.pickFolder(dirField.text, function (path) { dirField.text = path; root.edit("dir", path) })
            }
        }
        Labeled {
            Layout.fillWidth: true
            label: "Command to run there (optional)"
            hint: "Opens a new terminal window in the folder and runs the command, e.g. folder “~/Coding/macropad”, command “claude”."
            Field {
                Layout.fillWidth: true
                mono: true
                text: root.type === "terminal" ? String(root.val("command", "")) : ""
                onTextEdited: root.edit("command", text)
            }
        }
        SettingRow {
            Layout.fillWidth: true
            title: "Keep the terminal open afterwards"
            description: "Leaves you at a shell prompt when the command exits"
            Switch {
                checked: root.type === "terminal" ? !!root.val("keep_open", true) : false
                onToggled: root.edit("keep_open", checked)
            }
        }
    }

    // ---------------------------------------------------------------- wait
    SettingRow {
        visible: root.type === "wait"
        Layout.fillWidth: true
        divider: false
        title: "Wait"
        description: "Gives a window time to open before the next step, e.g. 800 ms."
        Stepper {
            value: root.type === "wait" ? (parseInt(root.val("value", 0)) || 0) : 0
            onEdited: (v) => root.edit("value", v)
        }
    }
}
