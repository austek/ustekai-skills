import pytest
from auditlib import budget
from auditlib.budget import Budget, BudgetUnit

TOKENS, USD = BudgetUnit.TOKENS, BudgetUnit.USD


@pytest.mark.parametrize(
    "text,expected",
    [
        ("2M", Budget(TOKENS, 2_000_000)),
        ("500k", Budget(TOKENS, 500_000)),
        ("1200", Budget(TOKENS, 1200)),
        ("$5", Budget(USD, 5.0)),
    ],
)
def test_parse_plain(text, expected):
    assert budget.parse_budget(text) == expected


def test_percent_uses_ceiling():
    assert budget.parse_budget("30%", 1_000_000) == Budget(TOKENS, 300_000)


def test_percent_without_ceiling_fails():
    with pytest.raises(budget.BudgetError):
        budget.parse_budget("30%")


@pytest.mark.parametrize("text", ["lots", "$abc", "", "x%"])
def test_garbage_fails(text):
    with pytest.raises(budget.BudgetError):
        budget.parse_budget(text, 1_000)


def test_detect_account():
    assert budget.detect_account({"ANTHROPIC_API_KEY": "x"}) == "enterprise"
    assert budget.detect_account({"CLAUDE_CODE_USE_BEDROCK": "1"}) == "enterprise"
    assert budget.detect_account({}) == "subscription"


def test_resolve_defaults():
    assert budget.resolve_budget("", "enterprise", {"default_usd": 3}) == Budget(USD, 3.0)
    got = budget.resolve_budget("", "subscription", {"plan_ceiling_tokens": 4_000_000})
    assert got == Budget(TOKENS, 1_000_000)


def test_resolve_explicit_wins():
    assert budget.resolve_budget("10k", "enterprise", {}) == Budget(TOKENS, 10_000)


def test_usd_budget_on_subscription_is_flagged():
    assert Budget(USD, 5.0).mismatches("subscription")
    assert not Budget(TOKENS, 5).mismatches("subscription")


def test_default_budget_without_ceiling_falls_back_to_two_million_tokens():
    assert budget.resolve_budget("", "subscription", {}) == Budget(TOKENS, 2_000_000)


def test_usd_needs_a_price_and_tokens_do_not():
    assert Budget(TOKENS, 5).unit_per_token({}) == 1.0
    assert Budget(USD, 5).unit_per_token({"usd_per_mtok": 3}) == 3 / 1_000_000
    with pytest.raises(budget.BudgetError):
        Budget(USD, 5).unit_per_token({})


@pytest.mark.parametrize("config", [
    {"default_usd": "oops"},
    {"default_usd": None},
    {"plan_ceiling_tokens": "lots"},
])
def test_non_numeric_config_is_a_budget_error(config):
    with pytest.raises(budget.BudgetError):
        budget.resolve_budget("", "enterprise", config)


def test_numeric_config_strings_are_still_accepted():
    assert budget.resolve_budget("", "enterprise", {"default_usd": "3"}) == Budget(USD, 3.0)
    assert budget.resolve_budget("50%", "subscription", {"plan_ceiling_tokens": "1000"}) == Budget(TOKENS, 500)


def test_non_numeric_usd_price_is_a_budget_error():
    with pytest.raises(budget.BudgetError):
        Budget(USD, 5).unit_per_token({"usd_per_mtok": "cheap"})


@pytest.mark.parametrize("value", [True, "inf", "nan", float("inf"), float("nan"), pytest.param(10**400, id="huge"), -100, 0])
@pytest.mark.parametrize("arg", ["", "50%", "100k"])
def test_bad_plan_ceiling_is_a_budget_error(value, arg):
    with pytest.raises(budget.BudgetError):
        budget.resolve_budget(arg, "subscription", {"plan_ceiling_tokens": value})


@pytest.mark.parametrize("value", [True, "inf", "nan", "1e400", -5, 0])
def test_bad_default_usd_is_a_budget_error(value):
    with pytest.raises(budget.BudgetError):
        budget.resolve_budget("", "enterprise", {"default_usd": value})


@pytest.mark.parametrize("value", [True, "inf", "nan", -3, 0])
def test_bad_usd_price_is_a_budget_error(value):
    with pytest.raises(budget.BudgetError):
        Budget(USD, 5).unit_per_token({"usd_per_mtok": value})


@pytest.mark.parametrize("text", ["inf%", "nan%", "$inf", "$nan", "$-5", "0", "0.5"])
def test_non_finite_or_empty_budget_text_is_a_budget_error(text):
    with pytest.raises(budget.BudgetError):
        budget.parse_budget(text, 1_000_000)


def test_percent_overflowing_the_ceiling_is_a_budget_error():
    with pytest.raises(budget.BudgetError):
        budget.parse_budget("1e308%", 1e308)


@pytest.mark.parametrize("amount", ["100", None, True, float("inf"), float("nan"), pytest.param(10**400, id="huge"), -1, 0])
def test_saved_budget_amount_must_be_a_number(amount):
    with pytest.raises(budget.BudgetError):
        Budget.from_json({"unit": "tokens", "amount": amount})
