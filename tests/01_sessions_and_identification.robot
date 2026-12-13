*** Settings ***
Documentation     EOL check: ECU identification and diagnostic session handling.
Resource          ../resources/common.resource
Suite Setup       Open Diagnostic Connection
Suite Teardown    Close Diagnostic Connection
Test Setup        Reset ECU To Default State
Test Teardown     Clear All DTCs
Test Tags         smoke

*** Test Cases ***
ECU Starts In Default Session
    ${session}=    Read DID    F186
    Should Be Equal As Integers    ${session}[0]    1

Switch To Extended Session
    Change Diagnostic Session    03
    ${session}=    Read DID    F186
    Should Be Equal As Integers    ${session}[0]    3

Software Version Matches Release
    ${version}=    Read DID    F195
    Lists Should Be Equal    ${version}    ${EXPECTED_SW_VERSION}

Unsupported DID Is Rejected
    [Tags]    negative
    Send Diagnostic Request    22 12 34
    Response Should Be Negative With NRC    22    31

Unsupported Service Is Rejected
    [Tags]    negative
    Send Diagnostic Request    85 02
    Response Should Be Negative With NRC    85    11

Tester Present Gets Response
    Send Diagnostic Request    3E 00
    Response Should Be Positive    3E
