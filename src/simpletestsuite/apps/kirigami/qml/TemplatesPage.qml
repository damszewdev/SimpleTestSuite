import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    title: "Szablony"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing

        Controls.Label {
            text: "Szablony są współdzielone z wersją PySide."
            color: Kirigami.Theme.disabledTextColor
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: Kirigami.Units.smallSpacing
            model: bridge.templates
            delegate: Controls.Frame {
                width: list.width
                background: Rectangle {
                    color: Kirigami.Theme.alternateBackgroundColor
                    radius: Kirigami.Units.smallSpacing
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: Kirigami.Units.smallSpacing
                    Controls.Label {
                        text: modelData.name
                        Layout.fillWidth: true
                    }
                    Controls.Label {
                        text: modelData.builtin ? "wbudowany" : "własny"
                        color: Kirigami.Theme.disabledTextColor
                    }
                    Controls.Label {
                        text: (modelData.layout || {}).page
                            ? modelData.layout.page.size : ""
                        color: Kirigami.Theme.disabledTextColor
                    }
                }
            }
        }
    }
}
