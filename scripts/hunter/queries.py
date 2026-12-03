RETIRE_AFTER = 3


def build_queries(roles, keyword_groups, history=None, limit=20):
    history = history or {}
    seen = dict.fromkeys(
        f'"{role}" {" ".join(group)}'
        for role in roles
        for group in keyword_groups
        if group
    )
    live = [q for q in seen if history.get(q, 0) < RETIRE_AFTER]
    return sorted(live, key=lambda q: (history.get("runs:" + q, 0), history.get(q, 0)))[:limit]


def record_run(history, query, new_results):
    updated = dict(history)
    updated[query] = 0 if new_results > 0 else updated.get(query, 0) + 1
    updated["runs:" + query] = updated.get("runs:" + query, 0) + 1
    return updated
