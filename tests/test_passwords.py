from onboarding.passwords import MIN_LENGTH, generate_temp_password, meets_policy


def test_generated_password_meets_policy():
    for _ in range(50):
        pw = generate_temp_password()
        assert len(pw) >= MIN_LENGTH
        assert meets_policy(pw)


def test_rejects_short_length():
    try:
        generate_temp_password(length=8)
        assert False, "expected ValueError"
    except ValueError:
        pass
