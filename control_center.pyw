# SPDX-License-Identifier: GPL-3.0-only
import time
import sys
import monitor
import router_config as config
from signin import SignIn
from access import WIFI, NET
from PyQt6.QtNetwork import QNetworkInterface
from PyQt6.QtWidgets import QMenu, QMessageBox, QDialog
from PyQt6.QtCore import Qt, QTimer, QPointF, QRectF, QSize
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QLinearGradient, QFont, QShortcut, QKeySequence
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QComboBox,
    QLineEdit, QVBoxLayout, QHBoxLayout, QFrame, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QInputDialog, QSplitter, QToolTip)

PURPLE, MINT = '#999cff', '#65d8be'
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
STYLE = """
* {color:#ebebf4; font: 13px 'Segoe UI';}
QWidget#root {background:#13131b}
QFrame#panel {background:#1c1c26;border:1px solid #32323f;border-radius:12px}
QFrame#card {background:#262633;border-radius:10px}
QLabel#title {font-size:16px;font-weight:600}
QLabel#muted {color:#9999ad;font-size:12px}
QLabel#brand {font-size:19px;font-weight:700}
QPushButton,QComboBox,QLineEdit {background:#282835;border:1px solid transparent;border-radius:14px;padding:6px 12px;font-weight:500}
QPushButton:hover,QComboBox:hover {background:#39394c}
QPushButton:checked {background:#a2a4ff;color:#151639;font-weight:600}
QComboBox {padding-right:23px}
QComboBox::drop-down {width:23px;border:0} QComboBox::down-arrow {width:8px;height:8px}
QComboBox QAbstractItemView {background:#262633;selection-background-color:#444569}
QLineEdit {background:#22222e;border-radius:9px;font-weight:400}
QLineEdit:focus {border:1px solid #8588e0}
QTableWidget {background:transparent;border:none;outline:0;selection-background-color:#363754;selection-color:white}
QTableWidget::item {border:0;padding:3px}
QTableWidget::item:hover {background:#2b2b3c}
QHeaderView,QHeaderView::section {background:#20202b;color:#b6b6cc;border:none;padding:0px 3px;font-weight:600;font-size:12px}
QScrollBar:vertical {background:transparent;width:6px}
QScrollBar::handle:vertical {background:#454558;min-height:20px;border-radius:3px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QSplitter::handle {background:transparent}
QToolTip {color:white;background:#323247;padding:5px;border:1px solid #52526a}
QMenu,QDialog,QMessageBox {background:#20202b;color:#ebebf4}
QMenu::item {padding:8px 20px}
QMenu::item:selected {background:#424365}
QMenu::item:disabled {color:#858595}
"""


def fmt(n, unit='bps'):
    i = 0
    while n >= 1000 and i < 4:
        i += 1
        n /= 1000
    return (f'{n:.2f}' if i else str(round(n)))+' '+['','k','M','G','T'][i]+unit


def clock(t):
    return time.strftime('%H:%M:%S', time.localtime(t))


def box(parent, horizontal=False, pad=0, gap=9):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setContentsMargins(pad,pad,pad,pad)
    layout.setSpacing(gap)
    return layout


def row(layout):
    line = box(None,True)
    layout.addLayout(line)
    return line


def put(layout, widget, stretch=0):
    layout.addWidget(widget,stretch)
    return widget


def label(layout,text,style='muted',stretch=0):
    w = put(layout,QLabel(text),stretch)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(style)
    return w


def button(layout,text,fn,check=False):
    w = put(layout,QPushButton(text))
    w.setCheckable(check)
    w.clicked.connect(fn)
    return w


def combo(layout,items,index=0):
    w = put(layout,QComboBox())
    w.addItems(items)
    w.setCurrentIndex(index)
    return w


class Graph(QWidget):
    def __init__(self):
        super().__init__()
        self.points = []
        self.mouse = None
        self.setMouseTracking(True)
        self.setMinimumHeight(155)

    def mouseMoveEvent(self,e):
        self.mouse = e.position().x()
        self.update()

    def leaveEvent(self,e):
        self.mouse = None
        self.update()

    def paintEvent(self,e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(QFont('Segoe UI',9))
        x0, width, floor = 9, self.width()-95, self.height()-32
        if not self.points:
            p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'Collecting samples…')
            return
        peak = max(1000,max(max(v[1:]) for v in self.points)*1.13)
        end = self.points[-1][0]
        start = min(end-30,self.points[0][0])
        coords = [(x0+width*(t-start)/(end-start),t,d,u) for t,d,u in self.points]
        for i in range(5):
            y = int(14+(floor-14)*i/4)
            p.setPen(QColor('#282834'))
            p.drawLine(x0,y,x0+width,y)
            p.setPen(QColor('#9494a9'))
            p.drawText(x0+width+9,y+4,fmt(peak*(4-i)/4))
        for i in range(6):
            x = x0+width*i/5
            p.drawText(int(max(0,x-23)),floor+22,clock(start+(end-start)*i/5))
        for j,color in [(2,PURPLE),(3,MINT)]:
            if j not in self.series:
                continue
            path = QPainterPath()
            for k,pt in enumerate(coords):
                x,y = pt[0], floor-(floor-14)*pt[j]/peak
                if k:
                    path.lineTo(x,y)
                else:
                    path.moveTo(x,y)
            area = QPainterPath(path)
            area.lineTo(x,floor)
            area.lineTo(coords[0][0],floor)
            grad = QLinearGradient(0,0,0,floor)
            tint = QColor(color)
            tint.setAlpha(100)
            grad.setColorAt(0,tint)
            tint.setAlpha(4)
            grad.setColorAt(1,tint)
            p.fillPath(area,grad)
            pen = p.pen()
            pen.setColor(QColor(color))
            pen.setWidthF(1.7)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(x,y),3,3)
        if self.mouse is not None:
            x,t,d,u = min(coords,key=lambda v:abs(v[0]-self.mouse))
            p.setPen(QColor('#767692'))
            p.drawLine(int(x),8,int(x),floor)
            rect = QRectF(min(x+5,self.width()-268),4,264,31)
            p.setBrush(QColor('#27273b'))
            p.drawRoundedRect(rect,8,8)
            p.setPen(QColor('white'))
            p.drawText(rect,Qt.AlignmentFlag.AlignCenter,f'{clock(t)}    ↓ {fmt(d)}    ↑ {fmt(u)}')


