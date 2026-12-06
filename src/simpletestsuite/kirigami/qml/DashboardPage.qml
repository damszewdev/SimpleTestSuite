import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    title: "Pulpit"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.largeSpacing

        Controls.Label {
            text: "SimpleTestSuite · prototyp Kirigami"
            font.pointSize: Kirigami.Units.gridUnit * 1.6
            font.bold: true
        }
        Controls.Label {
            text: "Ta sama baza, ten sam backend, inny interfejs."
            color: Kirigami.Theme.disabledTextColor
        }

        GridLayout {
            Layout.fillWidth: true
            columns: page.width > 900 ? 4 : 2

            Repeater {
                model: [
                    { label: "Pytania", key: "questions" },
                    { label: "Uczniowie", key: "students" },
                    { label: "Testy", key: "exams" },
                    { label: "Sprawdziany", key: "sessions" }
                ]
                delegate: Controls.Frame {
                    Layout.fillWidth: true
                    implicitHeight: Kirigami.Units.gridUnit * 5
                    background: Rectangle {
                        color: Kirigami.Theme.alternateBackgroundColor
                        radius: Kirigami.Units.smallSpacing
                    }
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: Kirigami.Units.largeSpacing
                        Controls.Label {
                            text: modelData.label
                            color: Kirigami.Theme.disabledTextColor
                        }
                        Controls.Label {
                            text: bridge.counts[modelData.key] || 0
                            font.pointSize: Kirigami.Units.gridUnit * 2
                            font.bold: true
                        }
                    }
                }
            }
        }

        Controls.Label {
            text: "Ostatnie sprawdziany"
            font.bold: true
            Layout.topMargin: Kirigami.Units.largeSpacing
        }

        Repeater {
            model: bridge.sessions.slice(0, 5)
            delegate: Controls.Frame {
                Layout.fillWidth: true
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
                        elide: Text.ElideRight
                    }
                    Controls.Label {
                        text: modelData.exam || "—"
                        color: Kirigami.Theme.disabledTextColor
                    }
                    Controls.Label {
                        text: modelData.date
                        color: Kirigami.Theme.disabledTextColor
                    }
                    Controls.Label {
                        text: modelData.status
                        color: Kirigami.Theme.disabledTextColor
                    }
                }
            }
        }

        Controls.Label {
            visible: bridge.sessions.length === 0
            text: "Brak sprawdzianów. Użyj „Wczytaj przykład” w menu."
            color: Kirigami.Theme.disabledTextColor
        }

        Controls.Label {
            visible: bridge.error.length > 0
            text: bridge.error
            color: Kirigami.Theme.negativeTextColor
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Item { Layout.fillHeight: true }
    }
}
