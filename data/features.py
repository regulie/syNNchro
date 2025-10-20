import pandas as pd 


def set_at_fountain(
    df, a, b,
    time_col='gameTime', in_base_col='in_base', dead_col='isDead',
    group_cols=('summonerName',)  # or ('matchId','summonerName')
):
    # normalize group_cols -> list[str]
    if isinstance(group_cols, str):
        group_cols = [group_cols]
    else:
        group_cols = list(group_cols)

    # Work on a sorted copy so ffill/bfill are time-aware within each group
    cols_for_sort = group_cols + [time_col]
    s = df.sort_values(cols_for_sort, kind='mergesort').copy()

    # base timestamps only where in_base is True, NaN elsewhere
    t_base = s[time_col].where(s[in_base_col])

    # nearest base time BEFORE and AFTER (within each group), using transform
    grp_keys = s[group_cols].apply(tuple, axis=1)  # hashable grouping key
    t_prev = t_base.groupby(grp_keys).transform('ffill')  # last base time ≤ t
    t_next = t_base.groupby(grp_keys).transform('bfill')  # next base time ≥ t

    # windows: a = BEFORE base (left), b = AFTER base (right)
    before = t_next.notna() & ((t_next - s[time_col]) <= a)
    after  = t_prev.notna() & ((s[time_col] - t_prev) <= b)

    around = s[in_base_col] | before | after

    # bring result back to original row order
    out = df.copy()
    out['at_fountain'] = around.reindex(s.index).sort_index().values | out[dead_col].values
    out.loc[df["gameTime"] < 15, "at_fountain"] = True
    return out