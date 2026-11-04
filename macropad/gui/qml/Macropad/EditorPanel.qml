import QtQuick
import QtQuick.Layouts

// The right-hand side: what the selected key does on the current layer, and the key itself.
ColumnLayout {
    id: root
    readonly property var ed: backend.editor
    signal confirmWrite(bool factoryDefault)
    spacing: Theme.gap

    Card {
        Layout.fillWidth: true
        implicitHeight: actionCol.implicitHeight + padTop + padBottom
        ColumnLayout {
            id: actionCol
            width: parent.width
            spacing: 0

            CardHead {
                Layout.fillWidth: true
                icon: root.ed.icon || ""
                accentTile: true
                title: {
                    const p = backend.pad       // follows "Key name" as it is typed
                    for (let i = 0; i < p.length; i++)
                        if (p[i].id === root.ed.id) return p[i].label
                    return root.ed.label || ""
                }
                subtitle: "On layer “" + (root.ed.layerName || "") + "” · " + (root.ed.typeLabel || "")
                Btn {
                    iconName: "play"
                    text: "Test"
                    tip: "Run this action now, as if the key was pressed"
                    iconOnly: false
                    onClicked: backend.test()
                }
            }

            SectionTitle { text: "When pressed" }
            SettingRow {
                Layout.fillWidth: true
                divider: false
                title: "Action"
                Select {
                    implicitWidth: 230
                    model: root.ed.types || []
                    currentId: root.ed.type || ""
                    onPicked: (id) => backend.setType(id)
                }
            }

            // Recreated whenever the editor is rebuilt, so the fields always show the current action.
            Repeater {
                model: [root.ed]
                delegate: ColumnLayout {
                    required property var modelData
                    readonly property var e: modelData
                    Layout.fillWidth: true
                    spacing: 14

                    ActionFields {
                        visible: e.type !== "sequence"
                        Layout.fillWidth: true
                        type: e.type
                        action: e.action
                        layerTargets: e.layerTargets
                        onEdit: (field, value) => backend.setField(field, value)
                    }
                    StepsEditor {
                        visible: e.type === "sequence"
                        Layout.fillWidth: true
                        steps: e.steps
                        stepTypes: e.stepTypes
                        layerTargets: e.layerTargets
                        openStep: e.openStep
                    }
                    Labeled {
                        visible: !!e.hasName
                        Layout.fillWidth: true
                                                label: "Short name (optional)"
                        Field {
                            Layout.fillWidth: true
                            text: e.action && e.action.name ? e.action.name : ""
                            placeholderText: "Shown on the key, e.g. “Copy”"
                            onTextEdited: backend.setField("name", text)
                        }
                    }
                    Rectangle {      // .inline-hint: inherited from the base layer
                        visible: e.inherit.show
                        Layout.fillWidth: true
                        implicitHeight: inh.implicitHeight + 20
                        radius: 12
                        color: Theme.alpha(Theme.accent, 0.12)
                        ColumnLayout {
                            id: inh
                            x: 14; y: 10
                            width: parent.width - 28
                            spacing: 2
                            Text { Layout.fillWidth: true; text: e.inherit.title; wrapMode: Text.WordWrap; font.pixelSize: Theme.fsBody; font.weight: Font.DemiBold; color: Theme.text }
                            Text { Layout.fillWidth: true; text: e.inherit.subtitle; wrapMode: Text.WordWrap; font.pixelSize: Theme.fsCallout; color: Theme.text2 }
                        }
                    }
                    ColumnLayout {      // any single step-able action can grow into a chain
                        visible: !!e.canChain
                        Layout.fillWidth: true
                        spacing: 4
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.hairline; Layout.bottomMargin: 6 }
                        StepTypeButton { text: "Add another step"; stepTypes: e.stepTypes }
                        Text {
                            Layout.fillWidth: true
                            Layout.leftMargin: 4
                            text: "Turns this into a chain: what is set above runs first, then the new step."
                            wrapMode: Text.WordWrap
                            font.pixelSize: Theme.fsCallout
                            color: Theme.text3
                        }
                    }
                }
            }
        }
    }

    Card {
        Layout.fillWidth: true
        implicitHeight: keyCol.implicitHeight + padTop + padBottom
        ColumnLayout {
            id: keyCol
            width: parent.width
            spacing: 14
            CardHead { Layout.fillWidth: true; icon: "keyboard"; title: "Key"; subtitle: "Its name here, and what the pad itself sends" }
            Repeater {
                model: [root.ed]
                delegate: Labeled {
                    required property var modelData
                    Layout.fillWidth: true
                    label: "Key name"
                    Field {
                        Layout.fillWidth: true
                        text: modelData.label || ""
                        onTextEdited: backend.setLabel(text)
                    }
                }
            }
            HardwareSection {
                Layout.fillWidth: true
                editor: root.ed
                onConfirmWrite: (f) => root.confirmWrite(f)
            }
        }
    }
}
