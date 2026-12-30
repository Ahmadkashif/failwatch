"""Two checks on later data. Did the rise go on? Did an airworthiness directive follow more often
than chance would give?"""
import numpy as np

from .detect import BASE, MIN_AIRCRAFT, RECENT, Counts, span

AHEAD = 24  # months in which a directive's first publication counts as following a rise


def follow_table(linked, months, n_cells: int, stop: int) -> np.ndarray:
    """True where a linked directive first appears within AHEAD months."""
    table = np.zeros((n_cells, stop), bool)
    for cell, hits in linked.items():
        for i in hits:
            table[cell, max(0, months[i] - AHEAD + 1):min(stop, months[i] + 1)] = True
    return table


def score(alerts: list[tuple[int, int]], table: np.ndarray, counts: Counts, draws: int = 2000, seed: int = 0) -> dict:
    """Share of alerts followed by a directive, against cells of the same activity in the same month.

    The comparison cell has a similar number of aircraft in the window, because busy cells draw both
    alerts and directives."""
    rng = np.random.default_rng(seed)
    hit = np.array([table[c, t] for c, t in alerts], bool)
    pools, cached = [], {}
    for cell, now in alerts:
        if now not in cached:
            cached[now] = span(counts.visits, now - RECENT, now)
        recent = cached[now]
        level = max(recent[cell], MIN_AIRCRAFT)
        near = np.flatnonzero((recent >= level * 0.7) & (recent <= level * 1.4))
        near = near[near != cell]
        pools.append(table[near, now] if len(near) else np.zeros(1, bool))
    chance = np.array([p.mean() for p in pools])
    drawn = np.zeros(draws)
    for p in chance:
        drawn += rng.random(draws) < p
    return {"alerts": len(alerts), "followed": int(hit.sum()), "share": float(hit.mean()) if len(hit) else 0.0,
            "by_chance": float(chance.mean()) if len(hit) else 0.0,
            "lift": float(hit.sum() / chance.sum()) if chance.sum() else 0.0,
            "p_value": float((1 + (drawn >= hit.sum()).sum()) / (draws + 1))}


def goes_on(cell: int, now: int, counts: Counts) -> bool:
    """In the six months after the alert, does the part still turn up on at least 1.5 times as many
    aircraft as its old share would give, and on at least 3?"""
    family = counts.family[cell]
    old = slice(max(now - RECENT - BASE, 0), now - RECENT)
    share = (counts.visits[cell, old].sum() + 0.5) / max(counts.fleet_visits[family, old].sum(), 1)
    after = counts.visits[cell, now:now + RECENT].sum()
    return bool(after >= 3 and after >= 1.5 * share * counts.fleet_visits[family, now:now + RECENT].sum())


def goes_on_raw(cell: int, now: int, counts: Counts) -> bool:
    """The same question asked of raw reports, which is the measure that suits raw counts."""
    start = max(now - RECENT - BASE, 0)
    usual = (counts.reports[cell, start:now - RECENT].sum() + 0.5) / max(now - RECENT - start, 1) * RECENT
    after = counts.reports[cell, now:now + RECENT].sum()
    return bool(after >= 3 and after >= 1.5 * usual)


def persistence(alerts: list[tuple[int, int]], counts: Counts) -> dict:
    kept = sum(goes_on(c, t, counts) for c, t in alerts)
    return {"alerts": len(alerts), "went_on": kept, "share": kept / len(alerts) if alerts else 0.0,
            "share_by_raw_reports": sum(goes_on_raw(c, t, counts) for c, t in alerts) / max(len(alerts), 1)}
