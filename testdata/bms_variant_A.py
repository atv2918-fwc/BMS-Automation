# Test data per ECU variant / requirement spec. Swap this file to run the
# same suites against another variant:  robot -V testdata/bms_variant_B.py tests
EXPECTED_SW_VERSION = [0x02, 0x10, 0x05]
TEMP_OFFSET = 40
CELL_TEMP_MIN_C = -20
CELL_TEMP_MAX_C = 60
DEFAULT_OVERTEMP_THRESHOLD_C = 55
NEW_OVERTEMP_THRESHOLD_C = 50
DTC_CELL_OVERTEMP = "9A1B17"
