# SPDX-License-Identifier: GPL-3.0-only
import runpy
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtTest import QTest
from PyQt6.QtCore import QTimer

if __name__ == '__main__':
    ui = runpy.run_path('control_center.pyw')
    app = ui['QApplication']([])
    ui['config'].LOCAL.mkdir(parents=True,exist_ok=True)
    app.setStyle('Fusion')
    app.setStyleSheet(ui['STYLE'])
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    ui['monitor'].DB = Path(tmp.name)/'test.sqlite'
    dialog = ui['SignIn']()
    if not dialog.exec():
        raise SystemExit('Live test cancelled')
    w = ui['App'](dialog.session)
    w.show()
    try:
        QTest.qWait(9000)
        print('coverage',len(w.clients),len(w.m.sampler.counters),len(w.m.sampler.ports),w.m.sampler.mesh)
        assert w.clients and w.m.sampler.health
        for i,b in enumerate(w.nav):
            b.click()
            QTest.qWait(200)
            assert w.pages.currentIndex()==i
            if len(sys.argv)>1:
                w.grab().scaledToWidth(980).save(sys.argv[1]+str(i)+'.png')
            if i==1:
                w.inventory.selectRow(0)
                w.trust_button.click()
                assert w.db.execute('select count(*) from clients where trusted=1').fetchone()[0]==1
            if i==2:
                assert len(w.tree_nodes)==len(w.clients)
            if i==3:
                for j in range(5):
                    w.group.setCurrentIndex(j)
                    assert w.usage.rowCount()
            if i==4:
                assert w.port_info.rowCount()==5
            if i==5:
                assert w.events.rowCount()
        w.show_bindings()
        for _ in range(100):
            QTest.qWait(100)
            if not w.busy:
                break
        assert not w.busy and 'router rules.' in w.block_note.text(),w.block_note.text()
        w.block_dialog.hide()
        with patch.object(w,'confirm',return_value=True),patch.object(w,'request_rules') as request:
            QTimer.singleShot(100,lambda:app.activeModalWidget().accept())
            w.schedule('02:11:22:33:44:55','10.77.0.10','Demo')
            assert request.call_args.args[1][-1]['Week']=='127'
        print('PASS')
    finally:
        w.close()
