"""Кастомные виджеты десктопной оболочки: кнопки, вкладки, прогресс-бар, тосты, переключатели, панель лимитера."""
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .icons import make_icon, render_pixmap

TEXT_COLOR = "#ECECF2"
TEXT_DIM = "#9b9aa9"


def repolish(widget):
    style = widget.style()
    for target in [widget] + list(widget.findChildren(QWidget)):
        style.unpolish(target)
        style.polish(target)
        target.update()


class IconButton(QToolButton):
    def __init__(self, icon_name, color=TEXT_COLOR, size=18, active_color=None, disabled_color=None,
                 tooltip="", object_name="toolBtn", parent=None, icon_size=None):
        super().__init__(parent)
        self.setObjectName(object_name)
        self._icon_name = icon_name
        self._icon_size = icon_size or size
        self.setIconSize(QSize(self._icon_size, self._icon_size))
        self.set_icon(icon_name, color, active_color, disabled_color)
        if tooltip:
            self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAutoRaise(True)

    def set_icon(self, icon_name, color=TEXT_COLOR, active_color=None, disabled_color=None):
        self._icon_name = icon_name
        self.setIcon(make_icon(icon_name, color, self._icon_size, active_color, disabled_color))


class TabItem(QFrame):
    """Вкладка в стиле Google Chrome: скруглённые верхние углы, активная сливается с панелью."""

    activated = Signal(object)
    closed = Signal(object)
    contextRequested = Signal(object, object)

    def __init__(self, title="Новая вкладка", parent=None, compact=False):
        super().__init__(parent)
        self.setObjectName("tabItem")
        self.setProperty("active", "false")
        self._compact = compact
        self._hover = False
        self._group_name = ""
        self._group_visible = False
        self.setFixedHeight(30 if compact else 36)
        self.setMinimumWidth(56)
        self.setMaximumWidth(240)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._full_title = title

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 6, 0)
        lay.setSpacing(8)
        self.group_bar = QFrame(self)
        self.group_bar.setFixedSize(4, 16)
        self.group_bar.setVisible(False)
        lay.addWidget(self.group_bar)
        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(16, 16)
        self.icon_label.setPixmap(render_pixmap("globe", TEXT_DIM, 16))
        self.title_label = QLabel(self)
        self.title_label.setObjectName("tabTitle")
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.close_btn = IconButton("close", TEXT_DIM, size=10, active_color="#ffffff",
                                    tooltip="Закрыть вкладку", object_name="tabClose", parent=self)
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.clicked.connect(lambda: self.closed.emit(self))
        lay.addWidget(self.icon_label)
        lay.addWidget(self.title_label, 1)
        lay.addWidget(self.close_btn)
        self._close_visible = False
        self.close_btn.setVisible(False)
        self.set_title(title)

    def set_title(self, title):
        self._full_title = (title or "Новая вкладка").strip() or "Новая вкладка"
        self._update_elide()
        tip = self._full_title
        if self._group_name:
            tip = "Группа: %s\n%s" % (self._group_name, self._full_title)
        self.setToolTip(tip)

    def set_group(self, name="", color=""):
        """Цветной маркер группы вкладок (как в Chrome)."""
        self._group_name = (name or "").strip()
        self._group_visible = bool(self._group_name and color)
        try:
            if self._group_visible:
                self.group_bar.setStyleSheet("background-color: %s; border-radius: 2px;" % color)
            self.group_bar.setVisible(self._group_visible)
        except Exception:
            pass
        self.set_title(self._full_title)

    def contextMenuEvent(self, event):
        try:
            self.contextRequested.emit(self, event.globalPos())
        except Exception:
            pass

    def _update_elide(self):
        close_w = (self.close_btn.width() + 8) if self._close_visible else 0
        group_w = (self.group_bar.width() + 8) if getattr(self, "_group_visible", False) else 0
        width = max(20, self.width() - 12 - 6 - 16 - 8 - close_w - group_w - 2)
        metrics = self.title_label.fontMetrics()
        self.title_label.setText(metrics.elidedText(self._full_title, Qt.TextElideMode.ElideRight, width))

    def set_icon(self, icon):
        if icon is not None and not icon.isNull():
            self.icon_label.setPixmap(icon.pixmap(16, 16))
        else:
            self.icon_label.setPixmap(render_pixmap("globe", TEXT_DIM, 16))

    def set_active(self, active: bool):
        self.setProperty("active", "true" if active else "false")
        self.close_btn.set_icon("close", TEXT_COLOR if active else TEXT_DIM, "#ffffff")
        self._sync_close_visibility()
        repolish(self)

    def _sync_close_visibility(self):
        visible = self.property("active") == "true" or self._hover
        if visible != self._close_visible:
            self._close_visible = visible
            self.close_btn.setVisible(visible)
            self._update_elide()

    def enterEvent(self, event):
        self._hover = True
        self._sync_close_visibility()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self._sync_close_visibility()
        super().leaveEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elide()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self)
        elif event.button() == Qt.MouseButton.MiddleButton:
            self.closed.emit(self)
        super().mousePressEvent(event)


