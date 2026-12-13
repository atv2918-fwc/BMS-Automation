"""Robot Framework keyword library: UDS diagnostics over CAN (python-can).

Low-level byte handling lives here in Python; the .robot test cases stay
readable for anyone reviewing them (test specs read like the requirement).
"""
import sys
import os
import can
from robot.api import logger
from robot.api.deco import keyword, library

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sim.ecu_simulator import BmsEcuSimulator, REQ_ID, RESP_ID, SECRET  # noqa: E402


@library(scope="SUITE")
class UdsKeywords:
    def __init__(self):
        self.bus = None
        self.sim = None
        self.last_response = b""

    # ---------------- setup / teardown ----------------
    @keyword("Connect To ECU")
    def connect_to_ecu(self, interface="virtual", channel="diag", use_simulator=True):
        if str(use_simulator).lower() in ("true", "1", "yes"):
            self.sim = BmsEcuSimulator(channel=channel, interface=interface)
            self.sim.start()
        self.bus = can.Bus(channel=channel, interface=interface)
        logger.info(f"Connected on {interface}:{channel} (simulator={self.sim is not None})")

    @keyword("Disconnect From ECU")
    def disconnect_from_ecu(self):
        if self.bus:
            self.bus.shutdown()
        if self.sim:
            self.sim.stop()

    # ---------------- raw request / response ----------------
    @keyword("Send Diagnostic Request")
    def send_request(self, hex_request, timeout=1.0):
        """Send e.g. ``22 F1 95`` and return the response bytes as a hex string."""
        payload = bytes.fromhex(hex_request.replace(" ", ""))
        if len(payload) > 7:
            raise AssertionError("Only single-frame requests (<= 7 bytes) are supported")
        data = bytes([len(payload)]) + payload
        data += bytes([0xAA] * (8 - len(data)))
        self.bus.send(can.Message(arbitration_id=REQ_ID, data=data, is_extended_id=False))
        logger.info(f"TX 0x{REQ_ID:03X}: {payload.hex(' ').upper()}")
        deadline_msg = None
        while True:
            msg = self.bus.recv(timeout=float(timeout))
            if msg is None:
                raise AssertionError(f"No response to {hex_request} within {timeout}s")
            if msg.arbitration_id == RESP_ID:
                deadline_msg = msg
                break
        length = deadline_msg.data[0] & 0x0F
        self.last_response = bytes(deadline_msg.data[1:1 + length])
        logger.info(f"RX 0x{RESP_ID:03X}: {self.last_response.hex(' ').upper()}")
        return self.last_response.hex(" ").upper()

    @keyword("Response Should Be Positive")
    def response_should_be_positive(self, request_sid):
        sid = int(str(request_sid), 16)
        if not self.last_response or self.last_response[0] != sid + 0x40:
            raise AssertionError(
                f"Expected positive response 0x{sid + 0x40:02X}, got {self.last_response.hex(' ').upper()}")

    @keyword("Response Should Be Negative With NRC")
    def response_should_be_nrc(self, request_sid, nrc):
        expected = bytes([0x7F, int(str(request_sid), 16), int(str(nrc), 16)])
        if self.last_response != expected:
            raise AssertionError(
                f"Expected NRC {expected.hex(' ').upper()}, got {self.last_response.hex(' ').upper()}")

    # ---------------- higher-level keywords ----------------
    @keyword("Change Diagnostic Session")
    def change_session(self, session):
        self.send_request(f"10 {session}")
        self.response_should_be_positive("10")

    @keyword("Read DID")
    def read_did(self, did):
        """Read a DID (e.g. ``F195``) and return its data bytes as a list of ints."""
        did = did.replace(" ", "")
        self.send_request(f"22 {did[:2]} {did[2:]}")
        self.response_should_be_positive("22")
        return list(self.last_response[3:])

    @keyword("Write DID")
    def write_did(self, did, hex_value):
        did = did.replace(" ", "")
        return self.send_request(f"2E {did[:2]} {did[2:]} {hex_value}")

    @keyword("Unlock Security Access")
    def unlock_security_access(self):
        self.send_request("27 01")
        self.response_should_be_positive("27")
        seed = (self.last_response[2] << 8) | self.last_response[3]
        key = seed ^ SECRET
        self.send_request(f"27 02 {key >> 8:02X} {key & 0xFF:02X}")
        self.response_should_be_positive("27")

    @keyword("Read Confirmed DTCs")
    def read_confirmed_dtcs(self):
        self.send_request("19 02 08")
        self.response_should_be_positive("19")
        records = self.last_response[3:]
        return [records[i:i + 3].hex().upper() for i in range(0, len(records), 4)]

    @keyword("Clear All DTCs")
    def clear_all_dtcs(self):
        self.send_request("14 FF FF FF")
        self.response_should_be_positive("14")

    # ---------------- simulator-only (fault injection) ----------------
    @keyword("Simulate Cell Temperature")
    def simulate_cell_temperature(self, temp_c):
        if not self.sim:
            raise AssertionError("Fault injection only possible with the simulator")
        self.sim.set_cell_temperature(int(temp_c))
