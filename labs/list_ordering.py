"""Storing a user-defined order: float midpoints, integer gaps and fractional string keys."""
import random
import statistics

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def midpoint(a, b):
    """A digit string strictly between a and b (b=None means no upper bound). No trailing '0'."""
    if b is not None:
        n = 0
        while n < len(b) and (a[n] if n < len(a) else "0") == b[n]:
            n += 1
        if n:
            return b[:n] + midpoint(a[n:], b[n:])
    lo = DIGITS.index(a[0]) if a else 0
    hi = DIGITS.index(b[0]) if b is not None else 62
    if hi - lo > 1:
        return DIGITS[(lo + hi + 1) // 2]
    if b is not None and len(b) > 1:
        return b[0]
    return DIGITS[lo] + midpoint(a[1:], None)


def int_len(head):
    return ord(head) - ord("a") + 2 if head >= "a" else ord("Z") - ord(head) + 2


def bump(x, step):
    """Add +1 or -1 to a variable-length integer whose first letter encodes its length."""
    head, digs = x[0], list(x[1:])
    for i in range(len(digs) - 1, -1, -1):
        d = DIGITS.index(digs[i]) + step
        digs[i] = DIGITS[d % 62]
        if 0 <= d < 62:
            return head + "".join(digs)
    new = {("Z", 1): "a", ("a", -1): "Z"}.get((head, step), chr(ord(head) + step))
    width = int_len(new) - 1
    return new + ("0" if step > 0 else "z") * width


def key_between(a, b):
    """A key strictly between a and b; None means the start or end of the list."""
    if a is None and b is None:
        return "a0"
    if a is None:
        ib = b[:int_len(b[0])]
        return ib if ib < b else bump(ib, -1)
    ia = a[:int_len(a[0])]
    fa = a[len(ia):]
    if b is None:
        return bump(ia, 1)
    ib = b[:int_len(b[0])]
    if ia == ib:
        return ia + midpoint(fa, b[len(ib):])
    nxt = bump(ia, 1)
    return nxt if nxt < b else ia + midpoint(fa, None)


def float_inserts_until_collision(side):
    lo, hi, n = 1.0, 2.0, 0
    while True:
        mid = (lo + hi) / 2
        if mid in (lo, hi):
            return n
        n += 1
        if side == "left":
            hi = mid
        else:
            lo = mid


def gap_rewrites(gap, inserts):
    """Always insert just after the first row; renumber all rows when the gap is used up."""
    pos, rewrites = [i * gap for i in range(1_000)], 0
    for _ in range(inserts):
        if pos[1] - pos[0] < 2:
            pos = [i * gap for i in range(len(pos))]
            rewrites += len(pos)
        pos.insert(1, (pos[0] + pos[1]) // 2)
    return rewrites


def grow(pattern, n, seed=1):
    rng, keys = random.Random(seed), [key_between(None, None)]
    keys.append(key_between(keys[0], None))
    for _ in range(n):
        i = {"append": len(keys), "prepend": 0, "same spot": 1}.get(pattern)
        if i is None:
            i = rng.randrange(len(keys) + 1)
        k = key_between(keys[i - 1] if i else None, keys[i] if i < len(keys) else None)
        keys.insert(i, k)
    assert keys == sorted(set(keys))
    lengths = [len(k) for k in keys]
    return statistics.mean(lengths), max(lengths)


if __name__ == "__main__":
    print("float64 midpoints: %d inserts at one spot before two rows collide"
          % float_inserts_until_collision("left"))
    for gap in (1_024, 65_536):
        print("integer gap %6d: 1,000 inserts at one spot rewrote %7d rows" % (gap, gap_rewrites(gap, 1_000)))
    print("fractional string keys after 10,000 inserts (rows rewritten: always 0)")
    for p in ("append", "prepend", "random", "same spot"):
        print("  %-10s mean %7.1f chars   longest %5d chars" % ((p,) + grow(p, 10_000)))