class LoadingBar(QWidget):
    """Тонкий анимированный прогресс-бар загрузки под адресной строкой."""

    def __init__(self, accent="#8B5CF6", parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
        self._accent = accent
        self._value = 0.0
        self._target = 0.0
        self._opacity = 0.0
        self._fade_out = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_accent(self, accent):
        self._accent = accent
        self.update()

    def start(self):
        self._fade_out = False
        if self._opacity < 0.05:
            self._value = 0.0
        self._target = max(self._target, 8.0)
        if not self._timer.isActive():
            self._timer.start()

    def set_progress(self, value: int):
        self._fade_out = False
        self._target = max(self._target, float(value))

    def finish(self):
        self._target = 100.0
        self._fade_out = True
        if not self._timer.isActive():
            self._timer.start()

    def reset(self):
        self._target = 0.0
        self._value = 0.0
        self._opacity = 0.0
        self._fade_out = False
        self._timer.stop()
        self.update()

    def _tick(self):
        self._phase += 0.035
        if self._fade_out:
            if self._value < 99.5:
                self._value += (self._target - self._value) * 0.28 + 0.8
            else:
                self._value = 100.0
            if self._value >= 99.9:
                self._opacity -= 0.07
                if self._opacity <= 0:
                    self._opacity = 0.0
                    self._fade_out = False
                    self._target = 0.0
                    self._value = 0.0
                    self._timer.stop()
        else:
            self._opacity = min(1.0, self._opacity + 0.12)
            if self._value < self._target:
                self._value += (self._target - self._value) * 0.22 + 0.15
                self._value = min(self._value, self._target if self._target < 95 else 96.0)
        self.update()

    def paintEvent(self, event):
        if self._opacity <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        h = self.height()
        p.setOpacity(self._opacity)

        track = QColor(255, 255, 255, 14)
        p.fillRect(0, 0, w, h, track)

        chunk_w = max(8.0, w * min(100.0, self._value) / 100.0)
        grad = QLinearGradient(0, 0, chunk_w, 0)
        accent = QColor(self._accent)
        soft = QColor(accent)
        soft.setAlpha(60)
        light = accent.lighter(150)
        grad.setColorAt(0.0, soft)
        grad.setColorAt(0.45, accent)
        grad.setColorAt(1.0, light)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(0, 0, chunk_w, h), 1.5, 1.5)

        # Бегущий блик
        if self._value < 99.5:
            shine_x = (self._phase * 0.9) % 1.0 * chunk_w
            sg = QLinearGradient(shine_x - 46, 0, shine_x + 46, 0)
            sg.setColorAt(0.0, QColor(255, 255, 255, 0))
            sg.setColorAt(0.5, QColor(255, 255, 255, 150))
            sg.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(sg)
            p.drawRoundedRect(QRectF(0, 0, chunk_w, h), 1.5, 1.5)
        p.end()


