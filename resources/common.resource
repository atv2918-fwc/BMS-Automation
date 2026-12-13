*** Settings ***
Documentation     Shared setup, teardown and business-level keywords.
Library           ../libraries/UdsKeywords.py
Library           Collections

*** Variables ***
${INTERFACE}        virtual
${CHANNEL}          diag
${USE_SIMULATOR}    True

*** Keywords ***
Open Diagnostic Connection
    Connect To ECU    ${INTERFACE}    ${CHANNEL}    ${USE_SIMULATOR}

Close Diagnostic Connection
    Disconnect From ECU

Reset ECU To Default State
    Send Diagnostic Request    11 01
    Response Should Be Positive    11

Enter Extended Session And Unlock
    Change Diagnostic Session    03
    Unlock Security Access

Cell Temperature Should Be Plausible
    ${raw}=    Read DID    4A01
    ${temp_c}=    Evaluate    ${raw}[0] - ${TEMP_OFFSET}
    Log    Cell temperature: ${temp_c} °C
    Should Be True    ${CELL_TEMP_MIN_C} <= ${temp_c} <= ${CELL_TEMP_MAX_C}
    ...    msg=Cell temperature ${temp_c} °C outside plausible range

Over Temperature Threshold Should Be
    [Arguments]    ${expected_c}
    ${raw}=    Read DID    4B10
    ${actual_c}=    Evaluate    ${raw}[0] - ${TEMP_OFFSET}
    Should Be Equal As Integers    ${actual_c}    ${expected_c}