class Grid(QTableWidget):
    def __init__(self, names, widths, default, height):
        super().__init__(0,len(names))
        self.names = names
        if names[0] == 'Device':
            self.setIconSize(QSize(10,10))
            dot = QPixmap(40,40)
            dot.fill(Qt.GlobalColor.transparent)
            self.idle_icon = QIcon(dot)
            painter = QPainter(dot)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor('#42e783'))
            painter.drawEllipse(4,4,32,32)
            painter.end()
            self.active_icon = QIcon(dot)
        self.sort_col,self.reverse = default,True
        self.keys = []
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(height)
        h = self.horizontalHeader()
        h.setFixedHeight(34)
        h.setSectionsClickable(True)
        h.setHighlightSections(False)
        h.setDefaultAlignment(LEFT)
        for i,w in enumerate(widths):
            if w:
                h.setSectionResizeMode(i,QHeaderView.ResizeMode.Fixed)
                self.setColumnWidth(i,w)
            else:
                h.setSectionResizeMode(i,QHeaderView.ResizeMode.Stretch)
        h.sectionClicked.connect(self.order)
        self.records = []
        self.refresh([])

    def order(self,i):
        self.reverse = not self.reverse if self.sort_col==i else False
        self.sort_col = i
        self.refresh(self.records)
        self.verticalScrollBar().setValue(0)

    def refresh(self,records,selected=None):
        self.records = records
        self.setHorizontalHeaderLabels([name+('  ▼' if self.reverse else '  ▲')
            if i==self.sort_col else name for i,name in enumerate(self.names)])
        ordered = sorted(records,key=lambda r:r[1][self.sort_col],reverse=self.reverse)
        pos = self.verticalScrollBar().value()
        self.setUpdatesEnabled(False)
        self.setRowCount(len(ordered))
        self.keys = []
        self.clearSelection()
        for i,(key,values,cells,tip) in enumerate(ordered):
            self.keys.append(key)
            for j,text in enumerate(cells):
                item = self.item(i,j)
                if item is None:
                    item = QTableWidgetItem()
                    self.setItem(i,j,item)
                    if self.names[j].startswith(('↓','↑')):
                        item.setForeground(QColor(PURPLE if '↓' in self.names[j] else MINT))
                if text!=item.text():
                    item.setText(text)
                item.setToolTip(tip)
                if j == 0 and self.names[0] == 'Device':
                    item.setIcon(self.active_icon if values[2] or values[3] else self.idle_icon)
            if key==selected:
                self.selectRow(i)
        self.verticalScrollBar().setValue(pos)
        self.setUpdatesEnabled(True)


from PyQt6.QtWidgets import (QStackedWidget, QTreeWidget, QTreeWidgetItem,
    QSystemTrayIcon, QCheckBox, QTimeEdit, QDialogButtonBox)
from PyQt6.QtCore import QTime, QSettings, QLockFile
from access import schedule_text
import telemetry


def stamp(t):
    return time.strftime('%Y-%m-%d  %H:%M:%S', time.localtime(t))


def signal_text(n):
    if not -120<n<0:
        return '—'
    quality = 'Excellent' if n>=-50 else 'Good' if n>=-65 else 'Fair' if n>=-72 else 'Weak'
    return f'{n} dBm  ·  {quality}'


def duration(n):
    return f'{n//86400}d {n//3600%24}h {n//60%60}m'


def nav_icon(i):
    image = QPixmap(48,48)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2,2)
    pen = p.pen()
    pen.setColor(QColor('#dedffd'))
    pen.setWidthF(1.7)
    p.setPen(pen)
    def rect(x,y,w,h):
        p.drawRoundedRect(QRectF(x,y,w,h),2,2)
    if i==0:
        path = QPainterPath(QPointF(1,12))
        for x,y in [(6,12),(9,4),(14,20),(17,12),(23,12)]:
            path.lineTo(x,y)
        p.drawPath(path)
    elif i==1:
        for x in (3,13):
            for y in (3,13):
                rect(x,y,7,7)
    elif i==2:
        rect(9,2,6,6)
        p.drawLine(12,8,12,12)
        p.drawLine(5,12,19,12)
        for x in (5,19):
            p.drawLine(x,12,x,16)
            rect(x-3,16,6,6)
    elif i==3:
        p.drawEllipse(3,3,18,18)
        p.drawLine(12,6,12,12)
        p.drawLine(12,12,16,15)
    elif i==4:
        rect(2,11,20,9)
        for x in (5,19):
            p.drawLine(x,11,x,3)
        for x in (6,10,14):
            p.drawPoint(x,15)
    elif i==5:
        rect(3,4,18,16)
        for y in (9,15):
            p.drawLine(10,y,17,y)
            p.drawPoint(7,y)
    else:
        for y,x in [(5,8),(12,17),(19,10)]:
            p.drawLine(2,y,x-2,y)
            p.drawLine(x+2,y,22,y)
            p.drawEllipse(x-2,y-2,4,4)
    p.end()
    return QIcon(image)


class Trend(QWidget):
    def __init__(self,color):
        super().__init__()
        self.setFixedHeight(34)
        self.color = QColor(color)
        self.values = []

    def paintEvent(self,event):
        if not self.values:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        low,high = min(self.values),max(self.values)
        path = QPainterPath()
        for i,v in enumerate(self.values):
            x = 3+(self.width()-6)*i/max(1,len(self.values)-1)
            y = 17 if high==low else 29-24*(v-low)/(high-low)
            if i:
                path.lineTo(x,y)
            else:
                path.moveTo(x,y)
        p.setPen(self.color)
        p.drawPath(path)
        p.setBrush(self.color)
        p.drawEllipse(QPointF(x,y),2.5,2.5)


