from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil
from PyQt6.QtCore import (
    QDateTime,
    QEasingCurve,
    QPropertyAnimation,
    QRect,
    QRectF,
    QTimer,
    QUrl,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDateTimeEdit,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from logger import assistant_logger


def format_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def format_duration_words(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours:
        return f"{hours} hour {minutes} min {secs} sec"
    if minutes:
        return f"{minutes} min {secs} sec"
    return f"{secs} sec"


class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, document: Any) -> None:
        super().__init__(document)
        self.rules: list[tuple[re.Pattern[str], QTextCharFormat]] = []
        palette = {
            "keyword": "#569cd6",
            "string": "#ce9178",
            "comment": "#6a9955",
            "number": "#b5cea8",
            "function": "#dcdcaa",
        }
        keywords = (
            "class|def|return|if|elif|else|for|while|try|except|finally|with|as|import|from|"
            "const|let|var|function|async|await|true|false|null|None|True|False"
        )
        self._add_rule(rf"\b({keywords})\b", palette["keyword"])
        self._add_rule(r"(['\"])(?:\\.|(?!\1).)*\1", palette["string"])
        self._add_rule(r"#.*$|//.*$", palette["comment"])
        self._add_rule(r"\b\d+(?:\.\d+)?\b", palette["number"])
        self._add_rule(r"\b[A-Za-z_]\w*(?=\()", palette["function"])

    def _add_rule(self, pattern: str, color: str) -> None:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        self.rules.append((re.compile(pattern), fmt))

    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self.rules:
            for match in pattern.finditer(text):
                self.setFormat(match.start(), match.end() - match.start(), fmt)


class CodeBlockWidget(QFrame):
    def __init__(self, code: str, language: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("codeBlock")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        header = QWidget()
        header.setObjectName("codeHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(10, 6, 8, 6)
        lang_label = QLabel(language or "code")
        lang_label.setObjectName("codeLang")
        header_layout.addWidget(lang_label)
        header_layout.addStretch()
        copy = QPushButton("Copy")
        copy.setObjectName("copyCodeBtn")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(code))
        header_layout.addWidget(copy)
        layout.addWidget(header)
        editor = QPlainTextEdit()
        editor.setObjectName("codeEditor")
        editor.setReadOnly(True)
        editor.setPlainText(code)
        editor.setMinimumHeight(min(260, max(96, 22 * (code.count("\n") + 2))))
        font = QFont("Cascadia Mono")
        font.setPointSize(10)
        editor.setFont(font)
        editor._highlighter = CodeHighlighter(editor.document())  # type: ignore[attr-defined]
        layout.addWidget(editor)


class CoverProgressWidget(QWidget):
    seek_requested = pyqtSignal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(210, 210)
        self.setMaximumSize(260, 260)
        self.progress = 0.0
        self.cover = QPixmap()

    def set_progress(self, value: float) -> None:
        self.progress = max(0.0, min(1.0, value))
        self.update()

    def set_cover(self, pixmap: QPixmap | None) -> None:
        self.cover = pixmap or QPixmap()
        self.update()

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(14, 14, -14, -14)
        center = rect.center()
        radius = min(rect.width(), rect.height()) // 2
        image_rect = QRect(center.x() - radius + 13, center.y() - radius + 13, (radius - 13) * 2, (radius - 13) * 2)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#15191b"))
        painter.drawEllipse(image_rect)

        if not self.cover.isNull():
            path = QPainterPath()
            path.addEllipse(QRectF(image_rect))
            painter.setClipPath(path)
            painter.drawPixmap(image_rect, self.cover.scaled(image_rect.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
            painter.setClipping(False)
        else:
            painter.setPen(QColor("#596460"))
            painter.drawText(image_rect, Qt.AlignmentFlag.AlignCenter, "NO COVER")

        ring_rect = rect.adjusted(6, 6, -6, -6)
        painter.setPen(QPen(QColor("#26302f"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(ring_rect, 0, 360 * 16)
        painter.setPen(QPen(QColor("#50ddc4"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(ring_rect, 90 * 16, int(-360 * 16 * self.progress))

    def mousePressEvent(self, event: Any) -> None:
        self._seek_from_pos(event.position().x(), event.position().y())

    def mouseMoveEvent(self, event: Any) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._seek_from_pos(event.position().x(), event.position().y())

    def _seek_from_pos(self, x: float, y: float) -> None:
        import math

        center = self.rect().center()
        angle = math.atan2(y - center.y(), x - center.x())
        degrees = (math.degrees(angle) + 450) % 360
        self.seek_requested.emit(degrees / 360.0)


class SystemStatsWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statsWidget")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(14)
        self.cpu_label = QLabel()
        self.ram_label = QLabel()
        self.battery_label = QLabel()
        self.time_label = QLabel()
        for label in [self.cpu_label, self.ram_label, self.battery_label, self.time_label]:
            label.setObjectName("statLabel")
            layout.addWidget(label)
        layout.addStretch()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()

    def refresh(self) -> None:
        battery = psutil.sensors_battery()
        battery_text = "AC power" if not battery else f"Battery {battery.percent:.0f}%"
        self.cpu_label.setText(f"CPU {psutil.cpu_percent():.0f}%")
        self.ram_label.setText(f"RAM {psutil.virtual_memory().percent:.0f}%")
        self.battery_label.setText(battery_text)
        self.time_label.setText(datetime.now().strftime("%H:%M:%S"))


class MainWindow(QMainWindow):
    command_submitted = pyqtSignal(str)
    voice_requested = pyqtSignal()
    app_exit_requested = pyqtSignal()
    news_loaded = pyqtSignal(list)

    def __init__(self, assistant_core: Any) -> None:
        super().__init__()
        self.assistant = assistant_core
        self.db = assistant_core.db
        self.executor = assistant_core.executor
        self._drag_pos = None
        self._visible_geometry = QRect()
        self._hidden_geometry = QRect()
        self._last_cover_path = ""
        self._news_items: list[dict[str, Any]] = []
        self._last_ai_prompt_shown = ""
        self._ai_thinking_widget: QWidget | None = None

        self.setWindowTitle("Astra Voice Console")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._position_window()
        self._build_ui()
        self._apply_styles()
        self._connect_assistant_signals()
        self.setGeometry(self._hidden_geometry)

        self.slide_animation = QPropertyAnimation(self, b"geometry", self)
        self.slide_animation.setDuration(260)
        self.slide_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.event_timer = QTimer(self)
        self.event_timer.timeout.connect(self.check_events)
        self.event_timer.start(max(10, self.assistant.config.reminder_check_interval) * 1000)

        self.music_timer = QTimer(self)
        self.music_timer.timeout.connect(self.refresh_music_status)
        self.music_timer.start(350)

        self.guardian_timer = QTimer(self)
        self.guardian_timer.timeout.connect(self.check_guardian)
        self.guardian_timer.start(45_000)

        self.activity_timer = QTimer(self)
        self.activity_timer.timeout.connect(self.refresh_tracking)
        self.activity_timer.start(5_000)

        assistant_logger.log_info("Main window ready", "ui")

    def _position_window(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        width = 440
        height = max(640, screen.height() - 100)
        y = 50
        self._visible_geometry = QRect(screen.right() - width - 8, y, width, height)
        self._hidden_geometry = QRect(screen.right() - 10, y, width, height)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        layout.addWidget(self._title_bar())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._chat_tab(), "Chat")
        self.tabs.addTab(self._ai_tab(), "AI")
        self.tabs.addTab(self._events_tab(), "Events")
        self.tabs.addTab(self._music_tab(), "Music")
        self.tabs.addTab(self._news_tab(), "News")
        self.tabs.addTab(self._control_tab(), "Control")
        self.tabs.addTab(self._tracking_tab(), "Activity")
        self.tabs.addTab(self._stats_tab(), "Stats")
        layout.addWidget(self.tabs, stretch=1)
        layout.addWidget(SystemStatsWidget())

    def _title_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("titleBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 8, 8, 8)
        self.status_dot = QLabel("*")
        self.status_dot.setObjectName("statusDot")
        layout.addWidget(self.status_dot)
        title = QLabel("ASTRA COMMAND CENTER")
        title.setObjectName("titleLabel")
        layout.addWidget(title)
        layout.addStretch()
        minimize = QPushButton("-")
        minimize.setObjectName("minimizeBtn")
        minimize.clicked.connect(self.animate_hide)
        layout.addWidget(minimize)
        close = QPushButton("x")
        close.setObjectName("closeBtn")
        close.clicked.connect(self.animate_hide)
        layout.addWidget(close)
        bar.mousePressEvent = self._title_mouse_press
        bar.mouseMoveEvent = self._title_mouse_move
        return bar

    def _chat_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        self.chat_display = QTextEdit()
        self.chat_display.setObjectName("chatDisplay")
        self.chat_display.setReadOnly(True)
        layout.addWidget(self.chat_display, stretch=1)
        input_layout = QHBoxLayout()
        self.command_input = QLineEdit()
        self.command_input.setObjectName("commandInput")
        self.command_input.setPlaceholderText("Type a command...")
        self.command_input.returnPressed.connect(self._submit_command)
        input_layout.addWidget(self.command_input, stretch=1)
        for label, slot in [("Send", self._submit_command), ("Mic", self.voice_requested.emit)]:
            button = QPushButton(label)
            button.clicked.connect(slot)
            input_layout.addWidget(button)
        layout.addLayout(input_layout)
        quick = QHBoxLayout()
        for label, command in [
            ("Shot", "screenshot"),
            ("Photo", "take photo"),
            ("Music", "play music"),
            ("Record", "start screen recording"),
            ("Ask AI", "ask AI question summarize this voice assistant project"),
        ]:
            button = QPushButton(label)
            button.clicked.connect(lambda _, c=command: self._quick_command(c))
            quick.addWidget(button)
        layout.addLayout(quick)
        return widget

    def _ai_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        self.ai_scroll = QScrollArea()
        self.ai_scroll.setWidgetResizable(True)
        self.ai_scroll.setObjectName("aiScroll")
        self.ai_messages = QWidget()
        self.ai_messages.setObjectName("aiMessages")
        self.ai_messages_layout = QVBoxLayout(self.ai_messages)
        self.ai_messages_layout.setSpacing(10)
        self.ai_messages_layout.addStretch()
        self.ai_scroll.setWidget(self.ai_messages)
        layout.addWidget(self.ai_scroll, stretch=1)
        input_layout = QHBoxLayout()
        self.ai_input = QLineEdit()
        self.ai_input.setPlaceholderText("Ask AI manually...")
        self.ai_input.returnPressed.connect(self.submit_ai_prompt)
        input_layout.addWidget(self.ai_input, stretch=1)
        send = QPushButton("Ask")
        send.clicked.connect(self.submit_ai_prompt)
        input_layout.addWidget(send)
        layout.addLayout(input_layout)
        return widget

    def _events_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        form = QGroupBox("New reminder")
        grid = QGridLayout(form)
        grid.addWidget(QLabel("Title"), 0, 0)
        self.event_title = QLineEdit()
        grid.addWidget(self.event_title, 0, 1)
        self.event_title_hint = QLabel("")
        self.event_title_hint.setObjectName("fieldHint")
        grid.addWidget(self.event_title_hint, 1, 1)
        grid.addWidget(QLabel("Time"), 2, 0)
        self.event_time = QDateTimeEdit()
        self.event_time.setCalendarPopup(True)
        self.event_time.setDateTime(QDateTime.currentDateTime().addSecs(900))
        grid.addWidget(self.event_time, 2, 1)
        lead_label = QLabel("Remind before")
        lead_label.setToolTip("How many minutes before the selected time Astra should remind you.")
        grid.addWidget(lead_label, 3, 0)
        self.reminder_spin = QSpinBox()
        self.reminder_spin.setRange(0, 240)
        self.reminder_spin.setValue(15)
        self.reminder_spin.setSuffix(" min")
        self.reminder_spin.setToolTip("Example: 15 means remind 15 minutes before the event time.")
        grid.addWidget(self.reminder_spin, 3, 1)
        add = QPushButton("Add")
        add.clicked.connect(self.add_event)
        grid.addWidget(add, 4, 0, 1, 2)
        layout.addWidget(form)
        self.events_list = QListWidget()
        self.events_list.setObjectName("eventsList")
        layout.addWidget(self.events_list, stretch=1)
        self.load_events()
        return widget

    def _music_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)
        self.cover_progress = CoverProgressWidget()
        self.cover_progress.seek_requested.connect(self.seek_music_ratio)
        cover_row = QHBoxLayout()
        cover_row.addStretch()
        back_col = QVBoxLayout()
        for label, seconds in [("-30", -30), ("-10", -10), ("-5", -5)]:
            button = QPushButton(label)
            button.setObjectName("miniMusicBtn")
            button.clicked.connect(lambda _, s=seconds: self.skip_music(s))
            back_col.addWidget(button)
        cover_row.addLayout(back_col)
        cover_row.addWidget(self.cover_progress)
        forward_col = QVBoxLayout()
        for label, seconds in [("+5", 5), ("+10", 10), ("+30", 30)]:
            button = QPushButton(label)
            button.setObjectName("miniMusicBtn")
            button.clicked.connect(lambda _, s=seconds: self.skip_music(s))
            forward_col.addWidget(button)
        cover_row.addLayout(forward_col)
        cover_row.addStretch()
        layout.addLayout(cover_row)

        self.now_playing = QLabel("No track loaded")
        self.now_playing.setObjectName("nowPlayingLabel")
        self.now_playing.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.now_playing)
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setObjectName("musicTimeLabel")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.time_label)

        controls = QHBoxLayout()
        for label, slot in [
            ("Play", self.play_music),
            ("Pause", self.pause_music),
            ("Next", self.play_next),
        ]:
            button = QPushButton(label)
            button.clicked.connect(slot)
            controls.addWidget(button)
        layout.addLayout(controls)

        self.playlist = QListWidget()
        self.playlist.setObjectName("playlist")
        self.playlist.itemPressed.connect(self.play_selected_track)
        layout.addWidget(self.playlist, stretch=1)
        self.refresh_playlist()
        return widget

    def _news_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        top = QHBoxLayout()
        title = QLabel("Latest news")
        title.setObjectName("sectionTitle")
        top.addWidget(title)
        top.addStretch()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_news)
        top.addWidget(refresh)
        layout.addLayout(top)
        self.news_scroll = QScrollArea()
        self.news_scroll.setWidgetResizable(True)
        self.news_scroll.setObjectName("newsScroll")
        self.news_container = QWidget()
        self.news_layout = QVBoxLayout(self.news_container)
        self.news_layout.setSpacing(8)
        self.news_scroll.setWidget(self.news_container)
        layout.addWidget(self.news_scroll, stretch=1)
        self.news_loaded.connect(self.render_news)
        self.news_timer = QTimer(self)
        self.news_timer.timeout.connect(self.refresh_news)
        self.news_timer.start(30 * 60 * 1000)
        QTimer.singleShot(600, self.refresh_news)
        return widget

    def _control_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        grid = QGridLayout()
        actions = [
            ("Screenshot", "screenshot"),
            ("Photo", "take photo"),
            ("Rec Start", "start screen recording"),
            ("Rec Pause", "pause screen recording"),
            ("Rec Resume", "resume screen recording"),
            ("Rec Stop", "stop screen recording"),
            ("Ask AI", "ask AI question explain this project architecture"),
            ("Lock", "lock system"),
            ("Battery", "battery"),
            ("System", "system status"),
            ("Search", "search openai"),
            ("Timer", "timer 1 minute"),
        ]
        for index, (label, command) in enumerate(actions):
            button = QPushButton(label)
            button.clicked.connect(lambda _, c=command: self._quick_command(c))
            grid.addWidget(button, index // 3, index % 3)
        layout.addLayout(grid)
        record_box = QGroupBox("Screen recording")
        record_layout = QGridLayout(record_box)
        self.record_mic_check = QCheckBox("Microphone")
        self.record_mic_check.setChecked(self.executor.recorder.include_microphone)
        self.record_mic_check.toggled.connect(lambda value: self.executor.recorder.set_audio_sources(microphone=value))
        self.record_system_check = QCheckBox("Background audio")
        self.record_system_check.setChecked(self.executor.recorder.include_system_audio)
        self.record_system_check.toggled.connect(lambda value: self.executor.recorder.set_audio_sources(system_audio=value))
        record_layout.addWidget(self.record_mic_check, 0, 0)
        record_layout.addWidget(self.record_system_check, 0, 1)
        layout.addWidget(record_box)
        wake_box = QGroupBox("Wake word")
        wake_layout = QHBoxLayout(wake_box)
        self.wake_check = QCheckBox("Enabled")
        self.wake_check.setChecked(self.assistant.config.wake_word_enabled)
        self.wake_check.toggled.connect(self.toggle_wake_word)
        wake_layout.addWidget(self.wake_check)
        self.wake_text = QLineEdit(self.assistant.config.wake_word)
        wake_layout.addWidget(self.wake_text)
        layout.addWidget(wake_box)
        layout.addStretch()
        return widget

    def _tracking_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        self.activity_total = QLabel("Today")
        self.activity_total.setObjectName("activityTotal")
        layout.addWidget(self.activity_total)
        self.activity_scroll = QScrollArea()
        self.activity_scroll.setWidgetResizable(True)
        self.activity_scroll.setObjectName("activityScroll")
        self.activity_container = QWidget()
        self.activity_layout = QVBoxLayout(self.activity_container)
        self.activity_layout.setSpacing(8)
        self.activity_scroll.setWidget(self.activity_container)
        layout.addWidget(self.activity_scroll, stretch=1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_tracking)
        layout.addWidget(refresh)
        self.refresh_tracking()
        return widget

    def _stats_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        self.stats_text = QTextEdit()
        self.stats_text.setObjectName("statsText")
        self.stats_text.setReadOnly(True)
        layout.addWidget(self.stats_text, stretch=1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_stats)
        layout.addWidget(refresh)
        clear = QPushButton("Clear command stats")
        clear.clicked.connect(self.clear_stats)
        layout.addWidget(clear)
        self.refresh_stats()
        return widget

    def _connect_assistant_signals(self) -> None:
        self.assistant.bridge.chat_message.connect(self.add_chat_message)
        self.assistant.bridge.status_changed.connect(self.set_status)
        self.assistant.bridge.playlist_changed.connect(self.refresh_playlist)
        self.assistant.bridge.stats_changed.connect(self.refresh_stats)
        self.assistant.bridge.ai_response.connect(self.display_ai_response)
        self.assistant.bridge.activity_changed.connect(self.refresh_tracking)

    def _apply_styles(self) -> None:
        try:
            with open("gui/styles.qss", "r", encoding="utf-8") as handle:
                self.setStyleSheet(handle.read())
        except FileNotFoundError:
            assistant_logger.log_warning("styles.qss not found", "ui")

    def enterEvent(self, event: Any) -> None:
        if self.geometry().x() >= self._hidden_geometry.x() - 2:
            self.animate_show()

    def animate_show(self) -> None:
        self.slide_animation.stop()
        self.slide_animation.setStartValue(self.geometry())
        self.slide_animation.setEndValue(self._visible_geometry)
        self.slide_animation.start()

    def animate_hide(self) -> None:
        self.slide_animation.stop()
        self.slide_animation.setStartValue(self.geometry())
        self.slide_animation.setEndValue(self._hidden_geometry)
        self.slide_animation.start()

    def _title_mouse_press(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()

    def _title_mouse_move(self, event: Any) -> None:
        if event.buttons() == Qt.MouseButton.LeftButton and self._drag_pos:
            delta = event.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = event.globalPosition().toPoint()

    def _submit_command(self) -> None:
        command = self.command_input.text().strip()
        if command:
            self.command_input.clear()
            self.add_chat_message("You", command)
            self.command_submitted.emit(command)

    def _quick_command(self, command: str) -> None:
        self.command_input.setText(command)
        self._submit_command()

    def add_chat_message(self, sender: str, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.chat_display.append(f"[{timestamp}] <b>{sender}</b>: {message}")
        cursor = self.chat_display.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.chat_display.setTextCursor(cursor)

    def submit_ai_prompt(self) -> None:
        prompt = self.ai_input.text().strip()
        if not prompt:
            return
        self.ai_input.clear()
        self.command_submitted.emit(f"ask ai {prompt}")

    def show_ai_panel(self, prompt: str = "") -> None:
        self.animate_show()
        self.tabs.setCurrentWidget(self.ai_scroll.parentWidget())
        if prompt:
            if prompt != self._last_ai_prompt_shown:
                self._add_ai_message("You", prompt, "user")
                self._last_ai_prompt_shown = prompt
            self._ai_thinking_widget = self._add_ai_message("Astra AI", "Thinking...", "assistant")

    def display_ai_response(self, prompt: str, response: str) -> None:
        self.animate_show()
        self.tabs.setCurrentWidget(self.ai_scroll.parentWidget())
        if self._ai_thinking_widget:
            self._ai_thinking_widget.deleteLater()
            self._ai_thinking_widget = None
        self._add_ai_message("Astra AI", response, "assistant")

    def _add_ai_message(self, sender: str, text: str, role: str) -> QWidget:
        bubble = QFrame()
        bubble.setObjectName("aiUserBubble" if role == "user" else "aiAssistantBubble")
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(12, 10, 12, 10)
        name = QLabel(sender)
        name.setObjectName("aiSender")
        bubble_layout.addWidget(name)
        parts = self._split_markdown_code(text)
        for kind, content, language in parts:
            if kind == "code":
                bubble_layout.addWidget(CodeBlockWidget(content, language))
            else:
                body = QTextBrowser()
                body.setObjectName("aiMessageText")
                body.setOpenExternalLinks(True)
                body.setMarkdown(content.strip() or " ")
                body.setMaximumHeight(max(70, min(500, 22 * (content.count("\n") + 4))))
                bubble_layout.addWidget(body)
        self.ai_messages_layout.insertWidget(max(0, self.ai_messages_layout.count() - 1), bubble)
        QTimer.singleShot(50, lambda: self.ai_scroll.verticalScrollBar().setValue(self.ai_scroll.verticalScrollBar().maximum()))
        return bubble

    def _split_markdown_code(self, text: str) -> list[tuple[str, str, str]]:
        parts: list[tuple[str, str, str]] = []
        cursor = 0
        for match in re.finditer(r"```(\w+)?\n(.*?)```", text, flags=re.DOTALL):
            if match.start() > cursor:
                parts.append(("text", text[cursor:match.start()], ""))
            parts.append(("code", match.group(2).rstrip(), match.group(1) or ""))
            cursor = match.end()
        if cursor < len(text):
            parts.append(("text", text[cursor:], ""))
        return parts or [("text", text, "")]

    def set_status(self, status: str) -> None:
        self.status_dot.setToolTip(status)
        self.status_dot.setProperty("state", status)
        self.status_dot.style().unpolish(self.status_dot)
        self.status_dot.style().polish(self.status_dot)

    def add_event(self) -> None:
        title = self.event_title.text().strip()
        if not title:
            QMessageBox.warning(self, "Missing title", "Please enter a reminder title.")
            return
        if not re.fullmatch(r"[A-Za-z0-9 .,!?:;_\-()]+", title):
            self.event_title_hint.setText("Only English letters, numbers, and simple punctuation are allowed.")
            return
        self.event_title_hint.setText("")
        event_time = self.event_time.dateTime().toString("yyyy-MM-dd HH:mm")
        self.db.add_event(title, event_time, reminder_minutes=self.reminder_spin.value())
        self.event_title.clear()
        self.add_chat_message("System", f"Reminder added: {title} at {event_time}")
        self.load_events()

    def load_events(self) -> None:
        self.events_list.clear()
        for event in self.db.get_events(check_upcoming=True):
            self.events_list.addItem(f"{event['id']}. {event['title']} - {event['event_time']}")

    def check_events(self) -> None:
        for event in self.db.get_due_events():
            self.add_chat_message("Reminder", f"{event['title']} - {event['event_time']}")
            if not getattr(self.assistant.config, "silent_mode", False):
                self.assistant.tts.speak(f"Reminder: {event['title']}", "en")
                QTimer.singleShot(2500, lambda title=event["title"]: self.assistant.tts.speak(f"Reminder: {title}", "en"))
            self.db.mark_event_notified(event["id"])
        self.load_events()
        self.check_predictions()

    def check_predictions(self) -> None:
        now_key = datetime.now().strftime("%Y-%m-%d %H:%M")
        if self.db.get_setting("last_prediction_prompt") == now_key:
            return
        suggestions = self.db.get_suggestions()
        if not suggestions:
            return
        command = suggestions[0]["command"]
        self.db.set_setting("last_prediction_prompt", now_key)
        self.add_chat_message("Predictive", f"You often run '{command}' around now. Want me to do it?")

    def toggle_wake_word(self, enabled: bool) -> None:
        self.assistant.listener.enable_wake_word(enabled)
        self.assistant.config.wake_word_enabled = enabled
        self.assistant.config.wake_word = self.wake_text.text().strip() or "hey assistant"
        self.assistant.config.save()
        self.add_chat_message("System", f"Wake word {'enabled' if enabled else 'disabled'}.")

    def refresh_playlist(self) -> None:
        self.playlist.clear()
        for track in self.executor.music.tracks():
            self.playlist.addItem(track)

    def play_selected_track(self, *_: Any) -> None:
        self.executor.music.play(self.playlist.currentRow())
        self.refresh_music_status()

    def play_music(self) -> None:
        self.executor.music.play()
        self.refresh_music_status()

    def pause_music(self) -> None:
        self.executor.music.pause()
        self.refresh_music_status()

    def stop_music(self) -> None:
        self.executor.music.stop()
        self.refresh_music_status()

    def play_next(self) -> None:
        self.executor.music.next()
        self.refresh_music_status()

    def play_previous(self) -> None:
        self.executor.music.previous()
        self.refresh_music_status()

    def skip_music(self, seconds: int) -> None:
        self.executor.music.skip(seconds)
        self.refresh_music_status()

    def seek_music_ratio(self, ratio: float) -> None:
        status = self.executor.music.status()
        if status["duration"] > 0:
            self.executor.music.seek(status["duration"] * ratio)
            self.refresh_music_status()

    def refresh_music_status(self) -> None:
        status = self.executor.music.status()
        duration = float(status["duration"] or 0)
        position = min(float(status["position"] or 0), duration) if duration else 0
        progress = position / duration if duration else 0
        self.cover_progress.set_progress(progress)
        self.time_label.setText(f"{format_time(position)} / {format_time(duration)}")
        if status["track"]:
            state = "playing" if status["is_playing"] else "paused" if status["is_paused"] else "stopped"
            self.now_playing.setText(f"{status['track']} ({state})")
            if status["current_index"] >= 0 and not self.playlist.hasFocus():
                self.playlist.setCurrentRow(status["current_index"])
            if status["path"] != self._last_cover_path:
                self._last_cover_path = status["path"]
                self.cover_progress.set_cover(self._cover_for_track(status["path"]))
        else:
            self.now_playing.setText("No track loaded")
            self.cover_progress.set_cover(None)

    def _cover_for_track(self, path: str) -> QPixmap | None:
        try:
            from mutagen import File

            audio = File(path)
            if not audio or not audio.tags:
                if hasattr(audio, "pictures") and audio.pictures:
                    pixmap = QPixmap()
                    pixmap.loadFromData(audio.pictures[0].data)
                    return pixmap
                return None
            if hasattr(audio, "pictures") and audio.pictures:
                pixmap = QPixmap()
                pixmap.loadFromData(audio.pictures[0].data)
                return pixmap
            for key, value in audio.tags.items():
                if key.startswith("APIC"):
                    pixmap = QPixmap()
                    pixmap.loadFromData(value.data)
                    return pixmap
        except Exception:
            return None
        return None

    def refresh_news(self) -> None:
        import threading

        def worker() -> None:
            try:
                from dataclasses import asdict
                from news import NewsAggregator

                items = [asdict(item) for item in NewsAggregator().get_latest_news(8)]
                self.news_loaded.emit(items)
            except Exception as exc:
                assistant_logger.log_error("News refresh failed", "news", exc)

        threading.Thread(target=worker, daemon=True).start()

    def render_news(self, items: list[dict[str, Any]]) -> None:
        self._news_items = items
        while self.news_layout.count():
            item = self.news_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        for item in items:
            card = QFrame()
            card.setObjectName("newsCard")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(14, 12, 14, 12)
            source = QLabel(f"{item.get('source', '')}  {item.get('published', '')[:10]}")
            source.setObjectName("newsMeta")
            source.setAlignment(Qt.AlignmentFlag.AlignRight)
            title = QLabel(item.get("title", "").strip())
            title.setObjectName("newsTitle")
            title.setWordWrap(True)
            title.setAlignment(Qt.AlignmentFlag.AlignRight)
            summary = QLabel(self._plain_summary(item.get("summary", ""))[:220])
            summary.setObjectName("newsSummary")
            summary.setWordWrap(True)
            summary.setAlignment(Qt.AlignmentFlag.AlignRight)
            card_layout.addWidget(source)
            card_layout.addWidget(title)
            card_layout.addWidget(summary)
            card.setToolTip(item.get("link", ""))
            card.mousePressEvent = lambda event, url=item.get("link", ""): self.open_news_item(url)
            self.news_layout.addWidget(card)
        self.news_layout.addStretch()

    def _plain_summary(self, text: str) -> str:
        import re

        return re.sub(r"<[^>]+>", "", text or "").replace("&nbsp;", " ").strip()

    def open_news_item(self, url: str) -> None:
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def show_tracking_panel(self) -> None:
        self.animate_show()
        self.tabs.setCurrentWidget(self.activity_scroll.parentWidget())
        self.refresh_tracking()

    def refresh_tracking(self) -> None:
        while self.activity_layout.count():
            item = self.activity_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        total = max(1.0, self.assistant.activity_tracker.total_seconds())
        self.activity_total.setText(f"Total active time today: {format_duration_words(total)}")
        summary = self.assistant.activity_tracker.summary()[:12]
        if not summary:
            empty = QLabel("No activity tracked yet.")
            empty.setObjectName("activityEmpty")
            self.activity_layout.addWidget(empty)
            self.activity_layout.addStretch()
            return
        for name, seconds in summary:
            card = QFrame()
            card.setObjectName("activityCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            top = QHBoxLayout()
            title = QLabel(name)
            title.setObjectName("activityApp")
            duration = QLabel(format_duration_words(seconds))
            duration.setObjectName("activityTime")
            top.addWidget(title)
            top.addStretch()
            top.addWidget(duration)
            card_layout.addLayout(top)
            bar = QFrame()
            bar.setObjectName("activityBar")
            bar_layout = QHBoxLayout(bar)
            bar_layout.setContentsMargins(0, 0, 0, 0)
            fill = QFrame()
            fill.setObjectName("activityBarFill")
            empty = QFrame()
            empty.setObjectName("activityBarEmpty")
            percent = max(1, int((seconds / total) * 100))
            bar_layout.addWidget(fill, percent)
            bar_layout.addWidget(empty, max(1, 100 - percent))
            card_layout.addWidget(bar)
            self.activity_layout.addWidget(card)
        self.activity_layout.addStretch()

    def check_guardian(self) -> None:
        battery = psutil.sensors_battery()
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory().percent
        if battery and not battery.power_plugged and battery.percent <= 25 and (cpu >= 65 or ram >= 80):
            self.add_chat_message("Guardian", "Battery is low while the system is under load. Plug in soon.")
            if not getattr(self.assistant.config, "silent_mode", False):
                self.assistant.tts.speak("Battery is low. Please plug in soon.", "en")

    def refresh_stats(self) -> None:
        stats = self.db.get_command_stats()
        logs = assistant_logger.get_log_stats()
        lines = ["Command telemetry", ""]
        if not stats:
            lines.append("No command stats yet.")
        for command_type, data in stats.items():
            rate = (data["success_count"] / data["count"]) * 100 if data["count"] else 0
            lines.append(f"{command_type}: {data['count']} runs | avg {data['avg_time']:.3f}s | success {rate:.0f}%")
        lines.extend(["", "Logs"])
        for name, data in logs.items():
            lines.append(f"{name}: {data['lines']} lines, {data['size_kb']} KB")
        self.stats_text.setText("\n".join(lines))

    def clear_stats(self) -> None:
        if QMessageBox.question(self, "Confirm", "Clear command stats?") == QMessageBox.StandardButton.Yes:
            self.db.clear_command_stats()
            self.refresh_stats()

    def close_app(self) -> None:
        self.app_exit_requested.emit()

    def closeEvent(self, event: Any) -> None:
        event.ignore()
        self.animate_hide()


class SystemTrayIcon(QSystemTrayIcon):
    def __init__(self, main_window: MainWindow, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.main_window = main_window
        pixmap = QPixmap(64, 64)
        pixmap.fill(QColor("#20d6c7"))
        self.setIcon(QIcon(pixmap))
        self.setToolTip("Astra Voice Console")
        menu = QMenu()
        show_action = QAction("Show / hide", self)
        show_action.triggered.connect(self.toggle_window)
        menu.addAction(show_action)
        listen_action = QAction("Listen", self)
        listen_action.triggered.connect(self.main_window.voice_requested.emit)
        menu.addAction(listen_action)
        menu.addSeparator()
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.main_window.close_app)
        menu.addAction(exit_action)
        self.setContextMenu(menu)
        self.activated.connect(self._activated)

    def toggle_window(self) -> None:
        if self.main_window.geometry().x() < self.main_window._hidden_geometry.x() - 2:
            self.main_window.animate_hide()
        else:
            self.main_window.animate_show()

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggle_window()
