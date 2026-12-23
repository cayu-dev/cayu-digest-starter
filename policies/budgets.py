"""The monthly budget for all digests' model calls together, checked before each one."""

from cayu.budgets import BudgetLimit, BudgetPolicy, BudgetWindow

from configuration.digest import monthly_budget


def build_budget_policy() -> BudgetPolicy | None:
    amount = monthly_budget()
    if amount is None:
        return None
    month = BudgetWindow.calendar(period="month")
    return BudgetPolicy(limits=(BudgetLimit.usd(amount, scope="app", window=month),))
