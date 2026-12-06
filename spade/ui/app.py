# Main application interface for SPADE.
# Manages the GUI layout, printer controls, live camera moniroting, automatic failure response, and screen recording

import tkinter as tk
from pathlib import Path
from spade.ui.status_panel import StatusPanel
from spade.ui.setup_view import SetupView
from spade.ui.recorder import WindowRecorder
from spade.monitoring.api import Monitor
from concurrent.futures import ThreadPoolExecutor 

class SPADEApp(tk.Tk):
    def __init__(self, printer, monitor: Monitor):
        super().__init__()
        self.printer_executor = ThreadPoolExecutor(max_workers=1)
        self.printer_future = None
        self.printer_printing = False
        self.pause_future = None
        self.failure_active = False
        self.failure_paused_confirmed = False
        self.tk.call('tk', 'scaling', 1.5)
        self.printer = printer
        self.monitor = monitor
        self.printer_connected = False
        self.camera_connected = False
        self.failure_pause_sent = False
        self.recorder = None
        self.recordings_folder = Path.home() / "Documents" / "SPADE_UI_Recordings"
        self.title("SPADE Application")
        self.geometry("2363x1350")
        self.resizable(True,True)
        self.configure(bg="#F3F4F6")
        self.create_header()
        self.create_layout()
        self.show_setup()
        self.protocol("WM_DELETE_WINDOW", self.close_application)
        self.after(800, self.start_recording)
        self.after(0, self.update_printer_status)
        self.after(0, self.update_camera_status)
        self.after(16, self.update_live_camera_preview)
        
    def create_header(self):
        header = tk.Frame(self, bg="#1D405F", height=60)
        header.pack(fill="x")
        header.pack_propagate(False)

        title = tk.Label(header, text="3D Printing Failure Detection", bg="#1D405F", fg="white", font=("Arial", 16, "bold"))
        title.pack(side="left", padx=20, pady=12)

    def create_layout(self):
        body = tk.Frame(self, bg="#FFFFFF")
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=18, uniform="panels")
        body.grid_columnconfigure(1, weight=40, uniform="panels")
        body.grid_columnconfigure(2, weight=42, uniform="panels")
        body.grid_rowconfigure(0, weight=1)

        self.sidebar = tk.Frame(body, bg="#F0F2F5", width=160, highlightbackground="#D1D5DB", highlightthickness=1)
        self.sidebar.grid(row=0, column=0, sticky="nsew")

        self.sidebar_setup_button = tk.Button(self.sidebar, text="Setup", font=("Arial", 14, "bold"), command=self.show_setup)
        self.sidebar_setup_button.pack(pady=10, padx=10, fill="x")
        self.sidebar_monitor_button = tk.Button(self.sidebar, text="Monitor", font=("Arial", 14, "bold"))
        self.sidebar_monitor_button.pack(pady=10, padx=10, fill="x")
        self.sidebar_event_history_button = tk.Button(self.sidebar, text="Event History", font=("Arial", 14, "bold"))
        self.sidebar_event_history_button.pack(pady=10, padx=10, fill="x")
        self.sidebar_help_button = tk.Button(self.sidebar, text="Help", font=("Arial", 14, "bold")) 
        self.sidebar_help_button.pack(pady=10, padx=10, fill="x")

        self.home_printer_button = tk.Button(self.sidebar, text="Home Printer", font=("Arial", 14, "bold"), command=self.printer.home_printer)
        self.home_printer_button.pack(pady=10, padx=10, fill="x")

        self.pause_print_button = tk.Button(self.sidebar, text="Pause Print", font=("Arial", 14, "bold"), command=self.printer.pause_print)
        self.pause_print_button.pack(pady=10, padx=10, fill="x")

        self.beep_button = tk.Button(self.sidebar, text="Test Beeper", font=("Arial", 14, "bold"), command=self.printer.beep)
        self.beep_button.pack(pady=10, padx=10, fill="x")

        self.resume_print_button = tk.Button(self.sidebar, text="Resume Print", font=("Arial", 14, "bold"), command=self.printer.resume_print)
        self.resume_print_button.pack(pady=10, padx=10, fill="x")

        self.stop_print_button = tk.Button(self.sidebar, text="Stop Print", font=("Arial", 14, "bold"), bg="#DC2626", fg="white", command=self.printer.stop_print)
        self.stop_print_button.pack(pady=10, padx=10, fill="x")

        self.main_content = tk.Frame(body, bg="#FFFFFF", highlightbackground="#D1D5DB", highlightthickness=1)
        self.main_content.grid(row=0, column=1, sticky="nsew")

        self.status_panel = StatusPanel(body)
        self.status_panel.grid(row=0, column=2, sticky="nsew")

    def clear_main_content_frame(self):
        for widget in self.main_content.winfo_children():
            widget.destroy()

    def show_setup(self):
        self.clear_main_content_frame()
        self.setup_view = SetupView(self.main_content)
        self.setup_view.pack(fill="both", expand=True)
        self.setup_view.update_printer_status(self.printer_connected)
        self.setup_view.update_camera_status(self.camera_connected)
        self.setup_view.update_connection_warning(self.printer_connected, self.camera_connected)

    # Retrieves printer info and updates the GUI. Also clears the failure state after resuming a print
    def update_printer_status(self):
        if self.printer_future is not None and self.printer_future.done():
            try:
                status = self.printer_future.result()
                #print(f"Printer state: {status.state}")
                self.printer_connected = status.connected
                self.printer_printing = status.connected and status.state.lower() == "printing"
                if self.failure_active and status.connected:
                    if status.state.lower() == "paused":
                        self.failure_paused_confirmed = True
                    elif self.failure_paused_confirmed and status.state.lower() in ("printing", "cancelled", "standby", "busy"):
                        self.failure_active = False
                        self.failure_paused_confirmed = False
                self.status_panel.update_printer_status(self.printer_connected, status.state)
            except Exception as error:
                self.printer_connected = False
                self.printer_printing = False
                self.status_panel.update_printer_status(False)
                print(f"SPADE: Printer status unavailable: {error}")
            self.printer_future = None

        if self.printer_future is None:
            self.printer_future = self.printer_executor.submit(self.printer.get_status)

        if hasattr(self, "setup_view") and self.setup_view.winfo_exists():
            self.setup_view.update_printer_status(self.printer_connected)
            self.setup_view.update_connection_warning(self.printer_connected, self.camera_connected)

        self.after(3000, self.update_printer_status)

    # Monitors the camera connection and updates the connection variables
    def update_camera_status(self):
        if not self.monitor.connected:
            self.monitor.connect()
        self.status_panel.update_camera_status(self.camera_connected)
        if hasattr(self, "setup_view") and self.setup_view.winfo_exists():
            self.setup_view.update_camera_status(self.camera_connected)
            self.setup_view.update_connection_warning(self.printer_connected, self.camera_connected)
        self.after(250, self.update_camera_status)

    # Updates the live camera feed and processes completed model predictions. When a failure is detected, sends a pause request to the machine
    def update_live_camera_preview(self):
        if self.pause_future is not None and self.pause_future.done():
            try:
                self.pause_future.result()
                print("SPADE: Pause request completed.")
            except Exception as error:
                print(f"SPADE: Failed to pause print: {error}")
            self.pause_future = None
        preview = self.monitor.read_preview()
        self.status_panel.update_camera_preview(preview)
        self.camera_connected = preview.frame is not None
        if self.monitor.fresh_analysis and preview.analysis is not None:
            spaghetti_detected = any("spaghetti" in detection.label.lower() for detection in preview.analysis.detections)
            if spaghetti_detected:
                if not self.failure_active and not self.failure_pause_sent and self.printer_connected and self.pause_future is None:
                    self.failure_pause_sent = True
                    self.pause_future = self.printer_executor.submit(self.printer.pause_print)
                    self.failure_active = True
                    print("SPADE: Spaghetti failure detected - pause queued.")
            else:
                self.failure_pause_sent = False

        if self.failure_active:
            self.status_panel.system_monitoring_status.config(
                text="● Spaghetti Failure Detected",
                fg="#DC2626")
        elif preview.error:
            self.status_panel.system_monitoring_status.config(
                text="● Analysis Unavailable",
                fg="#B7791F")
        else:
            active = self.printer_connected and self.camera.connected
            self.status_panel.system_monitoring_status.config(
                text="● Active" if active else "● Not Active",
                fg="#16803C" if active else "#B7791F")

        self.after(16, self.update_live_camera_preview)

    def get_window_region(self):
        return {
            "left": 0,
            "top": 0,
            "width": self.winfo_screenwidth(),
            "height": self.winfo_screenheight(),
        }

    # Starts recording the application as a whole
    def start_recording(self):
        try:
            self.recorder = WindowRecorder(self.recordings_folder, fps=30)
            self.recorder.start(self.get_window_region())
            print(f"UI recording started: {self.recorder.output_path}")
        except Exception as error:
            print(f"UI recording failed to start: {error}")

    # Saves the recording. shuts down background workers, and closes the app
    def close_application(self):
        try:
            if self.recorder is not None:
                self.recorder.stop()
                print(f"UI recording saved: {self.recorder.output_path}")
        except Exception as error:
            print(f"Error while stopping recorder: {error}")

        try:
            self.monitor.shutdown()
        except Exception:
            pass
        self.printer_executor.shutdown(wait=False, cancel_futures=True)
        self.destroy()
