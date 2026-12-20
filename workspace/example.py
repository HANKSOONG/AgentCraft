def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:
    """Merge overlapping intervals, sorted by start position."""

    if not intervals:
        return []

    intervals = sorted(intervals, key=lambda x: x[0])
    merged = [intervals[0].copy()]

    for start, end in intervals[1:]:
        if start <= merged[-1][1]:
            # Keep the farthest endpoint; the new interval may be contained
            # within the interval already merged.
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    return merged
