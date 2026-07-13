def levenshtein(a,b):
    n,m=len(a),len(b)
    if n==0: return m
    if m==0: return n
    dp=[[0]*(m+1) for _ in range(n+1)]
    for i in range(n+1): dp[i][0]=i
    for j in range(m+1): dp[0][j]=j
    for i in range(1,n+1):
        for j in range(1,m+1):
            cost = 0 if a[i-1]==b[j-1] else 1
            dp[i][j]=min(dp[i-1][j]+1, dp[i][j-1]+1, dp[i-1][j-1]+cost)
    return dp[n][m]
def best_correction(word, vocab, max_distance=2):
    """Return the best spelling correction for `word` from `vocab`.

    - Prefilters candidates whose length differs by more than `max_distance`.
    - Picks the best candidate incrementally to avoid storing all matches.
    - Keeps the same API and default behavior.
    """
    if not word:
        return None

    # Compute allowed distance (fixed by default, adaptive if None)
    if max_distance is None:
        L = len(word)
        max_distance = 1 if L <= 4 else (2 if L <= 8 else 3)

    allowed = max_distance
    best = None
    best_d = None
    wlen = len(word)

    for v in vocab:
        if not v:
            continue
        # Quick prefilter by length difference
        if abs(len(v) - wlen) > allowed:
            continue
        d = levenshtein(word, v)
        if d <= allowed:
            if best_d is None or d < best_d or (d == best_d and v < best):
                best = v
                best_d = d
                # Early exit if exact match found
                if best_d == 0:
                    break

    return best
