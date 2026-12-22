# SPDX-License-Identifier: GPL-3.0-only
"""One-time migration from the original Windows app. Never overwrite newer data."""
from PyQt6.QtCore import QLockFile, QSettings
from router_config import APP_NAME

PREVIOUS = 'NetScope'


def migrate(folder):
    marker = folder / '.migrated'
    if marker.exists():
        return
    prefix = PREVIOUS + '-'
    lock = QLockFile(str(folder.parent / (prefix+'history.sqlite3.lock')))
    lock.setStaleLockTime(0)
    if not lock.tryLock():
        raise OSError('Previous version in use')
    try:
        files = ['login.dpapi','router.xml','aliases.json','devices.json','oui.json']
        if not (folder / 'history.sqlite3').exists():
            files += ['history.sqlite3-wal','history.sqlite3-shm','history.sqlite3']
        for filename in files:
            source = folder.parent / (prefix+filename)
            target = folder / filename
            if source.is_file() and not target.exists():
                source.rename(target)
        old = QSettings(PREVIOUS,'Desktop')
        new = QSettings(APP_NAME,'Desktop')
        if old.contains('alerts') and not new.contains('alerts'):
            new.setValue('alerts',old.value('alerts',type=bool))
            new.sync()
        marker.touch()
    finally:
        lock.unlock()
