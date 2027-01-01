"""Tray helper isolated from the GTK4 process (AyatanaAppIndicator3, PyQt6, or AppIndicator3)."""
from i18n import t, set_language
import json
from pathlib import Path
import sys
import threading


def emit(event, **values):
    try:
        print(json.dumps({'event': event, **values}), flush=True)
    except BrokenPipeError:
        return False
    return True


def _run_qt():
    from PyQt6 import QtCore, QtGui, QtWidgets

    app = QtWidgets.QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    app.setDesktopFileName('io.github.llanocontrol.App')
    app.setApplicationName('Llano Control')

    if not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
        emit('connection', connected=False)
        return 1

    icon_file = Path(__file__).resolve().parent.parent / 'packaging' / 'appimage' / 'llano-control.svg'
    icon = QtGui.QIcon(str(icon_file)) if icon_file.exists() else QtGui.QIcon.fromTheme('utilities-system-monitor')
    if icon.isNull():
        icon = QtGui.QIcon.fromTheme('utilities-system-monitor')

    tray = QtWidgets.QSystemTrayIcon(icon, app)
    tray.setToolTip('Llano Control')

    menu = QtWidgets.QMenu()
    show_action = menu.addAction(t('Abrir Llano Control'))
    show_action.triggered.connect(lambda: emit('show'))
    menu.addSeparator()
    cpu_row = menu.addAction(t('CPU: — °C'))
    cpu_row.setEnabled(False)
    gpu_row = menu.addAction(t('GPU: — °C'))
    gpu_row.setEnabled(False)
    menu.addSeparator()
    quit_action = menu.addAction(t('Salir'))
    quit_action.triggered.connect(lambda: emit('quit'))
    tray.setContextMenu(menu)

    def on_activated(reason):
        if reason in (
            QtWidgets.QSystemTrayIcon.ActivationReason.Trigger,
            QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            emit('show')

    tray.activated.connect(on_activated)
    tray.show()
    emit('connection', connected=True)

    class Bridge(QtCore.QObject):
        message = QtCore.pyqtSignal(dict)
        closed = QtCore.pyqtSignal()

    bridge = Bridge()
    last_tip = [None]

    def update(data):
        if data.get('quit'):
            app.quit()
            return
        if data.get('language') in ('es', 'en'):
            set_language(data['language'])
        show_action.setText(t('Abrir Llano Control'))
        quit_action.setText(t('Salir'))
        cpu, gpu = data.get('cpu'), data.get('gpu')

        def display(value):
            return '—' if value is None else str(round(value))

        cpu_row.setText('CPU: ' + display(cpu) + ' °C')
        gpu_row.setText('GPU: ' + display(gpu) + ' °C · ' + t(data.get('gpu_name', 'No disponible')))
        tip = 'Llano Control · CPU ' + display(cpu) + '° · GPU ' + display(gpu) + '°'
        if tip != last_tip[0]:
            tray.setToolTip(tip)
            last_tip[0] = tip

    bridge.message.connect(update)
    bridge.closed.connect(app.quit)

    def read_input():
        try:
            for line in sys.stdin:
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                bridge.message.emit(data)
        finally:
            bridge.closed.emit()

    threading.Thread(target=read_input, daemon=True).start()
    return app.exec()


def _run_gtk(Indicator, Gtk, GLib):
    if not Gtk.init_check()[0]:
        return 1
    indicator = Indicator.Indicator.new(
        'llano-control', 'utilities-system-monitor', Indicator.IndicatorCategory.HARDWARE
    )
    indicator.set_status(Indicator.IndicatorStatus.ACTIVE)
    indicator.set_title('Llano Control')
    menu = Gtk.Menu()
    show = Gtk.MenuItem(label=t('Abrir Llano Control'))
    show.connect('activate', lambda *_: emit('show'))
    menu.append(show)
    menu.append(Gtk.SeparatorMenuItem())
    rows = []
    for label in ('CPU: — °C', 'GPU: — °C'):
        item = Gtk.MenuItem(label=t(label))
        item.set_sensitive(False)
        menu.append(item)
        rows.append(item)
    menu.append(Gtk.SeparatorMenuItem())
    quit_item = Gtk.MenuItem(label=t('Salir'))
    quit_item.connect('activate', lambda *_: emit('quit'))
    menu.append(quit_item)
    menu.show_all()
    indicator.set_menu(menu)
    indicator.set_secondary_activate_target(show)
    indicator.connect('connection-changed', lambda _, connected: emit('connection', connected=connected))
    emit('connection', connected=indicator.get_property('connected'))

    last_indicator = [None]

    def set_label(item, text):
        if item.get_label() != text:
            item.set_label(text)

    def update(data):
        if data.get('quit'):
            Gtk.main_quit()
            return False
        if data.get('language') in ('es', 'en'):
            set_language(data['language'])
        set_label(show, t('Abrir Llano Control'))
        set_label(quit_item, t('Salir'))
        cpu, gpu = data.get('cpu'), data.get('gpu')

        def display(value):
            return '—' if value is None else str(round(value))

        set_label(rows[0], 'CPU: ' + display(cpu) + ' °C')
        set_label(rows[1], 'GPU: ' + display(gpu) + ' °C · ' + t(data.get('gpu_name', 'No disponible')))
        text = 'CPU ' + display(cpu) + '° · GPU ' + display(gpu) + '° · V12 — RPM'
        if text != last_indicator[0]:
            indicator.set_label(text, 'CPU 100° · GPU 100° · V12 2800 RPM')
            indicator.set_icon_full('utilities-system-monitor', text)
            last_indicator[0] = text
        return False

    def read_input():
        try:
            for line in sys.stdin:
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                GLib.idle_add(update, data)
        finally:
            GLib.idle_add(Gtk.main_quit)

    threading.Thread(target=read_input, daemon=True).start()
    Gtk.main()
    return 0


def main():
    import gi

    try:
        gi.require_version('Gtk', '3.0')
        gi.require_version('AyatanaAppIndicator3', '0.1')
        from gi.repository import Gtk, GLib, AyatanaAppIndicator3 as Indicator
        return _run_gtk(Indicator, Gtk, GLib)
    except ValueError:
        pass
    try:
        return _run_qt()
    except ImportError:
        pass
    gi.require_version('Gtk', '3.0')
    gi.require_version('AppIndicator3', '0.1')
    from gi.repository import Gtk, GLib, AppIndicator3 as Indicator
    return _run_gtk(Indicator, Gtk, GLib)


if __name__ == '__main__':
    sys.exit(main())