class Extras:
    def setup_pages(self,layout):
        self.db = telemetry.connect(monitor.DB)
        self.prefs = QSettings(config.APP_NAME,'Desktop')
        self.tray = QSystemTrayIcon(nav_icon(0),self)
        self.tray.setToolTip(config.APP_NAME+' • Network activity')
        self.setWindowIcon(nav_icon(0))
        self.tray.show()
        self.tray.messageClicked.connect(lambda:self.navigate(5))
        self.page_time = 0
        self.nav = []
        bar = put(layout,QFrame())
        bar.setObjectName('panel')
        nav = box(bar,True,5,6)
        nav.addStretch()
        for i,title in enumerate(['Monitor','Devices','Topology','History','Router','Events','Settings']):
            b = button(nav,'  '+title,lambda _,k=i:self.navigate(k),True)
            b.setIcon(nav_icon(i))
            b.setIconSize(QSize(21,21))
            b.setStyleSheet('QPushButton{background:transparent;padding:9px 14px;border-radius:16px;color:#acaec4} QPushButton:hover{background:#292939} QPushButton:checked{background:#393957;color:#eeeeff}')
            self.nav.append(b)
        nav.addStretch()
        self.nav[0].setChecked(True)

        def page(title,desc):
            f = QFrame()
            f.setObjectName('panel')
            self.pages.addWidget(f)
            v = box(f,pad=18,gap=12)
            line = row(v)
            label(line,title,'brand')
            label(line,desc,stretch=1)
            return v,line

        v,line = page('Devices','Double-click an online device to inspect traffic. Right-click for actions.')
        self.inventory_filter = combo(line,['All known','Online','Trusted','Untrusted'])
        self.inventory_filter.currentIndexChanged.connect(self.refresh_page)
        self.inventory = put(v,Grid(['Client','Address','State','Signal quality','SNR','Band','Link speed','Rate source','Trust'],
            [0,123,80,155,68,85,110,133,98],2,39),1)
        self.inventory.cellDoubleClicked.connect(lambda i,j:self.inspect(self.inventory.keys[i]))
        self.inventory.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.inventory.customContextMenuRequested.connect(lambda pos:self.client_menu(pos,self.inventory))
        self.inventory.itemSelectionChanged.connect(self.inventory_choice)
        line = row(v)
        self.inventory_note = label(line,'Select a device to see connection details.',stretch=1)
        self.inventory_note.setWordWrap(True)
        self.trust_button = button(line,'Trust device',self.trust_selected)
        self.trust_button.setEnabled(False)
        self.focus_mac = ''

        v,line = page('Network topology','Expand each access point. Double-click a device to open Monitor.')
        self.tree = put(v,QTreeWidget(),1)
        self.tree.setHeaderLabels(['Network / client','IP address','Link','Quality','↓ Rate','↑ Rate'])
        self.tree.setStyleSheet('QTreeWidget{background:transparent;border:none;outline:0;font:14px "Segoe UI"} QTreeWidget::item{height:36px;border-radius:5px} QTreeWidget::item:selected{background:#393957}')
        self.tree.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for i in range(1,6):
            self.tree.setColumnWidth(i,158 if i in (2,3) else 125)
        self.tree.itemDoubleClicked.connect(lambda node,col:self.inspect(node.data(0,Qt.ItemDataRole.UserRole)))
        self.tree_key = None
        self.tree_nodes = {}

        v,line = page('Traffic history','Local time  ·  Recorded while the app runs')
        self.range = combo(line,['Last hour','Today','Last 7 days','Last 30 days','All history'],1)
        self.group = combo(line,['By device','By hour','By day','By week','By month'])
        self.history_client = combo(line,['All devices'])
        self.history_client.setFixedWidth(210)
        for c in (self.range,self.group,self.history_client):
            c.currentIndexChanged.connect(self.refresh_page)
        self.total_history = label(v,'','title')
        self.usage = put(v,Grid(['Device / period','MAC address','↓ Received','↑ Sent','Total','Measurement'],
            [0,190,145,145,140,200],4,38),1)
        label(v,'Estimates integrate router rates. Counters use observed byte differences. Local transfers may count at both ends. Gaps are excluded.')

        v,line = page('Router health','ZTE  F8648P   /   V2.0.12P9N5H')
        self.health_note = label(line,'Waiting for diagnostics')
        cards = row(v)
        self.gauges = []
        self.trends = []
        for title in ('CPU average','Memory','Optical input','Optical output','Module temperature'):
            card = put(cards,QFrame(),1)
            card.setObjectName('card')
            col = box(card,pad=12)
            label(col,title)
            self.gauges.append(label(col,'—','brand'))
            self.trends.append(put(col,Trend(PURPLE if len(self.gauges)<3 else MINT)))
        self.core_info = label(v,'')
        self.core_info.setWordWrap(True)
        label(v,'Ethernet ports','title')
        ports = row(v)
        self.port_cards = []
        for i in range(5):
            item = label(ports,'Waiting…','port',1)
            item.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.port_cards.append(item)
        self.port_info = put(v,Grid(['Router port','Status','Duplex','In bytes','Out bytes','Errors','Discards'],
            [0,135,122,155,155,112,112],0,32),1)
        self.port_info.reverse = False
        label(v,'Recent diagnostics   ·   One sample per minute','title')
        self.health_rows = put(v,Grid(['Sample time','CPU','RAM','Rx power','Tx power','Temperature'],
            [0,112,112,160,160,160],0,32),1)

        v,line = page('Connection events','Observed connections and changes  ·  Most recent 1,000 matches')
        self.event_search = put(line,QLineEdit())
        self.event_search.setPlaceholderText('Find device, MAC or IP')
        self.event_search.setMaximumWidth(250)
        self.event_search.textChanged.connect(self.refresh_page)
        self.events = put(v,Grid(['Local time','Event','Client','IP address','MAC address','Trust'],
            [180,155,0,138,178,120],0,36),1)
        label(v,'A missing device is marked disconnected after eight seconds. Startup snapshots are marked separately.')

        v,line = page('Settings','Changes to router configuration require confirmation.')
        account = row(v)
        label(account,'Router sign-in','title')
        self.login_state = label(account,'Remembered on this PC' if config.SAVED.exists() else 'Session only',stretch=1)
        button(account,'Change sign-in…',self.change_login)
        self.forget_button = button(account,'Forget saved sign-in',self.forget_login)
        self.forget_button.setEnabled(config.SAVED.exists())
        self.alert_toggle = put(v,QCheckBox('Windows notifications for new devices and untrusted reconnections'))
        self.alert_toggle.setChecked(self.prefs.value('alerts',True,type=bool))
        self.alert_toggle.toggled.connect(lambda checked:self.prefs.setValue('alerts',checked))
        label(v,'The first inventory is a quiet baseline. Mark familiar devices as trusted in Devices. Trust only affects notifications.')
        label(v,'Router access controls','title')
        line = row(v)
        button(line,'DHCP reservations',self.show_bindings)
        button(line,'Block list and schedules',self.show_blocks)
        line.addStretch()
        label(v,'Right-click an online device to reserve its current IP or schedule daily or weekly internet restrictions.')
        label(v,'Local storage','title')
        path = label(v,str(monitor.DB))
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label(v,'Device identities, trust, traffic summaries, connection events and router diagnostics stay on this PC. History is kept until cleared.')
        button(row(v),'Clear recorded history…',self.clear_history)
        v.addStretch()

    def forget_login(self):
        if self.confirm('Forget saved sign-in?','The current session will stay connected. Next time you open the app you will need to sign in.'):
            try:
                config.forget()
            except OSError:
                QMessageBox.warning(self,config.APP_NAME,'Could not remove the saved sign-in.')
                return
            self.login_state.setText('Session only')
            self.forget_button.setEnabled(False)

    def change_login(self):
        if self.busy:
            return
        if self.confirm('Change router sign-in?','The app will stop monitoring and reopen the sign-in window. Your saved login stays unchanged until you sign in successfully.'):
            self.relogin = True
            self.close()

    def clear_history(self):
        if self.confirm('Clear recorded history?','Delete traffic, connection events and diagnostics? Device names and trust will be kept.'):
            with self.db:
                for table in ('usage','health','events'):
                    self.db.execute('delete from '+table)

    def navigate(self,i):
        self.pages.setCurrentIndex(i)
        for j,b in enumerate(self.nav):
            b.setChecked(i==j)
        self.refresh_page()

    def inspect(self,mac):
        if mac in self.clients:
            self.selected = mac
            self.navigate(0)
            self.draw()

    def inventory_choice(self):
        items = self.inventory.selectedItems()
        if items:
            self.focus_mac = self.inventory.keys[items[0].row()]
        self.trust_button.setEnabled(bool(items))
        if not items:
            return
        mac = self.focus_mac
        r = self.db.execute('select trusted,first,last from clients where mac=?',(mac,)).fetchone()
        if r:
            x = self.m.sampler.details.get(mac,{})
            self.trust_button.setText('Remove trust' if r[0] else 'Trust device')
            self.inventory_note.setText(f'{mac}    ·    First seen {stamp(r[1])}    ·    Last seen {stamp(r[2])}\n'+
                (f"{x['mode']}  {x['width']}   ·   Associated {duration(x['since'])}" if x else 'Offline'))

    def trust_selected(self):
        self.trust(self.focus_mac)

    def trust(self,mac):
        with self.db:
            self.db.execute('update clients set trusted=1-trusted where mac=?',(mac,))
        self.refresh_page()

    def extras_tick(self):
        while not self.m.alerts.empty():
            mac,name,ip = self.m.alerts.get_nowait()
            if self.alert_toggle.isChecked():
                self.tray.showMessage('Untrusted device connected',f'{name}\n{ip}   ·   {mac}')
        if self.pages.currentIndex() and time.time()-self.page_time>=3 and not self.pause.isChecked():
            self.refresh_page()

    def refresh_page(self,*args):
        self.page_time = time.time()
        i = self.pages.currentIndex()
        if i==1:
            records = []
            for mac,name,ip,trust in self.db.execute('select mac,name,ip,trusted from clients order by name'):
                online = mac in self.clients
                if not (True,online,trust,not trust)[self.inventory_filter.currentIndex()]:
                    continue
                x = self.m.sampler.details.get(mac,{}) if online else {}
                n,speed = x.get('signal',0),x.get('speed',0)
                state = 'Online' if online else 'Offline'
                vals = (name.lower(),ip,online,n or -999,x.get('snr',0),x.get('band',''),speed,x.get('source',''),trust)
                cells = (name,ip,state,signal_text(n),str(vals[4])+' dB' if vals[4] else '—',vals[5],
                         str(speed)+' Mbps' if speed else '—',vals[7],'Trusted' if trust else 'Untrusted')
                records.append((mac,vals,cells,mac+'   ·   '+name))
            self.inventory.refresh(records,self.focus_mac)
            self.inventory_choice()
        elif i==2:
            self.topology()
        elif i==3:
            self.traffic_report()
        elif i==4:
            self.router_report()
        elif i==5:
            records = []
            q = '%'+self.event_search.text()+'%'
            for t,event,name,ip,mac,trust in self.db.execute("""select e.t,e.event,c.name,e.ip,e.mac,c.trusted
                from events e join clients c using(mac) where c.name like ? or e.ip like ? or e.mac like ?
                order by t desc limit 1000""",(q,q,q)):
                cells = (stamp(t),event,name,ip,mac,'Trusted' if trust else 'Untrusted')
                records.append(((mac,t),cells,cells,name))
            self.events.refresh(records)

    def topology(self):
        sampler = self.m.sampler
        structure = tuple(sorted((k,sampler.details.get(k,{}).get('parent','Unknown')) for k in self.clients))
        key = (structure,tuple(sampler.mesh))
        if self.tree_key!=key:
            self.tree_key = key
            self.tree.clear()
            root = QTreeWidgetItem(self.tree,['F8648P   ·   Router',config.current.ip])
            root.setForeground(0,QColor(PURPLE))
            groups = {}
            for parent in sorted(set(p for _,p in structure)):
                direct = parent=='MESH.CONTROLLER'
                title = 'Direct connections' if direct else parent
                if parent.startswith('MESH.AGENT') and len(sampler.mesh)==1:
                    title = next(iter(sampler.mesh))+'   ·   Mesh'
                count = sum(p==parent for _,p in structure)
                node = QTreeWidgetItem(root,[f'{title}   ({count})'])
                node.setForeground(0,QColor(MINT))
                groups[parent] = node
            self.tree_nodes = {mac:QTreeWidgetItem(groups[p]) for mac,p in structure}
            self.tree.expandAll()
        for mac,node in self.tree_nodes.items():
            ip,host,via,d,u,_ = self.clients[mac]
            name = self.m.identity(mac,ip,host)[0]
            x = sampler.details.get(mac,{})
            node.setData(0,Qt.ItemDataRole.UserRole,mac)
            for i,text in enumerate((name,ip,x.get('band',via),signal_text(x.get('signal',0)),fmt(d),fmt(u))):
                node.setText(i,text)
                node.setToolTip(i,mac+'   ·   '+via)

    def traffic_report(self):
        choices = list(self.db.execute('select mac,name from clients order by name'))
        c = self.history_client
        if choices!=getattr(self,'choices',None):
            self.choices = choices
            key = c.currentData()
            c.blockSignals(True)
            c.clear()
            c.addItem('All devices')
            for mac,name in choices:
                c.addItem(name+' · '+mac[-5:],mac)
            c.setCurrentIndex(max(0,c.findData(key)))
            c.blockSignals(False)
        now = time.time()
        since = (now-3600,time.mktime(time.localtime(now)[:3]+(0,0,0,0,0,-1)),now-604800,now-2592000,0)[self.range.currentIndex()]
        pattern = ('','%Y-%m-%d  %H:00','%Y-%m-%d','%Y · Week %W','%Y-%m')[self.group.currentIndex()]
        group = "strftime(?,t,'unixepoch','localtime')" if pattern else 'mac'
        params = ([pattern] if pattern else [])+[int(since)//60*60,c.currentData(),c.currentData()]
        records = []
        total = [0,0]
        names = dict(choices)
        for key,d,u,estimated in self.db.execute(f"""select {group},sum(down),sum(up),max(estimated) from usage
                where t>=? and (? is null or mac=?) group by 1 order by 1 desc""",params):
            title = key if pattern else names.get(key,key)
            mac = (c.currentData() or 'All devices') if pattern else key
            vals = (title,mac,d,u,d+u,estimated)
            cells = (title,mac,fmt(d,'B'),fmt(u,'B'),fmt(d+u,'B'),'Includes estimates' if estimated else 'Counters')
            records.append((key,vals,cells,title))
            total[0]+=d
            total[1]+=u
        self.usage.refresh(records)
        self.total_history.setText('↓  '+fmt(total[0],'B')+'      ↑  '+fmt(total[1],'B')+'      Total   '+fmt(sum(total),'B'))
        if not records:
            self.total_history.setText('No traffic samples in this period yet.')

    def router_report(self):
        h = self.m.sampler.health
        if h:
            self.health_note.setText(('Partial optical response   ·   ' if h.get('partial') else '')+clock(h['time']))
            for widget,value in zip(self.gauges,[f"{sum(h['cores'])/4:.1f}%",f"{h['ram']}%",f"{h['rx']:.2f} dBm",
                                                f"{h['tx']:.2f} dBm",f"{h['temp']:.1f} °C"]):
                widget.setText(value)
            self.core_info.setText('CPU cores   '+'   /   '.join(str(x)+'%' for x in h['cores'])+
                f"      •      Uptime  {duration(h['uptime'])}      •      Module  {h['volt']:.2f} V   /   {h['current']:.2f} mA")
        records = []
        for i,r in enumerate(self.m.sampler.ports[:5]):
            n = r['_InstID'].split('.')[-1]
            up = r['Status']=='0'
            speed = r['Speed']+' Mbps' if up else 'Down' if r['Status']=='1' else 'Unavailable'
            color = MINT if up else '#89899f'
            self.port_cards[i].setStyleSheet(f'background:#292936;border:1px solid {color};border-radius:8px;color:{color};padding:10px;font-weight:600')
            self.port_cards[i].setText(n+'   •   '+speed)
            a,b,c,d,e,f = [telemetry.number(r.get(k)) for k in ('InBytes','OutBytes','InError','OutError','InDiscard','OutDiscard')]
            vals = (n,speed,r.get('Duplex','') if up else '—',a,b,c+d,e+f)
            cells = (*vals[:3],fmt(a,'B'),fmt(b,'B'),str(c+d),str(e+f))
            records.append((n,vals,cells,r['_InstID']))
        self.port_info.refresh(records)
        records = []
        for t,cpu,ram,rx,tx,temp in self.db.execute('select * from health order by t desc limit 1440'):
            cells = (stamp(t),f'{cpu:.1f}%',f'{ram:.0f}%',f'{rx:.2f} dBm',f'{tx:.2f} dBm',f'{temp:.1f} °C')
            records.append((t,(t,cpu,ram,rx,tx,temp),cells,stamp(t)))
        self.health_rows.refresh(records)
        for j,trend in enumerate(self.trends,1):
            trend.values = [r[1][j] for r in reversed(records[:60])]
            if trend.values:
                trend.setToolTip(f'Last {len(trend.values)} samples   ·   Min {min(trend.values):.2f}   Max {max(trend.values):.2f}')
            trend.update()

    def show_bindings(self):
        self.request_rules('bindings',())

    def schedule(self,mac,ip,name):
        dialog = QDialog(self)
        dialog.setWindowTitle('Schedule internet restriction')
        v = box(dialog,pad=20,gap=15)
        label(v,name+'   ·   '+ip,'title')
        label(v,'Choose days and a same-day time range using the router clock.')
        days = row(v)
        checks = [put(days,QCheckBox(d)) for d in ('Sun','Mon','Tue','Wed','Thu','Fri','Sat')]
        for c in checks:
            c.setChecked(True)
        times = row(v)
        label(times,'From')
        start = put(times,QTimeEdit(QTime(20,0)))
        label(times,'Until')
        end = put(times,QTimeEdit(QTime(23,59)))
        for t in (start,end):
            t.setDisplayFormat('HH:mm')
            t.setStyleSheet('background:#343442;padding:6px;min-width:80px')
        buttons = put(v,QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        while dialog.exec():
            mask = sum(64>>i for i,c in enumerate(checks) if c.isChecked())
            a,b = start.time(),end.time()
            if not mask or a>=b:
                QMessageBox.warning(dialog,'Invalid schedule','Choose at least one day and a later end time.')
                continue
            hours = dict(Week=str(mask),StartHour=str(a.hour()),StartMin=str(a.minute()),EndHour=str(b.hour()),EndMin=str(b.minute()))
            titles = ', '.join(c.text() for c in checks if c.isChecked())
            if self.confirm('Schedule an internet block?',f'{name}   ·   {mac}\n{titles}\n{start.text()} – {end.text()}  (router time)\nRepeats weekly until removed.'):
                self.request_rules('schedule',(NET,mac,ip,hours))
            break



class App(Extras,QWidget):
    def __init__(self,session=None):
        super().__init__()
        self.setObjectName('root')
        self.setWindowTitle(config.APP_NAME+'  •  Network activity')
        self.resize(1380,840)
        self.m = monitor.Monitor()
        self.m.initial_session = session
        self.relogin = False
        self.now = self.prev = time.time()
        self.rows,self.history,self.clients = [],[],{}
        self.selected = ''
        self.last = 0
        layout = box(self,pad=18,gap=15)
        top = row(layout)
        icon = label(top,'◉','brand')
        icon.setStyleSheet('color:#a7aaff')
        label(top,config.APP_NAME,'brand')
        label(top,'    '+config.current.ip)
        top.addStretch()
        self.status = label(top,'Connecting…')
        try:
            self.adapters = monitor.interfaces()
        except (OSError,monitor.sp.CalledProcessError):
            self.adapters = {}
        index = next((i for i,n in enumerate(self.adapters) if n.endswith('· '+config.interface)),0)
        self.adapter = combo(top,list(self.adapters),index)
        self.adapter.setFixedWidth(205)
        self.busy = False
        self.blocks = button(top,'Block list',self.show_blocks)
        self.pause = button(top,'Ⅱ   Pause',self.toggle,True)
        self.block_dialog = QDialog(self)
        self.block_dialog.setWindowTitle(config.APP_NAME+'  •  Router block list')
        self.block_dialog.resize(880,445)
        panel = box(self.block_dialog,pad=16)
        line = row(panel)
        label(line,'Router block list','title',1)
        self.refresh_rules = button(line,'Refresh',lambda:self.show_bindings() if self.binding_mode else self.show_blocks())
        self.block_grid = put(panel,Grid(['Device','MAC address','Access','Band / schedule','Rule'],
            [0,155,90,194,164],0,38),1)
        self.block_grid.reverse = False
        self.block_grid.itemSelectionChanged.connect(self.update_remove)
        self.block_note = label(panel,'')
        self.block_note.setWordWrap(True)
        bottom = row(panel)
        self.rule_hint = label(bottom,'',stretch=1)
        self.binding_mode = False
        self.remove_btn = button(bottom,'Unblock selected rule',self.remove_rule)
        self.remove_btn.setEnabled(False)
        self.pages = put(layout,QStackedWidget(),1)
        split = QSplitter()
        self.pages.addWidget(split)
        split.setHandleWidth(18)
        split.setChildrenCollapsible(False)
        left,right = QWidget(),QFrame()
        right.setObjectName('panel')
        split.addWidget(left)
        split.addWidget(right)
        left.setMinimumWidth(555)
        right.setMinimumWidth(480)
        split.setSizes([755,565])
        main,side = box(left,gap=12),box(right,pad=14,gap=12)
        metrics = row(main)
        self.down = button(metrics,'↓  Download',self.draw,True)
        self.up = button(metrics,'↑  Upload',self.draw,True)
        self.up.setStyleSheet('QPushButton:checked {background:#65d8be;color:#122b26}')
        for btn in (self.down,self.up):
            btn.setChecked(True)
            btn.setToolTip('Toggle this graph series')
        metrics.addStretch()
        self.mode = combo(metrics,['Router rates','Live capture'])
        self.span = combo(metrics,['1 minute','5 minutes','15 minutes'],1)
        self.graph = put(main,Graph(),4)
        self.note = label(main,'')
        self.note.setWordWrap(True)
        tools = row(main)
        label(tools,'Clients','title')
        self.count = label(tools,'')
        tools.addStretch()
        self.find = put(tools,QLineEdit())
        self.find.setPlaceholderText('Search devices')
        self.find.setMaximumWidth(185)
        self.active = button(tools,'Active only',self.draw,True)
        self.devices = put(main,Grid(['Device','IP address','↓ Rate','↑ Rate','Link'],
            [0,122,103,103,94],1,39),5)
        self.devices.reverse = False
        head = row(side)
        self.title = label(head,'All clients','title',1)
        self.title.setMinimumWidth(0)
        self.clear = button(head,'Clear  ×',self.reset)
        card = put(side,QFrame())
        card.setObjectName('card')
        content = box(card,pad=14)
        self.detail = label(content,'')
        self.detail.setWordWrap(True)
        self.copy_bar = put(content,QWidget())
        actions = box(self.copy_bar,True)
        self.copy_buttons = {}
        for field in ('name','IP','MAC'):
            btn = button(actions,'Copy '+field,lambda checked,f=field:self.copy_client(f))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.copy_buttons[field] = btn
        actions.addStretch()
        self.copy_bar.hide()
        totals = row(content)
        self.stats = []
        for name,color in [('Download',PURPLE),('Upload',MINT),('Peers','#eeeef8')]:
            col = box(None,gap=3)
            totals.addLayout(col,1)
            label(col,name)
            value = label(col,'—','title')
            value.setStyleSheet('color:'+color)
            self.stats.append(value)
        label(side,'Observed destinations','title')
        filters = row(side)
        self.search = put(filters,QLineEdit(),1)
        self.search.setPlaceholderText('Search IP, host or port')
        self.age = combo(filters,['15 seconds','60 seconds','300 seconds'],1)
        self.peers = put(side,Grid(['Remote / client','Port','↓ Bytes','↑ Bytes','Seen'],
            [0,85,82,82,73],4,56),1)
        hint = label(side,'Adapter-visible traffic only. Double-click a row to copy its host or IP.')
        hint.setWordWrap(True)
        self.devices.cellClicked.connect(self.choose)
        self.devices.cellDoubleClicked.connect(self.rename_device)
        self.devices.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.devices.customContextMenuRequested.connect(self.client_menu)
        self.peers.cellDoubleClicked.connect(self.copy)
        for w in (self.find,self.search):
            w.textChanged.connect(self.draw)
        for w in (self.age,self.mode,self.span):
            w.currentIndexChanged.connect(self.draw)
        self.adapter.currentIndexChanged.connect(self.change)
        QShortcut(QKeySequence('Esc'),self,activated=self.reset)
        self.setup_pages(layout)
        self.m.start()
        self.change()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    def closeEvent(self,event):
        if self.busy:
            event.ignore()
            self.block_dialog.show()
            return
        self.timer.stop()
        self.tray.hide()
        self.db.close()
        self.m.stop.set()
        self.m.discovery.done.set()
        self.m.halt()
        event.accept()

    def change(self):
        if self.adapters:
            self.m.select(self.adapters[self.adapter.currentText()])
        else:
            self.m.capture = 'No adapters'
        self.rows,self.history = [],[]
        self.pause.setChecked(False)
        self.toggle()
        self.draw()

    def toggle(self):
        paused = self.pause.isChecked()
        self.pause.setText('▶   Resume' if paused else 'Ⅱ   Pause')
        self.status.setText('Paused · still collecting' if paused else 'Connecting…')

    def reset(self):
        self.selected = ''
        self.draw()

    def choose(self,i,j):
        self.selected = self.devices.keys[i]
        self.draw()

    def rename_device(self,i,j):
        self.rename_mac(self.devices.keys[i])

    def rename_mac(self,mac):
        key = monitor.compact(mac)
        name,ok = QInputDialog.getText(self,'Device name','Local name (leave blank for automatic naming)',
                                       text=self.m.aliases.get(key,''))
        if ok:
            aliases = self.m.aliases.copy()
            if name.strip():
                aliases[key] = name.strip()
            else:
                aliases.pop(key,None)
            monitor.ALIASES.write_text(monitor.json.dumps(aliases),encoding='utf8')
            self.m.aliases = aliases
            self.draw()

    def client_menu(self,pos,table=None):
        table = table or self.devices
        index = table.indexAt(pos)
        if not index.isValid():
            return
        mac = table.keys[index.row()]
        if mac not in self.clients:
            menu = QMenu(self)
            trust = menu.addAction('Toggle trust')
            rename = menu.addAction('Rename device…')
            chosen = menu.exec(table.viewport().mapToGlobal(pos))
            if chosen==trust:
                self.trust(mac)
            elif chosen==rename:
                self.rename_mac(mac)
            menu.deleteLater()
            return
        self.selected = mac
        self.draw()
        ip,name,link = self.clients[mac][:3]
        name = self.m.identity(mac,ip,name)[0]
        local = any(monitor.compact(a.hardwareAddress())==monitor.compact(mac)
                    or any(v.ip().toString()==ip for v in a.addressEntries())
                    for a in QNetworkInterface.allInterfaces())
        menu = QMenu(self)
        wifi = menu.addAction('Block from Wi-Fi…')
        internet = menu.addAction('Block internet access…')
        schedule = menu.addAction('Schedule internet block…')
        for action in (wifi,internet,schedule):
            action.setEnabled(not local and not self.busy)
        if local:
            menu.addAction('This PC is protected').setEnabled(False)
        manage = menu.addAction('Block list / Unblock…')
        reserve = menu.addAction('Reserve current IP…')
        reserve.setEnabled(not self.busy and ip not in ('','0.0.0.0'))
        bindings = menu.addAction('DHCP reservations…')
        trusted = self.db.execute('select trusted from clients where mac=?',(mac,)).fetchone()
        trust = menu.addAction('Remove trust' if trusted and trusted[0] else 'Trust device')
        menu.addSeparator()
        rename = menu.addAction('Rename device…')
        copies = {menu.addAction('Copy '+key):value for key,value in self.client_values.items()}
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        menu.deleteLater()
        if chosen in copies:
            QApplication.clipboard().setText(copies[chosen])
        elif chosen==manage:
            self.show_blocks()
        elif chosen==schedule and not local:
            self.schedule(mac,ip,name)
        elif chosen==trust:
            self.trust(mac)
        elif chosen==bindings:
            self.show_bindings()
        elif chosen==reserve:
            if self.confirm('Reserve current IP address?',f'{name}   ·   {mac}\nBind {ip} to this MAC on the F8648P DHCP server.'):
                self.request_rules('reserve',('DHCP',mac,ip))
        elif chosen==rename:
            self.rename_mac(mac)
        elif chosen in (wifi,internet) and not local:
            kind = WIFI if chosen==wifi else NET
            effect = ('Enable deny-list mode on 2.4 and 5 GHz and block this MAC on both bands. '
                      'Wired access is unaffected. Removing the rules leaves deny-list mode enabled.'
                      if kind==WIFI else 'Deny internet access every day, all day. The client can remain connected locally.')
            if self.confirm('Block '+kind+' access?',f'{name}\n{ip}   ·   {mac}\n\n{effect}\n\nThis persists until removed on the router.'):
                self.request_rules('block',(kind,mac,ip))

    def confirm(self,title,text):
        msg = QMessageBox(self.block_dialog if self.block_dialog.isVisible() else self)
        msg.setWindowTitle(title)
        msg.setTextFormat(Qt.TextFormat.PlainText)
        msg.setText(title+'\n\n'+text)
        msg.setStandardButtons(QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel)
        msg.setDefaultButton(QMessageBox.StandardButton.Cancel)
        return msg.exec()==QMessageBox.StandardButton.Yes

    def show_blocks(self):
        self.request_rules('list',())

    def request_rules(self,action,args):
        self.block_dialog.show()
        self.block_dialog.raise_()
        if self.busy:
            return
        self.binding_mode = action in ('bindings','reserve','release')
        self.block_dialog.setWindowTitle(config.APP_NAME+'  •  '+('DHCP reservations' if self.binding_mode else 'Router block list'))
        self.block_dialog.findChild(QLabel,'title').setText('DHCP reservations' if self.binding_mode else 'Router block list')
        self.remove_btn.setText('Remove reservation' if self.binding_mode else 'Unblock selected rule')
        self.block_grid.names[3] = 'Reserved IP' if self.binding_mode else 'Band / schedule'
        self.rule_hint.setText('Removing a binding allows a future lease to use another address.' if self.binding_mode else
            'Wi-Fi rules are separate per band. Removing one leaves other rules in place.')
        if 'Restart to retry' in self.m.router:
            self.block_note.setText(self.m.router)
            return
        self.busy = True
        self.refresh_rules.setEnabled(False)
        self.remove_btn.setEnabled(False)
        self.block_grid.refresh([])
        self.block_note.setText('Reading router rules…' if action=='list' else 'Applying and verifying router change…')
        self.m.jobs.put((action,args))

    def update_remove(self):
        self.remove_btn.setEnabled(not self.busy and bool(self.block_grid.selectedItems()))

    def remove_rule(self):
        if self.busy or not self.block_grid.selectedItems():
            return
        item = self.block_grid.keys[self.block_grid.currentRow()]
        if self.binding_mode:
            if self.confirm('Remove DHCP reservation?',f'{item[0]}   ·   {item[1]}'):
                self.request_rules('release',item)
            return
        mac,kind,scope,name,_,_ = item
        if self.confirm('Remove this router rule?',f'{kind}   ·   {scope}\n{mac}\nRule: {name}\n\nOther rules will remain in effect.'):
            self.request_rules('remove',item)

    def show_results(self):
        message,rows = self.m.results.get_nowait()
        records = []
        for item in rows or []:
            if self.binding_mode:
                mac,scope,rule,_ = item
                kind = 'DHCP'
            else:
                mac,kind,scope,rule,_,_ = item
            client = self.m.clients.get(mac,('',''))
            name = self.m.identity(mac,*client[:2])[0]
            cells = (name,mac,kind,scope,rule)
            records.append((item,cells,cells,'  ·  '.join(cells)))
        self.block_grid.refresh(records)
        self.busy = False
        self.refresh_rules.setEnabled(True)
        self.update_remove()
        count = f'{len(records)} router rules.' if rows is not None else ''
        self.block_note.setText((message+'  '+count).strip())

    def copy_client(self,field):
        btn = self.copy_buttons[field]
        QApplication.clipboard().setText(self.client_values[field])
        QToolTip.showText(btn.mapToGlobal(btn.rect().bottomLeft()),'Copied '+field,btn)

    def copy(self,i,j):
        key = self.peers.keys[i]
        QApplication.clipboard().setText(self.hosts.get(key) or key[1])
        QToolTip.showText(self.cursor().pos(),'Copied',self)

    def tick(self):
        self.extras_tick()
        if not self.m.results.empty():
            self.show_results()
        elif self.busy and 'Restart to retry' in self.m.router:
            self.busy = False
            self.block_note.setText(self.m.router)
        now = time.time()
        rows = self.m.sample(max(.01,now-self.prev))
        self.prev = now
        if not self.pause.isChecked():
            self.rows,self.history = rows,list(self.m.history)
            self.clients,self.now,self.last = self.m.clients,now,self.m.last
            self.status.setText(self.m.history_error or self.m.discovery.error or self.m.router+'   ·   '+self.m.capture)
            self.draw()

    def draw(self,*args):
        live = self.mode.currentIndex()==1
        client = self.clients.get(self.selected,('-',self.selected,'Offline',0,0,''))
        ip,name,link = client[:3]
        if self.selected in self.clients:
            name = self.m.identity(self.selected,ip,name)[0]
        key = ip if live else self.selected
        if not self.up.isChecked() and not self.down.isChecked():
            (self.up if self.sender() is self.down else self.down).setChecked(True)
        self.graph.series = [i for i,b in enumerate((self.down,self.up),2) if b.isChecked()]
        cutoff = self.now-int(self.span.currentText().split()[0])*60
        points = []
        for t,packets,rates in self.history:
            if t<cutoff:
                continue
            data = packets if live else rates
            pair = data.get(key,(0,0)) if self.selected else tuple(map(sum,zip(*data.values()))) or (0,0)
            points.append((t,*pair))
        self.graph.points = points
        self.graph.update()
        for i,b in enumerate((self.down,self.up),1):
            value = fmt(points[-1][i]) if points else '—'
            b.setText(('↓   ' if i==1 else '↑   ')+value)
            self.stats[i-1].setText(value)
        source = self.m.sampler.details.get(self.selected,{}).get('source','Wi-Fi counters + router estimates')
        self.note.setText(('One-second adapter samples' if live else source)+
            '    ·    Last router poll '+(clock(self.last) if self.last else '—'))
        active = sum(bool(d[3]+d[4]) for d in self.clients.values())
        self.count.setText(f'{active} active  /  {len(self.clients)} online')
        records = []
        for mac,(addr,dev,via,d,u,v6) in self.clients.items():
            dev,source = self.m.identity(mac,addr,dev)
            tip = f'{dev}   ·   {addr}   ·   {via}   ·   {mac}\n{source}  •  Double-click to rename'
            if self.find.text().lower() not in tip.lower() or (self.active.isChecked() and not d+u):
                continue
            records.append((mac,(dev.lower(),tuple(int(n) for n in addr.split('.') if n.isdecimal()),d,u,via),
                            (dev,addr,fmt(d),fmt(u),via),tip))
        self.devices.refresh(records,self.selected)
        self.clear.setVisible(bool(self.selected))
        self.title.setText(name if self.selected else 'All clients')
        self.client_values = {'name':name,'IP':ip,'MAC':self.selected}
        self.copy_bar.setVisible(bool(self.selected))
        for field,btn in self.copy_buttons.items():
            value = self.client_values[field]
            available = bool(value) and value not in ('-','0.0.0.0')
            btn.setEnabled(available)
            btn.setToolTip(value if available else 'Unavailable')
        record = self.m.discovery.records.get(monitor.compact(self.selected))
        info = f'{ip}   ·   {link}   ·   {self.selected}'
        if record:
            info += f"\n{record['source']}   ·   {record['name']}"
        self.detail.setText(info if self.selected else
                            'Network overview   ·   Select a client to inspect its traffic')
        records = []
        self.hosts = {}
        query = self.search.text().lower()
        age = int(self.age.currentText().split()[0])
        for k,d,u,last,tls in self.rows:
            src,remote,port,protocol = k
            if self.now-last>age or (self.selected and ip!=src):
                continue
            host = tls or self.m.names.get(remote,('',))[0]
            self.hosts[k] = host
            dest = (host+'\n'+remote if host else remote) if self.selected else (
                (host or remote)+'\n'+src+' → '+remote if host else remote+'\n'+src)
            tip = f'{src}  →  {remote}   {protocol} {port}'
            if host:
                tip += '\n'+host+('  ·  TLS' if tls else '  ·  PTR')
            if query not in tip.lower():
                continue
            records.append((k,((host or remote).lower(),int(port) if port.isdecimal() else 0,d,u,last),
                           (dest,protocol+' '+port,fmt(d,'B'),fmt(u,'B'),clock(last)),tip))
        self.peers.refresh(records)
        self.stats[2].setText(str(len(records)))


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    config.LOCAL.mkdir(parents=True,exist_ok=True)
    instance = QLockFile(str(monitor.DB)+'.lock')
    instance.setStaleLockTime(0)
    if not instance.tryLock():
        QMessageBox.information(None,config.APP_NAME,'The app is already running. Check the taskbar for its window.')
        sys.exit()
    from upgrade import migrate
    try:
        migrate(config.LOCAL)
    except OSError:
        QMessageBox.warning(None,config.APP_NAME,'Close the previous version and check local file permissions before upgrading.')
        sys.exit(1)
    dialog = SignIn('--reset' in sys.argv)
    if not dialog.exec():
        sys.exit()
    window = App(dialog.session)
    dialog.deleteLater()
    window.show()
    code = app.exec()
    instance.unlock()
    if window.relogin:
        from PyQt6.QtCore import QProcess
        QProcess.startDetached(sys.executable,[str(monitor.Path(__file__).resolve()),'--reset'])
    sys.exit(code)