class Toast(QFrame):
    """Всплывающее уведомление с плавным выездом снизу справа."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setObjectName("astraToast")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 11, 18, 11)
        self.label = QLabel(self)
        self.label.setStyleSheet("background: transparent; color: #ECECF2; font-size: 13px; font-weight: 500;")
        lay.addWidget(self.label)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(420)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade.setDuration(380)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._hide_now)
        self.hide()
        self._target = QPoint(0, 0)

    def show_message(self, text: str, accent="#8B5CF6", duration=2600):
        if not text:
            return
        self.setStyleSheet(
            "QFrame#astraToast { background-color: rgba(16,14,26,0.93); border: 1px solid %s; border-radius: 13px; }"
            % theme.rgba(accent, 0.55)
        )
        self.label.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is None:
            return
        self._target = QPoint(parent.width() - self.width() - 24, parent.height() - self.height() - 24)
        self.move(self._target.x(), self._target.y() + 18)
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(self.pos())
        self._anim.setEndValue(self._target)
        self._anim.start()
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._timer.start(duration)

    def reposition(self):
        parent = self.parentWidget()
        if parent is None:
            return
        self._target = QPoint(parent.width() - self.width() - 24, parent.height() - self.height() - 24)
        if self.isVisible():
            self.move(self._target)

    def _hide_now(self):
        self._anim.stop()
        self._anim.setStartValue(self.pos())
        self._anim.setEndValue(QPoint(self._target.x(), self._target.y() + 14))
        self._anim.start()
        self._fade.stop()
        self._fade.setStartValue(self._effect.opacity())
        self._fade.setEndValue(0.0)
        self._fade.start()
        QTimer.singleShot(420, self._hide_if_faded)

    def _hide_if_faded(self):
        if self._effect.opacity() <= 0.05:
            self.hide()


class Toggle(QAbstractButton):
    """Свой переключатель (анимированный) для панели лимитера."""

    def __init__(self, checked=False, accent="#8B5CF6", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._accent = accent
        self._offset = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._on_toggled)

    def set_accent(self, accent):
        self._accent = accent
        self.update()

    def _on_toggled(self, checked):
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def _on_anim(self, value):
        self._offset = float(value)
        self.update()

    def sizeHint(self):
        return QSize(46, 26)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        rad = r.height() / 2
        accent = QColor(self._accent)
        off = QColor(255, 255, 255, 22)
        track = QColor(
            int(off.red() + (accent.red() - off.red()) * self._offset),
            int(off.green() + (accent.green() - off.green()) * self._offset),
            int(off.blue() + (accent.blue() - off.blue()) * self._offset),
            int(off.alpha() + (235 - off.alpha()) * self._offset),
        )
        border = QColor(255, 255, 255, int(46 + 90 * self._offset))
        p.setPen(QPen(border, 1))
        p.setBrush(track)
        p.drawRoundedRect(r, rad, rad)
        knob = 20.0
        x = 3.0 + self._offset * (self.width() - 6.0 - knob)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QRectF(x, 3.0, knob, knob))
        p.end()


class Grip(QWidget):
    """Невидимая рамка-захват для изменения размера окна без системной рамки."""

    def __init__(self, window, edges, cursor):
        super().__init__(window)
        self._window = window
        self._edges = edges
        self.setCursor(cursor)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemResize(self._edges)
            event.accept()
            return
        super().mousePressEvent(event)


def _title_label(text, size=13, weight=QFont.Weight.DemiBold, color=None):
    lbl = QLabel(text)
    f = lbl.font()
    f.setPointSizeF(size * 0.75)
    f.setWeight(weight)
    lbl.setFont(f)
    if color:
        lbl.setStyleSheet("background: transparent; color: %s;" % color)
    return lbl


class SidePanel(QFrame):
    """Боковая панель приложений: Telegram, музыка и заметки не закрывают текущую страницу."""

    closeRequested = Signal()
    appSelected = Signal(str)

    def __init__(self, apps, accent="#8B5CF6", parent=None):
        super().__init__(parent)
        self.setObjectName("sidePanel")
        self._accent = accent
        self._buttons = {}
        self._content = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget(self)
        head.setFixedHeight(46)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(12, 6, 8, 6)
        hl.setSpacing(4)
        title = _title_label("Боковая панель", 12, QFont.Weight.DemiBold, TEXT_DIM)
        hl.addWidget(title)
        hl.addStretch(1)
        for key, icon, tip in apps:
            btn = IconButton(icon, TEXT_DIM, 17, active_color=accent, tooltip=tip,
                             object_name="sideAppBtn", parent=head)
            btn._astra_icon = icon
            btn._app_key = key
            btn.setProperty("active", "false")
            btn.clicked.connect(lambda checked=False, k=key: self.appSelected.emit(k))
            self._buttons[key] = btn
            hl.addWidget(btn)
        sep = QFrame(head)
        sep.setFixedWidth(1)
        sep.setStyleSheet("background: rgba(255,255,255,0.09);")
        hl.addWidget(sep)
        close = IconButton("close", TEXT_DIM, 13, active_color="#ffffff", tooltip="Закрыть панель",
                           object_name="panelClose", parent=head)
        close.clicked.connect(self.closeRequested.emit)
        hl.addWidget(close)
        root.addWidget(head)

        self._body = QVBoxLayout()
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(0)
        root.addLayout(self._body, 1)

    def set_view(self, widget):
        self._content = widget
        self._body.addWidget(widget, 1)

    def set_active_app(self, key):
        self._refresh_icons(key)

    def set_accent(self, accent):
        self._accent = accent
        for key, btn in self._buttons.items():
            active = key == getattr(self, "_active", None)
            btn.set_icon(getattr(btn, "_astra_icon", "panel"), accent if active else TEXT_DIM, accent)

    def show_app(self, key):
        self._active = key
        self._refresh_icons(key)

    def _refresh_icons(self, active_key):
        self._active = active_key
        for key, btn in self._buttons.items():
            active = key == active_key
            btn.setProperty("active", "true" if active else "false")
            btn.set_icon(getattr(btn, "_astra_icon", "panel"), self._accent if active else TEXT_DIM, self._accent)
            repolish(btn)


class LimiterPanel(QFrame):
    """Панель «Ограничитель ресурсов» в духе Opera GX Control."""

    closeRequested = Signal()
    settingsPatched = Signal(dict)

    def __init__(self, settings, accent="#8B5CF6", parent=None):
        super().__init__(parent)
        self.setObjectName("limiterPanel")
        self._accent = accent
        self._loading = True

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("Ограничитель ресурсов")
        title.setObjectName("panelTitle")
        sub = QLabel("Контроль RAM и CPU как в Opera GX")
        sub.setObjectName("panelSub")
        titles.addWidget(title)
        titles.addWidget(sub)
        head.addLayout(titles, 1)
        close = IconButton("close", TEXT_DIM, size=14, active_color="#ffffff", tooltip="Закрыть",
                           object_name="panelClose", parent=self)
        close.clicked.connect(self.closeRequested.emit)
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        # ---------- RAM ----------
        ram_card = QFrame()
        ram_card.setObjectName("statCard")
        rc = QVBoxLayout(ram_card)
        rc.setContentsMargins(14, 12, 14, 14)
        rc.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(_title_label("ОПЕРАТИВНАЯ ПАМЯТЬ", 10.5, QFont.Weight.DemiBold, TEXT_DIM))
        row.addStretch(1)
        self.ram_limit_hint = _title_label("лимит 2048 МБ", 11, QFont.Weight.Normal, TEXT_DIM)
        row.addWidget(self.ram_limit_hint)
        rc.addLayout(row)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.ram_value = QLabel("0 МБ")
        self.ram_value.setObjectName("statValue")
        row2.addWidget(self.ram_value)
        row2.addStretch(1)
        self.ram_hint = _title_label("0% от лимита", 11, QFont.Weight.Normal, TEXT_DIM)
        row2.addWidget(self.ram_hint, 0, Qt.AlignmentFlag.AlignBottom)
        rc.addLayout(row2)
        self.ram_bar = QProgressBar()
        self.ram_bar.setObjectName("meter")
        self.ram_bar.setRange(0, 100)
        self.ram_bar.setValue(0)
        self.ram_bar.setTextVisible(False)
        rc.addWidget(self.ram_bar)
        self.ram_card = ram_card
        root.addWidget(ram_card)

        # ---------- CPU ----------
        cpu_card = QFrame()
        cpu_card.setObjectName("statCard")
        cc = QVBoxLayout(cpu_card)
        cc.setContentsMargins(14, 12, 14, 14)
        cc.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(_title_label("ПРОЦЕССОР", 10.5, QFont.Weight.DemiBold, TEXT_DIM))
        row.addStretch(1)
        self.cpu_value = QLabel("0 %")
        self.cpu_value.setObjectName("statValue")
        row.addWidget(self.cpu_value)
        cc.addLayout(row)
        self.cpu_bar = QProgressBar()
        self.cpu_bar.setObjectName("meter")
        self.cpu_bar.setRange(0, 100)
        self.cpu_bar.setValue(0)
        self.cpu_bar.setTextVisible(False)
        cc.addWidget(self.cpu_bar)
        root.addWidget(cpu_card)

        # ---------- Лимит RAM ----------
        lim_card = QFrame()
        lim_card.setObjectName("statCard")
        lc = QVBoxLayout(lim_card)
        lc.setContentsMargins(14, 12, 14, 12)
        lc.setSpacing(4)
        row = QHBoxLayout()
        row.addWidget(_title_label("Лимит RAM", 13, QFont.Weight.DemiBold))
        row.addStretch(1)
        self.limit_value = QLabel("2048 МБ")
        self.limit_value.setObjectName("limitValue")
        row.addWidget(self.limit_value)
        lc.addLayout(row)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setObjectName("limitSlider")
        self.slider.setRange(0, 8192)
        self.slider.setSingleStep(128)
        self.slider.setPageStep(256)
        self.slider.setValue(int(settings.get("ramLimitMb") or 2048))
        self.slider.valueChanged.connect(self._on_slider)
        lc.addWidget(self.slider)
        caps = QHBoxLayout()
        caps.addWidget(_title_label("Выкл", 10.5, QFont.Weight.Normal, TEXT_DIM))
        caps.addStretch(1)
        caps.addWidget(_title_label("8192 МБ", 10.5, QFont.Weight.Normal, TEXT_DIM))
        lc.addLayout(caps)
        root.addWidget(lim_card)

        # ---------- Переключатели ----------
        self.toggle_enabled = self._toggle_row(root, "Ограничитель включён", "Следит за потреблением памяти",
                                               bool(settings.get("limiterEnabled", True)), "limiterEnabled")
        self.toggle_freeze = self._toggle_row(root, "Заморозка фоновых вкладок", "Экономия CPU: неактивные вкладки засыпают",
                                               bool(settings.get("freezeInactive", False)), "freezeInactive")
        self.toggle_game = self._toggle_row(root, "Игровой режим", "Меньше RAM в фоне: заморозка вкладок и очистка памяти",
                                             bool(settings.get("gameMode", False)), "gameMode")

        info_card = QFrame()
        info_card.setObjectName("statCard")
        ic = QVBoxLayout(info_card)
        ic.setContentsMargins(14, 10, 14, 10)
        ic.setSpacing(4)
        self.frozen_label = QLabel("Заморожено вкладок: 0")
        self.frozen_label.setObjectName("infoLabel")
        self.blocked_label = QLabel("Заблокировано трекеров: 0")
        self.blocked_label.setObjectName("infoLabel")
        ic.addWidget(self.frozen_label)
        ic.addWidget(self.blocked_label)
        root.addWidget(info_card)
        root.addStretch(1)

        self._loading = False

    def _toggle_row(self, root_layout, title, subtitle, checked, key):
        row_w = QWidget(self)
        hl = QHBoxLayout(row_w)
        hl.setContentsMargins(2, 4, 2, 4)
        hl.setSpacing(10)
        tl = QVBoxLayout()
        tl.setSpacing(1)
        tl.addWidget(_title_label(title, 13, QFont.Weight.DemiBold))
        tl.addWidget(_title_label(subtitle, 11, QFont.Weight.Normal, TEXT_DIM))
        hl.addLayout(tl, 1)
        tg = Toggle(checked, self._accent, row_w)
        tg.toggled.connect(lambda on, k=key: self._emit_patch({k: bool(on)}))
        hl.addWidget(tg)
        root_layout.addWidget(row_w)
        return tg

    def _emit_patch(self, patch):
        if not self._loading:
            self.settingsPatched.emit(patch)

    def _on_slider(self, value):
        rounded = int(round(value / 128.0) * 128)
        if rounded == 0:
            self.limit_value.setText("Выкл")
        else:
            self.limit_value.setText("%d МБ" % rounded)
        if not self._loading:
            self._emit_patch({"ramLimitMb": rounded})

    def set_accent(self, accent):
        self._accent = accent
        self.toggle_enabled.set_accent(accent)
        self.toggle_freeze.set_accent(accent)
        self.toggle_game.set_accent(accent)

    def set_state(self, settings, frozen_count=0, blocked_count=0):
        self._loading = True
        try:
            limit = int(settings.get("ramLimitMb") or 0)
            self.slider.setValue(limit)
            self.limit_value.setText("Выкл" if limit == 0 else "%d МБ" % limit)
            self.toggle_enabled.setChecked(bool(settings.get("limiterEnabled", True)))
            self.toggle_freeze.setChecked(bool(settings.get("freezeInactive", False)))
            self.toggle_game.setChecked(bool(settings.get("gameMode", False)))
            self.ram_limit_hint.setText("лимит выкл" if limit == 0 else "лимит %d МБ" % limit)
            self.frozen_label.setText("Заморожено вкладок: %d" % frozen_count)
            self.blocked_label.setText("Заблокировано трекеров: %d" % blocked_count)
        finally:
            self._loading = False

    def update_stats(self, stats: dict):
        mem = int(stats.get("memMb", 0))
        cpu = float(stats.get("cpu", 0.0))
        limit = int(stats.get("limitMb", 0))
        over = bool(stats.get("over", False))
        self.ram_value.setText("%d МБ" % mem)
        if limit > 0:
            pct = int(min(100, mem * 100 / limit))
            self.ram_hint.setText("%d%% от лимита" % pct)
            self.ram_bar.setValue(pct)
        else:
            pct = int(min(100, mem * 100 / 4096))
            self.ram_hint.setText("лимит отключён")
            self.ram_bar.setValue(pct)
        self.cpu_value.setText("%.0f %%" % cpu)
        self.cpu_bar.setValue(int(min(100, cpu)))
        for w in (self.ram_card, self.ram_bar):
            if w.property("alert") != ("true" if over else "false"):
                w.setProperty("alert", "true" if over else "false")
                repolish(w)
