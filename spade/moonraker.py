import urllib.request
import json
from spade.mock_printer import PrinterStatus

class Moonraker:
    def __init__(self, base_url="http://127.0.0.1:7125"):
        self.base_url = base_url

    def connect(self):
        try:
            url = f"{self.base_url}/printer/info"
            with urllib.request.urlopen(url, timeout=5) as response:
                data = json.load(response)
            return data["result"]["state"] == "ready"
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def is_connected(self):
        try:
            url = f"{self.base_url}/server/info"
            with urllib.request.urlopen(url, timeout=5) as response:
                data = json.load(response)
            return "result" in data
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def get_status(self):
        url = f"{self.base_url}/printer/objects/query?print_stats&extruder&heater_bed&virtual_sdcard&pause_resume"
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                data = json.load(response)
            status = data["result"]["status"]

            printer_state = status["print_stats"]["state"]
            print_duration = status["print_stats"]["print_duration"]
            if status["pause_resume"]["is_paused"]:
                printer_state = "paused"
            elif printer_state == "printing" and print_duration == 0:
                printer_state = "busy"
            nozzle_temp = status["extruder"]["temperature"]
            bed_temp = status["heater_bed"]["temperature"]
            progress = status["virtual_sdcard"]["progress"]

            return PrinterStatus(
                connected=True,
                state=printer_state.capitalize(),
                progress=progress,
                nozzle_temperature=nozzle_temp,
                bed_temperature=bed_temp)

        except (OSError, ValueError, KeyError, TypeError):
            return PrinterStatus(
                connected=False,
                state="Offline",
                nozzle_temperature=0.0,
                bed_temperature=0.0,
                progress=0.0)

    def home_printer(self):
        request = urllib.request.Request(
            f"{self.base_url}/printer/gcode/script",
            data=json.dumps({"script": "G28"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            print(response.read().decode())

    def pause_print(self):
        request = urllib.request.Request(
            f"{self.base_url}/printer/print/pause",
            method="POST"
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            print(response.read().decode())

    def beep(self):
        request = urllib.request.Request(
            f"{self.base_url}/printer/gcode/script",
            data=json.dumps({"script": "M300 S1000 P500"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            print(response.read().decode())

    def resume_print(self):
        request = urllib.request.Request(
            f"{self.base_url}/printer/print/resume",
            method="POST"
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            print(response.read().decode())

    def stop_print(self):
        request = urllib.request.Request(
            f"{self.base_url}/printer/print/cancel",
            method="POST"
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            print(response.read().decode())