*** Settings ***
Documentation     Commissioning of BMS over-temperature threshold (protected DID 0x4B10).
Resource          ../resources/common.resource
Suite Setup       Open Diagnostic Connection
Suite Teardown    Close Diagnostic Connection
Test Setup        Reset ECU To Default State
Test Teardown     Clear All DTCs
Test Tags         regression    security

*** Test Cases ***
Cell Temperature Is Plausible At Ambient
    [Tags]    smoke
    Cell Temperature Should Be Plausible

Default Threshold Matches Specification
    Over Temperature Threshold Should Be    ${DEFAULT_OVERTEMP_THRESHOLD_C}

Write Threshold Without Security Access Is Denied
    [Tags]    negative
    Change Diagnostic Session    03
    ${value}=    Evaluate    f"{${NEW_OVERTEMP_THRESHOLD_C} + ${TEMP_OFFSET}:02X}"
    Write DID    4B10    ${value}
    Response Should Be Negative With NRC    2E    33

Write Threshold In Default Session Is Denied
    [Tags]    negative
    Write DID    4B10    5A
    Response Should Be Negative With NRC    2E    7F

Write Threshold Out Of Range Is Rejected
    [Tags]    negative    boundary
    Enter Extended Session And Unlock
    Write DID    4B10    78    # 120 - 40 = 80 °C, above allowed 70 °C
    Response Should Be Negative With NRC    2E    31

Write Threshold After Unlock Succeeds And Persists
    Enter Extended Session And Unlock
    ${value}=    Evaluate    f"{${NEW_OVERTEMP_THRESHOLD_C} + ${TEMP_OFFSET}:02X}"
    Write DID    4B10    ${value}
    Response Should Be Positive    2E
    Over Temperature Threshold Should Be    ${NEW_OVERTEMP_THRESHOLD_C}

Wrong Security Key Is Rejected
    [Tags]    negative
    Change Diagnostic Session    03
    Send Diagnostic Request    27 01
    Send Diagnostic Request    27 02 00 00
    Response Should Be Negative With NRC    27    35
