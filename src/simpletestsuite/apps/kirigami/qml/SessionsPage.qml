import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    title: "Sprawdziany"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing

        Controls.Label {
            text: bridge.sessions.length + " sprawdzianów"
            color: Kirigami.Theme.disabledTextColor
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: Kirigami.Units.smallSpacing
            model: bridge.sessions
            delegate: Controls.Frame {
                width: list.width
                background: Rectangle {
                    color: Kirigami.Theme.alternateBackgroundColor
                    radius: Kirigami.Units.smallSpacing
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: Kirigami.Units.smallSpacing
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Controls.Label {
                            text: modelData.name
                            font.bold: true
                        }
                        Controls.Label {
                            text: (modelData.exam || "—") + " · " + modelData.date
                            color: Kirigami.Theme.disabledTextColor
                        }
                    }
                    Controls.Label {
                        text: modelData.scanned + "/" + modelData.copies
                        color: Kirigami.Theme.disabledTextColor
                    }
                    Controls.Label {
                        text: modelData.status
                        color: Kirigami.Theme.disabledTextColor
                    }
                }
            }
        }
    }
}
