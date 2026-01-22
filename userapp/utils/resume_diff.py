def summarize_resume_changes(old, new):
    """
    Compare snapshot resume JSON with live resume JSON
    Returns: { added, removed, modified }
    """

    old = old or {}
    new = new or {}

    added = {}
    removed = {}
    modified = {}

    for key in new:
        if key not in old:
            added[key] = new[key]
        elif old[key] != new[key]:
            modified[key] = {
                "before": old[key],
                "after": new[key]
            }

    for key in old:
        if key not in new:
            removed[key] = old[key]

    return {
        "added": added,
        "removed": removed,
        "modified": modified,
    }
