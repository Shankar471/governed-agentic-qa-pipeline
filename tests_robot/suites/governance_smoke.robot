*** Settings ***
Resource    ../resources/common.resource

*** Test Cases ***
Governance Mutation Audit Passes On Playwright Suite
    [Tags]    governance    smoke
    Run Mutation Audit    tests_playwright
