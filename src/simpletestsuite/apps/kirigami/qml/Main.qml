import QtQuick
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root

    title: "SimpleTestSuite · Kirigami"
    width: 1180
    height: 820

    property var pageCache: ({})

    function openPage(name) {
        var component = pageCache[name]
        if (!component) {
            component = Qt.createComponent(Qt.resolvedUrl(name + ".qml"))
            pageCache[name] = component
        }
        if (component.status === Component.Error) {
            console.error(component.errorString())
            return
        }
        pageStack.clear()
        pageStack.push(component)
    }

    globalDrawer: Kirigami.GlobalDrawer {
        title: "SimpleTestSuite"
        titleIcon: "applications-education"
        actions: [
            Kirigami.Action {
                text: "Pulpit"
                icon.name: "go-home"
                onTriggered: root.openPage("DashboardPage")
            },
            Kirigami.Action {
                text: "Pytania"
                icon.name: "view-list-details"
                onTriggered: root.openPage("QuestionsPage")
            },
            Kirigami.Action {
                text: "Uczniowie"
                icon.name: "user-group"
                onTriggered: root.openPage("StudentsPage")
            },
            Kirigami.Action {
                text: "Zbiór pytań"
                icon.name: "x-office-document"
                onTriggered: root.openPage("ExamsPage")
            },
            Kirigami.Action {
                text: "Sprawdziany"
                icon.name: "view-calendar"
                onTriggered: root.openPage("SessionsPage")
            },
            Kirigami.Action {
                text: "Szablony"
                icon.name: "document-new"
                onTriggered: root.openPage("TemplatesPage")
            },
            Kirigami.Action {
                text: "Ustawienia"
                icon.name: "settings-configure"
                onTriggered: root.openPage("SettingsPage")
            },
            Kirigami.Action {
                text: "Wczytaj przykład"
                icon.name: "document-open"
                onTriggered: bridge.loadDemo()
            },
            Kirigami.Action {
                text: "Zamknij"
                icon.name: "application-exit"
                shortcut: StandardKey.Quit
                onTriggered: Qt.quit()
            }
        ]
    }

    Component.onCompleted: root.openPage("DashboardPage")
}
