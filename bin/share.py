"""Splits a common current limit between the chargers. Whole amperes, because a charger takes nothing else.

It is not known which phase a charger is connected to, so all of them count as if they were on the same one.
"""
MIN_A = 6                       # least current a car can charge with


def fill(budget, wishes):
    """{id: A}: everybody gets MIN_A, the rest goes to whoever has least, up to the wish"""
    out = {k: MIN_A for k in wishes}
    budget -= MIN_A * len(out)
    while budget > 0:
        low = [k for k in sorted(out) if out[k] < wishes[k]]
        if not low:
            break
        out[min(low, key=lambda k: out[k])] += 1
        budget -= 1
    return out


def share(total, charging, idle, fixed):
    """charging, idle: {id: wish}; fixed: {id: A} of the chargers that cannot be reached and may still be using it.
    What is not needed for charging is set for the idle ones, at least MIN_A: so nobody starts with too much"""
    others = len(charging) + len(idle)
    rest = total - min(sum(fixed.values()), max(0, total - MIN_A * others))
    now = fill(rest, charging)
    now.update(fill(rest - sum(now.values()), idle))
    return now
