import QtQuick
import QtQuick.Layouts

// Choose an installed app (from the XDG .desktop files), with search.
Sheet {
    id: root
    property string current: ""
    property var done: null
    property var results: []
    property bool _resetting: false
    title: "Choose an app"
    preferredWidth: 440
    onOpened: {
        _resetting = true
        search.text = ""
        _resetting = false
        results = backend.searchApps("")
        search.forceActiveFocus()
        positionOnCurrent()
    }
    onClosed: done = null
    function positionOnCurrent() {
        for (let i = 0; i < results.length; i++)
            if (results[i].id === current) { list.currentIndex = i; list.positionViewAtIndex(i, ListView.Center); return }
        list.currentIndex = results.length > 0 ? 0 : -1
    }
    function pick(id) {
        const cb = done
        close()
        if (cb && id) cb(id)
    }

    ColumnLayout {
        width: parent.width
        spacing: 10
        Field {
            id: search
            Layout.fillWidth: true
            placeholderText: "Search apps"
            leftPadding: 34
            onTextChanged: if (!root._resetting) { root.results = backend.searchApps(text); list.currentIndex = root.results.length > 0 ? 0 : -1 }
            Keys.onDownPressed: if (list.count > 0) { list.forceActiveFocus(); list.currentIndex = Math.min(list.count - 1, Math.max(0, list.currentIndex + 1)) }
            onAccepted: if (root.results.length && list.currentIndex >= 0 && list.currentIndex < root.results.length) root.pick(root.results[list.currentIndex].id)
            Icon { x: 11; anchors.verticalCenter: parent.verticalCenter; name: "search"; size: 15; color: Theme.text3 }
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: 340
            clip: true
            model: root.results
            spacing: 1
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 0
            Keys.onUpPressed: (e) => {
                if (currentIndex <= 0) search.forceActiveFocus()
                else e.accepted = false
            }
            Keys.onReturnPressed: if (currentIndex >= 0 && currentIndex < root.results.length) root.pick(root.results[currentIndex].id)
            Keys.onEnterPressed: if (currentIndex >= 0 && currentIndex < root.results.length) root.pick(root.results[currentIndex].id)
            delegate: MenuItem {
                required property int index
                required property var modelData
                width: ListView.view.width
                text: modelData.name
                meta: modelData.id
                imageSource: modelData.icon ? "image://appicon/" + modelData.icon : ""
                iconName: modelData.icon ? "" : "apps"
                current: modelData.id === root.current
                highlighted: ListView.isCurrentItem && list.activeFocus
                onClicked: root.pick(modelData.id)
            }
            Text {
                anchors.centerIn: parent
                visible: list.count === 0
                text: "No apps match “" + search.text + "”"
                font.pixelSize: Theme.fsBody
                color: Theme.text2
            }
        }
    }
    actions: [ Btn { text: "Cancel"; onClicked: root.close() } ]
}
