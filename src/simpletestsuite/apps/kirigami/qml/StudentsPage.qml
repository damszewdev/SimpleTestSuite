import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    title: "Uczniowie"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing

        Controls.TextField {
            id: search
            Layout.fillWidth: true
            placeholderText: "Szukaj imienia, nazwiska lub indeksu"
        }
        Controls.Label {
            text: bridge.students.length + " uczniów"
            color: Kirigami.Theme.disabledTextColor
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: Kirigami.Units.smallSpacing
            model: bridge.students
            delegate: Controls.Frame {
                width: list.width
                visible: search.text.length === 0
                    || (modelData.full_name || "").toLowerCase().indexOf(search.text.toLowerCase()) >= 0
                    || (modelData.external_id || "").toLowerCase().indexOf(search.text.toLowerCase()) >= 0
                height: visible ? implicitHeight : 0
                background: Rectangle {
                    color: Kirigami.Theme.alternateBackgroundColor
                    radius: Kirigami.Units.smallSpacing
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: Kirigami.Units.smallSpacing
                    Controls.Label {
                        text: modelData.full_name
                        Layout.fillWidth: true
                    }
                    Controls.Label {
                        text: modelData.external_id || "—"
                        color: Kirigami.Theme.disabledTextColor
                    }
                    Controls.Label {
                        text: modelData.group || "—"
                        color: Kirigami.Theme.disabledTextColor
                        Layout.maximumWidth: 260
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
}
