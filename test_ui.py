# SPDX-License-Identifier: GPL-3.0-only
import runpy
import sys
from unittest.mock import patch
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt, QPoint

if __name__ == '__main__':
    ui = runpy.run_path('control_center.pyw')
    app = ui['QApplication']([])
    ui['config'].LOCAL.mkdir(parents=True,exist_ok=True)
    app.setStyle('Fusion')
    app.setStyleSheet(ui['STYLE'])
    dialog = ui['SignIn']()
    if not dialog.exec():
        raise SystemExit('Live test cancelled')
    w = ui['App'](dialog.session)
    w.show()
    try:
        QTest.qWait(5500)
        assert w.clients and w.rows, (w.m.router,w.m.capture)
        w.show_blocks()
        for _ in range(120):
            QTest.qWait(100)
            if not w.busy:
                break
        assert not w.busy and 'router rules.' in w.block_note.text(),w.block_note.text()
        assert w.remove_btn.isEnabled() is False
        w.block_dialog.hide()
        from PyQt6.QtWidgets import QMenu
        from PyQt6.QtCore import QTimer
        def reject():
            app.activeModalWidget().reject()
        QTimer.singleShot(100,reject)
        assert not w.confirm('Test','Cancel')
        ips = {ip.toString() for ip in ui['QNetworkInterface'].allAddresses()}
        local = next((i for i,k in enumerate(w.devices.keys) if w.clients[k][0] in ips),None)
        if local is not None:
            def verify_menu(menu,pos):
                assert not any(a.isEnabled() for a in menu.actions()[:2])
                return None
            with patch.object(QMenu,'exec',verify_menu):
                w.client_menu(w.devices.visualItemRect(w.devices.item(local,0)).center())
        w.reset()
        remote = next((i for i,k in enumerate(w.devices.keys) if w.clients[k][0] not in ips and w.clients[k][0]!='0.0.0.0'),None)
        if remote is not None:
            for choice in (0,1):
                def choose_rule(menu,pos):
                    return menu.actions()[choice]
                with patch.object(QMenu,'exec',choose_rule), patch.object(w,'request_rules') as request, patch.object(w,'confirm',return_value=False) as confirm:
                    pos = w.devices.visualItemRect(w.devices.item(remote,0)).center()
                    w.client_menu(pos)
                    confirm.assert_called_once()
                    request.assert_not_called()
                    confirm.return_value = True
                    w.client_menu(pos)
                    request.assert_called_once_with('block',(('Wi-Fi','Internet')[choice],w.devices.keys[remote],w.clients[w.devices.keys[remote]][0]))
            w.reset()
        for table in (w.devices,w.peers):
            for col in (2,3):
                h = table.horizontalHeader()
                for reverse in (False,True):
                    QTest.mouseClick(h.viewport(),Qt.MouseButton.LeftButton,pos=QPoint(h.sectionViewportPosition(col)+12,12))
                    w.tick()
                    values = {k:v[col] for k,v,_,_ in table.records}
                    assert table.reverse==reverse and table.sort_col==col
                    assert [values[k] for k in table.keys]==sorted(values.values(),reverse=reverse)
                    for i,mac in enumerate(w.devices.keys):
                        active = any(w.clients[mac][3:5])
                        icon = w.devices.item(i,0).icon().pixmap(10,10).toImage()
                        assert bool(icon.pixelColor(5,5).alpha()) == active
        with patch.object(ui['QApplication'],'clipboard') as clipboard:
            for index in range(min(2,len(w.devices.keys))):
                w.choose(index,0)
                assert w.copy_bar.isVisible()
                for field,value in [('name',w.title.text()),('IP',w.clients[w.selected][0]),('MAC',w.selected)]:
                    btn = w.copy_buttons[field]
                    clipboard.return_value.setText.reset_mock()
                    btn.click()
                    if value=='0.0.0.0':
                        clipboard.return_value.setText.assert_not_called()
                    else:
                        clipboard.return_value.setText.assert_called_once_with(value)
        w.mode.setCurrentIndex(1)
        w.pause.click()
        w.reset()
        assert not w.copy_bar.isVisible()
        w.resize(1167,820)
        QTest.qWait(300)
        print(w.size(),len(w.clients),len(w.rows),'PASS')
        if len(sys.argv)>1:
            w.grab().save(sys.argv[1])
    finally:
        w.close()
