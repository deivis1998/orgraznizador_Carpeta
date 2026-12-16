import sys

from PySide6.QtWidgets import QApplication

from organizador.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Organizador Windows")
    app.setOrganizationName("Organizador Windows")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
