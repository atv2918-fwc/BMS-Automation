*** Settings ***
Documentation     Pure web test with SeleniumLibrary against an application that already exists:
...               the BMS dashboard in webapp/bms_dashboard.py.
...
...               Start the dashboard first (in another terminal):
...                   python3 webapp/bms_dashboard.py
...               This suite does not talk to the ECU itself. Like a real UI tester, it only uses
...               the page: type a temperature, click a button, check what the page shows.
Library           SeleniumLibrary
Suite Setup       Dashboard Should Be Running
Test Setup        Open Dashboard And Reset ECU
Test Teardown     Close All Browsers
Test Tags         ui    web

*** Variables ***
${DASHBOARD_URL}    http://127.0.0.1:8765
${BROWSER}          headlesschrome
${WAIT}             5s

*** Test Cases ***
Dashboard Loads With Normal Values
    Element Text Should Be    id:temp      25
    Element Text Should Be    id:status    OK
    Element Text Should Be    id:dtcs      None

Over Temperature Raises Alarm
    Set Temperature On Dashboard    65
    Wait Until Element Contains    id:status    ALARM    timeout=${WAIT}
    Element Text Should Be    id:temp    65
    Element Text Should Be    id:dtcs    9A1B17

Alarm Cannot Be Cleared While Fault Is Active
    Set Temperature On Dashboard    65
    Wait Until Element Contains    id:status    ALARM    timeout=${WAIT}
    Click Button    id:clear-dtc-btn
    Sleep    1s    reason=give the dashboard a refresh cycle to show any change
    Element Text Should Be    id:status    ALARM
    Element Text Should Be    id:dtcs      9A1B17

Alarm Clears After Fault Is Removed
    Set Temperature On Dashboard    65
    Wait Until Element Contains    id:status    ALARM    timeout=${WAIT}
    Set Temperature On Dashboard    30
    Click Button    id:clear-dtc-btn
    Wait Until Element Contains    id:status    OK    timeout=${WAIT}
    Element Text Should Be    id:temp    30
    Element Text Should Be    id:dtcs    None

Out Of Range Temperature Is Rejected By The Page
    Set Temperature On Dashboard    500
    Wait Until Element Contains    id:message    must be    timeout=${WAIT}
    Element Text Should Be    id:status    OK

*** Keywords ***
Dashboard Should Be Running
    [Documentation]    Fail early with a clear message if the web application is not up.
    ${up}=    Run Keyword And Return Status
    ...    Evaluate    urllib.request.urlopen('${DASHBOARD_URL}/api/state', timeout=2).status == 200
    ...    modules=urllib.request
    IF    not ${up}
        Fail    Dashboard not reachable at ${DASHBOARD_URL}. Start it first: python3 webapp/bms_dashboard.py
    END

Open Dashboard And Reset ECU
    Open Browser    ${DASHBOARD_URL}    ${BROWSER}
    Title Should Be    BMS Dashboard
    Click Button    id:reset-btn
    Wait Until Element Contains    id:status    OK    timeout=${WAIT}

Set Temperature On Dashboard
    [Arguments]    ${temp_c}
    Input Text    id:temp-input    ${temp_c}
    Click Button    id:set-temp-btn
