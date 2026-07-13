from onboarding.csv_ingest import IN_SCOPE_DEPARTMENTS, ingest_csv

CSV_PATH = "data/new_hires.csv"


def test_real_csv_all_rows_clean():
    result = ingest_csv(CSV_PATH)
    assert len(result.clean) == 100
    assert len(result.rejected) == 0


def test_departments_in_scope():
    result = ingest_csv(CSV_PATH)
    assert set(result.clean["department"].unique()) <= IN_SCOPE_DEPARTMENTS


def test_no_duplicate_upns():
    result = ingest_csv(CSV_PATH)
    assert result.clean["userPrincipalName"].is_unique


def test_rejects_bad_rows(tmp_path):
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text(
        "displayName,givenName,surname,userPrincipalName,department,jobTitle,managerUPN,usageLocation\n"
        "Good One,Good,One,good.one@contoso.co.za,Finance,Analyst,,ZA\n"
        ",Missing,Name,missing.name@contoso.co.za,Finance,Analyst,,ZA\n"
        "Bad Email,Bad,Email,not-an-email,Finance,Analyst,,ZA\n"
        "Wrong Dept,Wrong,Dept,wrong.dept@contoso.co.za,Marketing,Analyst,,ZA\n"
        "Dup One,Dup,One,good.one@contoso.co.za,Finance,Analyst,,ZA\n"
    )
    result = ingest_csv(str(bad_csv))
    assert len(result.clean) == 1
    assert len(result.rejected) == 4
