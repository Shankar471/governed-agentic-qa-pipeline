*** Settings ***
Library    OperatingSystem
Library    Process

*** Keywords ***
Run Mutation Audit
    [Arguments]    ${target}=tests_playwright
    ${result}=    Run Process    python    governance/mutation_audit.py    --targets    ${target}
    Log    ${result.stdout}
    Should Be Equal As Integers    ${result.rc}    0    msg=${result.stderr}
