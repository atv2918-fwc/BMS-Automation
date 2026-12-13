"""Simulated BMS ECU that answers UDS (ISO 14229) requests on a CAN bus.

Runs in a background thread on a python-can 'virtual' bus, so the whole
test setup works on a laptop with no hardware. Replace the bus with a real
interface (e.g. socketcan/vector) and remove the simulator to test a real ECU.
Single-frame messages only (payload <= 7 bytes) to keep the transport simple.
"""
import threading
import can

REQ_ID, RESP_ID = 0x7E0, 0x7E8
PAD = 0xAA

# NRC codes (ISO 14229-1)
NRC_SERVICE_NOT_SUPPORTED = 0x11
NRC_INCORRECT_LENGTH = 0x13
NRC_CONDITIONS_NOT_CORRECT = 0x22
NRC_REQUEST_OUT_OF_RANGE = 0x31
NRC_SECURITY_ACCESS_DENIED = 0x33
NRC_INVALID_KEY = 0x35
NRC_SERVICE_NOT_SUPPORTED_IN_SESSION = 0x7F

SECRET = 0x5A5A          # seed XOR SECRET = key  (toy algorithm)
DTC_OVER_TEMP = 0x9A1B17  # example DTC: cell over-temperature


class BmsEcuSimulator:
    def __init__(self, channel="diag", interface="virtual"):
        self.bus = can.Bus(channel=channel, interface=interface, receive_own_messages=False)
        self.session = 0x01
        self.unlocked = False
        self.seed = None
        self.cell_temp_c = 25
        self.over_temp_threshold_c = 55
        self.dtcs = {}  # dtc -> status byte
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    # ---- lifecycle -------------------------------------------------------
    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=1)
        self.bus.shutdown()

    def _run(self):
        while not self._stop.is_set():
            msg = self.bus.recv(timeout=0.05)
            if msg is None or msg.arbitration_id != REQ_ID:
                continue
            length = msg.data[0] & 0x0F
            req = bytes(msg.data[1:1 + length])
            resp = self.handle(req)
            if resp:
                data = bytes([len(resp)]) + resp
                data += bytes([PAD] * (8 - len(data)))
                self.bus.send(can.Message(arbitration_id=RESP_ID, data=data, is_extended_id=False))

    # ---- fault injection (test backdoor, not part of UDS) ---------------
    def set_cell_temperature(self, temp_c):
        self.cell_temp_c = temp_c
        if temp_c > self.over_temp_threshold_c:
            self.dtcs[DTC_OVER_TEMP] = 0x09  # testFailed + confirmedDTC

    # ---- UDS service handling -------------------------------------------
    def handle(self, req):
        if not req:
            return None
        sid = req[0]
        handlers = {
            0x10: self._session_control,
            0x11: self._ecu_reset,
            0x14: self._clear_dtc,
            0x19: self._read_dtc,
            0x22: self._read_did,
            0x27: self._security_access,
            0x2E: self._write_did,
            0x3E: self._tester_present,
        }
        handler = handlers.get(sid)
        if handler is None:
            return self._nrc(sid, NRC_SERVICE_NOT_SUPPORTED)
        return handler(req)

    @staticmethod
    def _nrc(sid, code):
        return bytes([0x7F, sid, code])

    def _session_control(self, req):
        if len(req) != 2:
            return self._nrc(0x10, NRC_INCORRECT_LENGTH)
        if req[1] not in (0x01, 0x02, 0x03):
            return self._nrc(0x10, 0x12)  # sub-function not supported
        self.session = req[1]
        self.unlocked = False  # session change re-locks the ECU
        return bytes([0x50, req[1], 0x00, 0x32, 0x01, 0xF4])  # P2=50ms, P2*=5000ms

    def _ecu_reset(self, req):
        self.session, self.unlocked = 0x01, False
        return bytes([0x51, req[1] if len(req) > 1 else 0x01])

    def _tester_present(self, req):
        return bytes([0x7E, 0x00])

    def _read_did(self, req):
        if len(req) != 3:
            return self._nrc(0x22, NRC_INCORRECT_LENGTH)
        did = (req[1] << 8) | req[2]
        values = {
            0xF186: bytes([self.session]),                  # active session
            0xF195: bytes([0x02, 0x10, 0x05]),              # SW version 2.16.5
            0x4A01: bytes([self.cell_temp_c + 40]),         # cell temp, offset -40
            0x4B10: bytes([self.over_temp_threshold_c + 40]),
        }
        if did not in values:
            return self._nrc(0x22, NRC_REQUEST_OUT_OF_RANGE)
        return bytes([0x62, req[1], req[2]]) + values[did]

    def _write_did(self, req):
        if len(req) < 4:
            return self._nrc(0x2E, NRC_INCORRECT_LENGTH)
        did = (req[1] << 8) | req[2]
        if did != 0x4B10:
            return self._nrc(0x2E, NRC_REQUEST_OUT_OF_RANGE)
        if self.session != 0x03:
            return self._nrc(0x2E, NRC_SERVICE_NOT_SUPPORTED_IN_SESSION)
        if not self.unlocked:
            return self._nrc(0x2E, NRC_SECURITY_ACCESS_DENIED)
        value_c = req[3] - 40
        if not 40 <= value_c <= 70:   # plausibility window for threshold
            return self._nrc(0x2E, NRC_REQUEST_OUT_OF_RANGE)
        self.over_temp_threshold_c = value_c
        return bytes([0x6E, req[1], req[2]])

    def _security_access(self, req):
        if len(req) < 2:
            return self._nrc(0x27, NRC_INCORRECT_LENGTH)
        if self.session != 0x03:
            return self._nrc(0x27, NRC_SERVICE_NOT_SUPPORTED_IN_SESSION)
        if req[1] == 0x01:  # request seed
            self.seed = 0x1234 if not self.unlocked else 0x0000
            return bytes([0x67, 0x01, self.seed >> 8, self.seed & 0xFF])
        if req[1] == 0x02:  # send key
            if self.seed is None or len(req) != 4:
                return self._nrc(0x27, NRC_CONDITIONS_NOT_CORRECT)
            key = (req[2] << 8) | req[3]
            if key != (self.seed ^ SECRET):
                return self._nrc(0x27, NRC_INVALID_KEY)
            self.unlocked = True
            return bytes([0x67, 0x02])
        return self._nrc(0x27, 0x12)

    def _read_dtc(self, req):
        # Only sub-function 0x02 (reportDTCByStatusMask); one DTC fits a single frame
        if len(req) != 3 or req[1] != 0x02:
            return self._nrc(0x19, NRC_REQUEST_OUT_OF_RANGE)
        mask = req[2]
        resp = bytes([0x59, 0x02, 0xFF])
        for dtc, status in self.dtcs.items():
            if status & mask:
                resp += dtc.to_bytes(3, "big") + bytes([status])
                break  # single-frame limit
        return resp

    def _clear_dtc(self, req):
        if len(req) != 4:
            return self._nrc(0x14, NRC_INCORRECT_LENGTH)
        self.dtcs.clear()
        if self.cell_temp_c > self.over_temp_threshold_c:   # fault still present
            self.dtcs[DTC_OVER_TEMP] = 0x09
        return bytes([0x54])
