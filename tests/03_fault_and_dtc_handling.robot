*** Settings ***
Documentation     Fault injection: over-temperature must set a DTC; DTC clears only when fault is gone.
Resource          ../resources/common.resource
Suite Setup       Open Diagnostic Connection
Suite Teardown    Close Diagnostic Connection
Test Setup        Run Keywords    Reset ECU To Default State
...               AND    Simulate Cell Temperature    25
...               AND    Clear All DTCs
Test Teardown     Clear All DTCs
Test Tags         regression    fault-injection

*** Test Cases ***
No DTC At Normal Temperature
    ${dtcs}=    Read Confirmed DTCs
    Should Be Empty    ${dtcs}

Over Temperature Sets DTC
    Simulate Cell Temperature    65
    ${dtcs}=    Read Confirmed DTCs
    List Should Contain Value    ${dtcs}    ${DTC_CELL_OVERTEMP}

DTC Cannot Be Cleared While Fault Is Active
    Simulate Cell Temperature    65
    Clear All DTCs
    ${dtcs}=    Read Confirmed DTCs
    List Should Contain Value    ${dtcs}    ${DTC_CELL_OVERTEMP}

DTC Clears After Fault Is Removed
    Simulate Cell Temperature    65
    Simulate Cell Temperature    30
    Clear All DTCs
    ${dtcs}=    Read Confirmed DTCs
    Should Be Empty    ${dtcs}
