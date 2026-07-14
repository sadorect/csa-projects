from onboarding.iam.rbac import (
    HELPDESK_ADMINISTRATOR,
    SECURITY_READER,
    USER_ADMINISTRATOR,
    resolve_role,
)


def test_department_head_gets_user_administrator_scoped_to_au():
    role = resolve_role("Head of Finance")
    assert role.role_name == USER_ADMINISTRATOR
    assert role.scope == "department_au"


def test_it_infra_role_gets_helpdesk_administrator():
    role = resolve_role("Cloud Engineer")
    assert role.role_name == HELPDESK_ADMINISTRATOR
    assert role.scope == "department_au"


def test_security_ops_role_gets_security_reader_tenant_scoped():
    role = resolve_role("SOC Analyst")
    assert role.role_name == SECURITY_READER
    assert role.scope == "tenant"


def test_general_role_gets_no_directory_role():
    assert resolve_role("Financial Analyst") is None
    assert resolve_role("HR Officer") is None


def test_no_title_ever_resolves_to_global_administrator():
    import pandas as pd

    df = pd.read_csv("data/new_hires.csv")
    for title in df["jobTitle"].unique():
        role = resolve_role(title)
        if role:
            assert "Global Administrator" not in role.role_name
