"""Small BMS web dashboard, for practising Selenium end to end.

This plays the role of "the application the organisation gives you to test".
It runs on its own (start it first), owns a simulated BMS ECU, and shows live
values that it reads from the ECU over UDS/CAN, the same way the Robot suites do.
It also has a small control panel (set temperature, clear DTCs, reset) so that a
browser test has something to type into and click.

Run:   python3 webapp/bms_dashboard.py          (then open http://127.0.0.1:8765)
Stop:  Ctrl+C

Only the Python standard library is used for the web part.
"""
import argparse
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Reuse the project's own UDS client and simulator instead of duplicating them.
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "libraries"))
from UdsKeywords import UdsKeywords  # noqa: E402

TEMP_OFFSET = 40
LOCK = threading.Lock()          # the UDS client handles one request at a time
uds = UdsKeywords()

PAGE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>BMS Dashboard</title>
<style>
  body { font-family: Helvetica, Arial, sans-serif; margin: 30px; max-width: 520px; }
  h1 { margin-bottom: 4px; }
  .card { border: 1px solid #ccd; border-radius: 6px; padding: 12px 16px; margin: 14px 0; }
  .row { margin: 6px 0; }
  #status { font-weight: bold; padding: 2px 10px; border-radius: 4px; color: #fff; background: #888; }
  #status.ok { background: #2e8b57; }
  #status.alarm { background: #c0392b; }
  input { width: 70px; padding: 4px; }
  button { padding: 5px 12px; margin-right: 6px; }
</style>
</head>
<body>
  <h1>BMS Dashboard</h1>
  <div>Battery Management System, live values</div>

  <div class="card">
    <div class="row">Cell temperature: <span id="temp">-</span> &deg;C</div>
    <div class="row">Over-temperature threshold: <span id="threshold">-</span> &deg;C</div>
    <div class="row">Status: <span id="status">-</span></div>
    <div class="row">Active DTC: <span id="dtcs">-</span></div>
  </div>

  <div class="card">
    <div class="row"><b>Test bench control panel</b></div>
    <div class="row">
      <label for="temp-input">Simulated cell temperature (&deg;C):</label>
      <input id="temp-input" type="number" value="25">
      <button id="set-temp-btn">Set temperature</button>
    </div>
    <div class="row">
      <button id="clear-dtc-btn">Clear DTCs</button>
      <button id="reset-btn">Reset ECU</button>
    </div>
    <div class="row" id="message"></div>
  </div>

<script>
  async function refresh() {
    try {
      const s = await (await fetch('/api/state')).json();
      document.getElementById('temp').textContent = s.temp_c;
      document.getElementById('threshold').textContent = s.threshold_c;
      const st = document.getElementById('status');
      st.textContent = s.status;
      st.className = s.status === 'OK' ? 'ok' : 'alarm';
      document.getElementById('dtcs').textContent = s.dtcs.length ? s.dtcs.join(', ') : 'None';
    } catch (e) {
      document.getElementById('message').textContent = 'Cannot reach ECU: ' + e;
    }
  }
  async function post(path, body) {
    const r = await fetch(path, {method: 'POST', body: JSON.stringify(body || {})});
    const j = await r.json();
    document.getElementById('message').textContent = j.message || j.error || '';
    refresh();
  }
  document.getElementById('set-temp-btn').onclick = () =>
    post('/api/temperature', {temp_c: parseInt(document.getElementById('temp-input').value, 10)});
  document.getElementById('clear-dtc-btn').onclick = () => post('/api/clear-dtcs');
  document.getElementById('reset-btn').onclick = () => post('/api/reset');
  refresh();
  setInterval(refresh, 500);
</script>
</body>
</html>
"""


def read_state():
    with LOCK:
        temp_c = uds.read_did("4A01")[0] - TEMP_OFFSET
        threshold_c = uds.read_did("4B10")[0] - TEMP_OFFSET
        dtcs = uds.read_confirmed_dtcs()
    return {"temp_c": temp_c, "threshold_c": threshold_c,
            "status": "ALARM" if dtcs else "OK", "dtcs": dtcs}


def set_temperature(temp_c):
    with LOCK:
        uds.simulate_cell_temperature(temp_c)


def clear_dtcs():
    with LOCK:
        uds.clear_all_dtcs()


def reset_ecu():
    with LOCK:
        uds.send_request("11 01")
        uds.simulate_cell_temperature(25)
        uds.clear_all_dtcs()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):    # keep the terminal quiet
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._send(200, json.dumps(read_state()))
            else:
                self._send(404, json.dumps({"error": "not found"}))
        except Exception as exc:     # report ECU problems to the page
            self._send(500, json.dumps({"error": str(exc)}))

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/temperature":
                temp_c = int(payload["temp_c"])
                if not -40 <= temp_c <= 200:
                    self._send(400, json.dumps({"error": "Temperature must be -40 to 200"}))
                    return
                set_temperature(temp_c)
                self._send(200, json.dumps({"message": f"Temperature set to {temp_c}"}))
            elif self.path == "/api/clear-dtcs":
                clear_dtcs()
                self._send(200, json.dumps({"message": "Clear DTC request sent"}))
            elif self.path == "/api/reset":
                reset_ecu()
                self._send(200, json.dumps({"message": "ECU reset"}))
            else:
                self._send(404, json.dumps({"error": "not found"}))
        except Exception as exc:
            self._send(500, json.dumps({"error": str(exc)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    # Own simulated ECU on its own virtual CAN channel, queried over UDS like the Robot suites do.
    uds.connect_to_ecu("virtual", "webapp", True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"BMS dashboard running on http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        uds.disconnect_from_ecu()


if __name__ == "__main__":
    main()
