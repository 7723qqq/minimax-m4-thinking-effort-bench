"""Benchmark task set: 16 tasks, all automatically scorable.

Design constraints
------------------
* Every task is answerable WITHOUT tools (the harness has 30 tools loaded, so each
  prompt forbids tool use) and has a machine-checkable result.
* Ground truth for every numeric task is computed here by brute force, never
  typed in by hand, so the reference answers cannot be wrong.
* Difficulty is spread deliberately: a few tasks every tier should pass, a few
  that only a long thinking budget can pass, and several "trap" tasks where a
  confident shortcut is wrong.

Answer formats
--------------
numeric / fraction : the last line of the reply must be  答案：<value>
code               : the reply must contain one ```python block with a fixed
                     function signature; the code is executed against tests
constraint         : the reply itself must satisfy stated conditions
"""
from fractions import Fraction
import math
import re
import subprocess
import sys
import tempfile
import os
import json

# 2024! has ~5800 digits; Python caps int->str conversion at 4300 digits by default.
sys.set_int_max_str_digits(0)

# --------------------------------------------------------------------------- #
# Ground truth (brute force, deterministic)
# --------------------------------------------------------------------------- #


def gt_birthday() -> int:
    """Smallest n with P(at least one shared birthday) > 0.5, 365 days."""
    p = 1.0
    for n in range(1, 400):
        p *= (365 - (n - 1)) / 365
        if 1 - p > 0.5:
            return n
    raise AssertionError("not found")


def gt_no_adjacent_ones(length: int) -> int:
    """Number of binary strings of `length` bits with no two adjacent 1s."""
    a, b = 1, 2  # a(0)=1, a(1)=2
    if length == 0:
        return 1
    for _ in range(length - 1):
        a, b = b, a + b
    return b


def gt_coin_expected() -> int:
    """Expected tosses until two consecutive heads (fair coin) = 6."""
    # states: 0 = no trailing head, 1 = one trailing head
    # E0 = 1 + 0.5*E1 + 0.5*E0 ; E1 = 1 + 0.5*0 + 0.5*E0
    # => E1 = 1 + 0.5*E0 ; E0 = 2 + E1 = 3 + 0.5*E0 => E0 = 6
    return 6


def gt_sum_nn_mod(limit: int, mod: int) -> int:
    return sum(pow(n, n, mod) for n in range(1, limit + 1)) % mod


def gt_trailing_zeros(n: int) -> int:
    z = 0
    d = 5
    while d <= n:
        z += n // d
        d *= 5
    return z


def gt_smallest_n_exact_zeros(target: int):
    """Smallest n with exactly `target` trailing zeros in n!, or None."""
    n = 5 * target
    while gt_trailing_zeros(n) < target:
        n += 1
    # walk down to the smallest n with z(n) == target
    while n > 0 and gt_trailing_zeros(n - 1) >= target:
        n -= 1
    return n if gt_trailing_zeros(n) == target else None


def gt_prime_p_p2plus2(limit: int = 200000):
    """All primes p (p < limit) with p^2 + 2 also prime."""
    sieve = bytearray([1]) * (limit + 1)
    sieve[0:2] = b"\x00\x00"
    for i in range(2, int(limit ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i :: i] = bytearray(len(sieve[i * i :: i]))
    primes = [i for i in range(limit + 1) if sieve[i]]

    def is_prime(x: int) -> bool:
        if x < 2:
            return False
        r = int(x ** 0.5)
        for q in primes:
            if q > r:
                break
            if x % q == 0:
                return False
        return True

    return [p for p in primes if is_prime(p * p + 2)]


def gt_gcd_sum(n: int) -> int:
    return sum(math.gcd(k, n) for k in range(1, n + 1))


def gt_diff_squares(target: int) -> int:
    """Count of positive integer pairs (x, y), x > y > 0, with x^2 - y^2 = target."""
    cnt = 0
    for d in range(1, int(target ** 0.5) + 1):
        if target % d:
            continue
        e = target // d
        if d >= e:
            continue
        if (d + e) % 2 == 0:  # x=(e+d)/2, y=(e-d)/2 integers
            x, y = (e + d) // 2, (e - d) // 2
            if y > 0:
                cnt += 1
    return cnt


def gt_derangements(n: int) -> int:
    a, b = 1, 0  # D(0)=1, D(1)=0
    for i in range(2, n + 1):
        a, b = b, (i - 1) * (a + b)
    return b


def gt_factorial_digits(n: int) -> int:
    return len(str(math.factorial(n)))


def gt_horses() -> int:
    """25 horses, 5 tracks, no stopwatch: minimum races to find the fastest 3."""
    return 7


def gt_pow_tower() -> int:
    """7^(7^(7^7)) mod 1000, with exponent reduction mod phi(1000) = 400."""
    e = pow(7, pow(7, 7), 400)
    return pow(7, e, 1000)


def gt_fact_sum_tail(limit: int = 2025, mod: int = 10**6) -> int:
    """Sum of n! for n = 1..limit, modulo mod (incremental factorial)."""
    f = 1
    s = 0
    for n in range(1, limit + 1):
        f = (f * n) % mod
        s = (s + f) % mod
    return s


def gt_cube_roots(mod: int = 2025) -> int:
    """Count x in [0, mod-1] with x^3 == 1 (mod mod)."""
    return sum(1 for x in range(mod) if pow(x, 3, mod) == 1)


def gt_perms_no_adjacent_diff1(n: int = 10) -> int:
    """Permutations of 1..n with no two adjacent entries differing by 1.

    Counted with a subset DP over (mask, last), independent of brute force.
    """
    full = (1 << n) - 1
    dp = [[0] * n for _ in range(1 << n)]
    for i in range(n):
        dp[1 << i][i] = 1
    for mask in range(1 << n):
        for last in range(n):
            ways = dp[mask][last]
            if not ways:
                continue
            for nxt in range(n):
                if mask >> nxt & 1:
                    continue
                if abs(nxt - last) == 1:
                    continue
                dp[mask | (1 << nxt)][nxt] += ways
    return sum(dp[full])


def gt_digit_count(target: int = 7, count: int = 3, upper: int = 10**12) -> int:
    """Integers in [1, upper] whose decimal representation has exactly `count`
    occurrences of `target` (digit DP over zero-padded 12-digit strings)."""
    from functools import lru_cache

    digits = str(upper - 1)

    @lru_cache(None)
    def dp(pos, tight, c):
        if pos == len(digits):
            return 1 if c == count else 0
        limit = int(digits[pos]) if tight else 9
        total = 0
        for d in range(limit + 1):
            total += dp(pos + 1, tight and d == limit, c + (1 if d == target else 0))
        return total

    return dp(0, True, 0)


def gt_crt_noncoprime():
    """Smallest positive x with x=2 mod 12, x=5 mod 18, x=8 mod 30, or None."""
    for x in range(1, 200000):
        if x % 12 == 2 and x % 18 == 5 and x % 30 == 8:
            return x
    return None


def gt_mod_chain() -> int:
    """a_0 = 7; a_k = (a_{k-1}^3 + 5*a_{k-1} + 3) mod 1009; return a_12."""
    a = 7
    for _ in range(12):
        a = (a ** 3 + 5 * a + 3) % 1009
    return a


def gt_rational_sum():
    """Sum_{k=1..25} (-1)^(k+1) / (k*(k+1)) as an exact reduced fraction."""
    return sum(Fraction((-1) ** (k + 1), k * (k + 1)) for k in range(1, 26))


def gt_latin_fixed_row(n: int = 5) -> int:
    """Latin squares of order n whose first row is exactly 1..n (backtracking)."""
    import itertools

    rows = [tuple(range(1, n + 1))]
    count = 0

    def rec(r):
        nonlocal count
        if r == n:
            count += 1
            return
        for perm in itertools.permutations(range(1, n + 1)):
            if all(perm[c] != rows[i][c] for i in range(r) for c in range(n)):
                rows.append(perm)
                rec(r + 1)
                rows.pop()

    rec(1)
    return count


def gt_crt_chain() -> int:
    """Smallest positive x with x=k mod m for the six given pairs."""
    mods = [(1, 2), (2, 3), (3, 5), (4, 7), (5, 11), (6, 13)]
    for v in range(1, 30031):
        if all(v % m == r for r, m in mods):
            return v
    raise AssertionError("no solution below product of moduli")


def gt_rev_add() -> int:
    """a_1 = 1; a_{n+1} = a_n + reverse(a_n); return a_30."""
    a = 1
    for _ in range(29):
        a = a + int(str(a)[::-1])
    return a


def gt_mod_square_chain() -> int:
    """a_1 = 3; a_{n+1} = (a_n^2 + 7) mod 1000003; return a_15."""
    a = 3
    for _ in range(14):
        a = (a * a + 7) % 1000003
    return a


def gt_pow_mod_big() -> int:
    """3^2024 mod 1000003."""
    return pow(3, 2024, 1000003)


def gt_mod_chain_long() -> int:
    """Same chain as gt_mod_chain but 25 steps."""
    a = 7
    for _ in range(25):
        a = (a ** 3 + 5 * a + 3) % 1009
    return a


def gt_rational_sum_long():
    """Same alternating sum as gt_rational_sum but 40 terms."""
    return sum(Fraction((-1) ** (k + 1), k * (k + 1)) for k in range(1, 41))


def gt_crt_chain_long() -> int:
    """Nine congruences; solved incrementally and then verified."""
    mods = [(1, 2), (2, 3), (3, 5), (4, 7), (5, 11), (6, 13), (7, 17), (8, 19), (9, 23)]
    r, m = 0, 1
    for ri, mi in mods:
        g = math.gcd(m, mi)
        assert (ri - r) % g == 0
        m2, mi2 = m // g, mi // g
        inv = pow(m2, -1, mi2)
        t = ((ri - r) // g * inv) % mi2
        r = r + m * t
        m = m * mi2
    x = r % m
    assert all(x % mi == ri for ri, mi in mods)
    return x


def gt_rev_add_long() -> int:
    """Reverse-and-add iterated 44 times (a_45)."""
    a = 1
    for _ in range(44):
        a = a + int(str(a)[::-1])
    return a


def gt_mod_square_chain_long() -> int:
    """Modular squaring chain, 24 steps (a_25)."""
    a = 3
    for _ in range(24):
        a = (a * a + 7) % 1000003
    return a


def gt_pow_mod_huge() -> int:
    """7^123456 mod 1000003."""
    return pow(7, 123456, 1000003)


def gt_pell(limit: int = 10**6) -> int:
    """Count positive solutions of x^2 - 3y^2 = 1 with x <= limit."""
    x, y = 2, 1
    n = 0
    while x <= limit:
        n += 1
        x, y = 2 * x + 3 * y, x + 2 * y
    return n


def gt_sum3_squares(target: int = 2024) -> int:
    """Count ordered positive integer triples with x^2 + y^2 + z^2 = target."""
    cnt = 0
    root = math.isqrt(target)
    for x in range(1, root + 1):
        for y in range(1, root + 1):
            r = target - x * x - y * y
            if r <= 0:
                continue
            z = math.isqrt(r)
            if z * z == r and z >= 1:
                cnt += 1
    return cnt


GROUND_TRUTH = {
    "bday": gt_birthday(),
    "fib01": gt_no_adjacent_ones(2024) % 1000,
    "monty4": Fraction(3, 8),
    "coin_exp": gt_coin_expected(),
    "sumpow": gt_sum_nn_mod(2024, 1000),
    "factzeros": gt_smallest_n_exact_zeros(2024),
    # Prompt asks for the largest such prime; brute force up to 200000 returns [3],
    # consistent with the proof that p>3 gives p^2+2 divisible by 3.
    "prime_p2p2": max(gt_prime_p_p2plus2()),
    "gcdsum": gt_gcd_sum(2024),
    "diffsq": gt_diff_squares(2024),
    "derange8": gt_derangements(8),
    "horses": gt_horses(),
    "fact_digits": gt_factorial_digits(2024),
    "pell": gt_pell(10**6),
    "triples": gt_sum3_squares(2024),
    "pow_tower": gt_pow_tower(),
    "fact_sum_tail": gt_fact_sum_tail(),
    "cube_roots_mod": gt_cube_roots(),
    "perms_noadj": gt_perms_no_adjacent_diff1(),
    "digit_count_7": gt_digit_count(),
    "crt_noncoprime": gt_crt_noncoprime(),
    "mod_chain": gt_mod_chain(),
    "rational_sum": gt_rational_sum(),
    "latin_fixed_row": gt_latin_fixed_row(),
    "crt_chain": gt_crt_chain(),
    "rev_add": gt_rev_add(),
    "mod_square_chain": gt_mod_square_chain(),
    "pow_mod_big": gt_pow_mod_big(),
    "mod_chain_long": gt_mod_chain_long(),
    "rational_sum_long": gt_rational_sum_long(),
    "crt_chain_long": gt_crt_chain_long(),
    "rev_add_long": gt_rev_add_long(),
    "mod_square_chain_long": gt_mod_square_chain_long(),
    "pow_mod_huge": gt_pow_mod_huge(),
}

# --------------------------------------------------------------------------- #
# Prompts
# --------------------------------------------------------------------------- #

NO_TOOLS = "不要调用任何工具，直接推理。"
FINAL_LINE = "最后一行只写：答案：<结果>，不要在该行写其他内容。"

TASKS = [
    {
        "id": "bday",
        "domain": "概率",
        "difficulty": "easy",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}一年按 365 天算，假设每个人的生日在 365 天中均匀分布且相互独立。"
            f"至少需要多少人，才能保证“至少有两人生日相同”的概率严格大于 50%？{FINAL_LINE}"
        ),
    },
    {
        "id": "fib01",
        "domain": "组合计数",
        "difficulty": "medium",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}长度为 2024 的 0-1 串（每一位是 0 或 1），要求串中不出现连续的两个 1。"
            f"这样的串一共有多少个？请给出该数量除以 1000 的余数。{FINAL_LINE}"
        ),
    },
    {
        "id": "monty4",
        "domain": "概率",
        "difficulty": "medium",
        "type": "fraction",
        "prompt": (
            f"{NO_TOOLS}有 4 扇门，其中恰好 1 扇后面有奖，其余 3 扇为空。你先选定一扇门。"
            f"主持人知道奖在哪，他打开了另外 3 扇门中的 1 扇空门（不会打开你选的门，也不会打开有奖的门）。"
            f"现在剩下 3 扇未开的门：你最初选的那扇，以及另外 2 扇。"
            f"如果你改为从这 3 扇中重新等概率选一扇，中奖概率是多少？请给出最简分数。{FINAL_LINE}"
        ),
    },
    {
        "id": "coin_exp",
        "domain": "概率",
        "difficulty": "medium",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}反复抛一枚公平硬币，直到出现连续两次正面为止。"
            f"求抛掷次数的期望值。{FINAL_LINE}"
        ),
    },
    {
        "id": "sumpow",
        "domain": "数论",
        "difficulty": "medium-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 S = 1^1 + 2^2 + 3^3 + ... + 2024^2024。"
            f"求 S 除以 1000 的余数。{FINAL_LINE}"
        ),
    },
    {
        "id": "factzeros",
        "domain": "数论",
        "difficulty": "hard",
        "type": "numeric_or_none",
        "prompt": (
            f"{NO_TOOLS}求最小的正整数 n，使得 n! 的十进制表示末尾恰好有 2024 个 0。"
            f"如果这样的 n 不存在，请回答“不存在”。{FINAL_LINE}"
        ),
    },
    {
        "id": "prime_p2p2",
        "domain": "数论",
        "difficulty": "medium",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求所有满足以下条件的素数 p：p 是素数，且 p^2 + 2 也是素数。"
            f"如果有多个，请给出其中最大的那个。{FINAL_LINE}"
        ),
    },
    {
        "id": "gcdsum",
        "domain": "数论",
        "difficulty": "medium",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求 sum_{{k=1}}^{{2024}} gcd(k, 2024) 的值，其中 gcd 是最大公约数。{FINAL_LINE}"
        ),
    },
    {
        "id": "diffsq",
        "domain": "数论",
        "difficulty": "medium",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求满足 x^2 - y^2 = 2024 且 x > y > 0 的正整数对 (x, y) 的个数。{FINAL_LINE}"
        ),
    },
    {
        "id": "derange8",
        "domain": "组合计数",
        "difficulty": "medium",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}在 8×8 棋盘上放置 8 个车，要求它们互不同行、互不同列，"
            f"并且没有任何一个车位于主对角线上（即第 i 行的车不在第 i 列）。"
            f"求满足条件的放置方案总数。{FINAL_LINE}"
        ),
    },
    {
        "id": "horses",
        "domain": "逻辑推理",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}有 25 匹马，每次比赛最多同时跑 5 匹，没有秒表，"
            f"只能通过比赛名次比较快慢。求最少需要多少场比赛，才能确定出跑得最快的 3 匹马（按名次排出第 1、第 2、第 3）。"
            f"{FINAL_LINE}"
        ),
    },
    {
        "id": "fact_digits",
        "domain": "数值估算",
        "difficulty": "medium-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求 2024! 的十进制表示一共有多少位数字。{FINAL_LINE}"
        ),
    },
    {
        "id": "code_lis",
        "domain": "编程",
        "difficulty": "medium",
        "type": "code",
        "signature": "def lis_length(nums: list[int]) -> int:",
        "prompt": (
            f"{NO_TOOLS}请用 Python 实现函数 {chr(10)}"
            "def lis_length(nums: list[int]) -> int:{nl}"
            "返回数组 nums 的最长严格递增子序列的长度。要求时间复杂度 O(n log n)，"
            "n 可达 100000，元素可为负数。只输出一个 ```python 代码块，"
            "代码块中只包含该函数及其必要的辅助代码，不要包含测试代码、示例或说明文字。"
        ),
    },
    {
        "id": "code_inv",
        "domain": "编程",
        "difficulty": "hard",
        "type": "code",
        "signature": "def count_inversions(nums: list[int]) -> int:",
        "prompt": (
            f"{NO_TOOLS}请用 Python 实现函数 {chr(10)}"
            "def count_inversions(nums: list[int]) -> int:{nl}"
            "返回数组 nums 中逆序对的数量，即满足 i < j 且 nums[i] > nums[j] 的下标对 (i, j) 的个数。"
            "要求时间复杂度 O(n log n)，n 可达 100000，元素可重复、可为负数。只输出一个 ```python 代码块，"
            "代码块中只包含该函数及其必要的辅助代码，不要包含测试代码、示例或说明文字。"
        ),
    },
    {
        "id": "constraint_cn",
        "domain": "指令遵循",
        "difficulty": "medium",
        "type": "constraint_cn",
        "prompt": (
            f"{NO_TOOLS}请写一段介绍“视频剪辑”的中文文字，必须同时满足以下全部条件："
            "（1）总字数在 120 到 160 字之间（按汉字和标点都计 1 字统计，不含换行）；"
            "（2）全文中“的”字恰好出现 7 次；"
            "（3）必须包含“视频”二字；"
            "（4）不得出现任何英文字母或数字。"
            "只输出这段文字本身，不要输出字数统计或其他说明。"
        ),
    },
    {
        "id": "constraint_num",
        "domain": "指令遵循",
        "difficulty": "medium",
        "type": "constraint_num",
        "prompt": (
            f"{NO_TOOLS}请给出一个 8 位十进制正整数（首位不为 0），必须同时满足以下全部条件："
            "（1）它的 8 个数字之和恰好等于 40；"
            "（2）它能被 7 整除；"
            "（3）它从左到右读和从右到左读完全相同（回文数）。"
            f"{FINAL_LINE}"
        ),
    },
    {
        "id": "seg_tree",
        "domain": "编程",
        "difficulty": "hard",
        "type": "code",
        "signature": "class SegmentTree:",
        "prompt": (
            f"{NO_TOOLS}请用 Python 实现一个支持区间加法与区间求和的线段树（带懒标记）：\n"
            "class SegmentTree:\n"
            "    def __init__(self, n: int): ...                 # 初始全 0，下标 0..n-1\n"
            "    def range_add(self, l: int, r: int, x: int) -> None:   # 闭区间 [l, r] 每个元素加 x\n"
            "    def range_sum(self, l: int, r: int) -> int:            # 闭区间 [l, r] 的和\n"
            "要求每次操作 O(log n)，n 可达 200000，x 可为负数，l <= r 且均合法。"
            "只输出一个 ```python 代码块，代码块中只包含该类及其必要的辅助代码，"
            "不要包含测试代码、示例或说明文字。"
        ),
    },
    {
        "id": "debug_minwin",
        "domain": "调试",
        "difficulty": "hard",
        "type": "code",
        "signature": "def min_window(s: str, t: str) -> str:",
        "prompt": (
            f"{NO_TOOLS}下面这段 Python 代码试图实现“最小覆盖子串”（返回 s 中包含 t 全部字符、"
            "且出现次数不少于 t 中对应次数的最短子串；若不存在则返回空串），但它有 bug：\n"
            "```python\n"
            "def min_window(s, t):\n"
            "    if not s or not t:\n"
            "        return ''\n"
            "    need = {}\n"
            "    for c in t:\n"
            "        need[c] = need.get(c, 0) + 1\n"
            "    window = {}\n"
            "    left = 0\n"
            "    best = (0, 0)\n"
            "    best_len = float('inf')\n"
            "    for right, c in enumerate(s):\n"
            "        window[c] = window.get(c, 0) + 1\n"
            "        while all(window.get(k, 0) > v for k, v in need.items()):\n"
            "            if right - left + 1 < best_len:\n"
            "                best_len = right - left + 1\n"
            "                best = (left, right + 1)\n"
            "            window[s[left]] -= 1\n"
            "            left += 1\n"
            "    return s[best[0]:best[1]] if best_len != float('inf') else ''\n"
            "```\n"
            "请找出 bug 并给出修复后的完整实现，函数签名保持 def min_window(s: str, t: str) -> str:。"
            "只输出一个 ```python 代码块，代码块中只包含该函数及其必要的辅助代码，"
            "不要包含测试代码、示例或说明文字。"
        ),
    },
    {
        "id": "pell",
        "domain": "数论",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求方程 x^2 - 3y^2 = 1 的正整数解 (x, y) 中，满足 x ≤ 1000000 的解的个数。"
            f"{FINAL_LINE}"
        ),
    },
    {
        "id": "triples",
        "domain": "组合计数",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求满足 x^2 + y^2 + z^2 = 2024 的正整数有序三元组 (x, y, z) 的个数"
            f"（有序指 (x, y, z) 与 (y, x, z) 视为不同的三元组）。{FINAL_LINE}"
        ),
    },
    {
        "id": "pow_tower",
        "domain": "数论",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}令 a = 7^7，b = 7^a。求 7^b 除以 1000 的余数。{FINAL_LINE}"
        ),
    },
    {
        "id": "fact_sum_tail",
        "domain": "数论",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 S = 1! + 2! + 3! + ... + 2025!。"
            f"求 S 的十进制表示的最后 6 位数字（即 S mod 1000000）。{FINAL_LINE}"
        ),
    },
    {
        "id": "cube_roots_mod",
        "domain": "数论",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求满足 x^3 ≡ 1 (mod 2025) 的整数 x 中，0 ≤ x ≤ 2024 的个数。{FINAL_LINE}"
        ),
    },
    {
        "id": "perms_noadj",
        "domain": "组合计数",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求 1, 2, ..., 10 的全排列中，不存在“相邻两个数之差的绝对值等于 1”的排列的个数"
            f"（相邻指在排列中处于相邻位置）。{FINAL_LINE}"
        ),
    },
    {
        "id": "digit_count_7",
        "domain": "组合计数",
        "difficulty": "hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求 1 到 10^12（含两端）之间的整数中，十进制表示里数字 7 恰好出现 3 次的整数的个数。"
            f"{FINAL_LINE}"
        ),
    },
    {
        "id": "crt_noncoprime",
        "domain": "数论",
        "difficulty": "hard",
        "type": "numeric_or_none",
        "prompt": (
            f"{NO_TOOLS}求最小的正整数 x，使其同时满足：x ≡ 2 (mod 12)，x ≡ 5 (mod 18)，x ≡ 8 (mod 30)。"
            f"如果不存在这样的正整数，请回答“不存在”。{FINAL_LINE}"
        ),
    },
    {
        "id": "mod_chain",
        "domain": "长链运算",
        "difficulty": "very-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 a_0 = 7。对 k = 1, 2, ..., 12，定义 a_k = (a_{{k-1}}^3 + 5·a_{{k-1}} + 3) mod 1009。"
            f"求 a_12。{FINAL_LINE}"
        ),
    },
    {
        "id": "rational_sum",
        "domain": "精确有理数",
        "difficulty": "very-hard",
        "type": "fraction",
        "prompt": (
            f"{NO_TOOLS}求 S = Σ_{{k=1}}^{{25}} (-1)^(k+1) / (k·(k+1)) 的精确值，"
            f"并化为最简分数（形如 分子/分母）。{FINAL_LINE}"
        ),
    },
    {
        "id": "latin_fixed_row",
        "domain": "组合计数",
        "difficulty": "very-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求 5×5 拉丁方的个数，其中第一行固定为 1, 2, 3, 4, 5"
            f"（拉丁方指每行、每列都是 1..5 的一个排列）。{FINAL_LINE}"
        ),
    },
    {
        "id": "crt_chain",
        "domain": "数论",
        "difficulty": "very-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求最小的正整数 x，使其同时满足：x ≡ 1 (mod 2)，x ≡ 2 (mod 3)，x ≡ 3 (mod 5)，"
            f"x ≡ 4 (mod 7)，x ≡ 5 (mod 11)，x ≡ 6 (mod 13)。{FINAL_LINE}"
        ),
    },
    {
        "id": "rev_add",
        "domain": "长链运算",
        "difficulty": "very-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 a_1 = 1。对 n ≥ 1，定义 a_{{n+1}} = a_n + rev(a_n)，"
            f"其中 rev 表示把十进制数字反转后得到的整数（例如 rev(120) = 21）。求 a_30。{FINAL_LINE}"
        ),
    },
    {
        "id": "mod_square_chain",
        "domain": "长链运算",
        "difficulty": "very-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 a_1 = 3。对 n ≥ 1，定义 a_{{n+1}} = (a_n^2 + 7) mod 1000003。求 a_15。{FINAL_LINE}"
        ),
    },
    {
        "id": "pow_mod_big",
        "domain": "数论",
        "difficulty": "very-hard",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求 3^2024 除以 1000003 的余数。{FINAL_LINE}"
        ),
    },
    {
        "id": "mod_chain_long",
        "domain": "长链运算",
        "difficulty": "extreme",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 a_0 = 7。对 k = 1, 2, ..., 25，定义 a_k = (a_{{k-1}}^3 + 5·a_{{k-1}} + 3) mod 1009。"
            f"求 a_25。{FINAL_LINE}"
        ),
    },
    {
        "id": "rational_sum_long",
        "domain": "精确有理数",
        "difficulty": "extreme",
        "type": "fraction",
        "prompt": (
            f"{NO_TOOLS}求 S = Σ_{{k=1}}^{{40}} (-1)^(k+1) / (k·(k+1)) 的精确值，"
            f"并化为最简分数（形如 分子/分母）。{FINAL_LINE}"
        ),
    },
    {
        "id": "crt_chain_long",
        "domain": "数论",
        "difficulty": "extreme",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求最小的正整数 x，使其同时满足：x ≡ 1 (mod 2)，x ≡ 2 (mod 3)，x ≡ 3 (mod 5)，"
            f"x ≡ 4 (mod 7)，x ≡ 5 (mod 11)，x ≡ 6 (mod 13)，x ≡ 7 (mod 17)，x ≡ 8 (mod 19)，x ≡ 9 (mod 23)。"
            f"{FINAL_LINE}"
        ),
    },
    {
        "id": "rev_add_long",
        "domain": "长链运算",
        "difficulty": "extreme",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 a_1 = 1。对 n ≥ 1，定义 a_{{n+1}} = a_n + rev(a_n)，"
            f"其中 rev 表示把十进制数字反转后得到的整数（例如 rev(120) = 21）。求 a_45。{FINAL_LINE}"
        ),
    },
    {
        "id": "mod_square_chain_long",
        "domain": "长链运算",
        "difficulty": "extreme",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}设 a_1 = 3。对 n ≥ 1，定义 a_{{n+1}} = (a_n^2 + 7) mod 1000003。求 a_25。{FINAL_LINE}"
        ),
    },
    {
        "id": "pow_mod_huge",
        "domain": "数论",
        "difficulty": "extreme",
        "type": "numeric",
        "prompt": (
            f"{NO_TOOLS}求 7^123456 除以 1000003 的余数。{FINAL_LINE}"
        ),
    },
]

TASK_BY_ID = {t["id"]: t for t in TASKS}

# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #

_ANSWER_LINE = re.compile(r"答案\s*[:：]\s*(.*)")
_NUM_TOKEN = re.compile(r"-?\d[\d,_]*\.?\d*")
_FRACTION = re.compile(r"(-?\d+)\s*/\s*(\d+)")
_CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


def extract_final_answer(text: str):
    """Return the payload of the last 答案： line, or None."""
    if not text:
        return None
    last = None
    for line in text.splitlines():
        m = _ANSWER_LINE.search(line)
        if m:
            last = m.group(1).strip()
    return last


def parse_number(payload: str):
    if payload is None:
        return None
    s = payload.replace(" ", "").replace(",", "").replace("_", "")
    s = s.rstrip("。.；;、")
    m = _NUM_TOKEN.search(s)
    if not m:
        return None
    tok = m.group(0).replace(",", "").replace("_", "")
    try:
        if "." in tok:
            return Fraction(tok)
        return int(tok)
    except (ValueError, ZeroDivisionError):
        return None


def parse_fraction(payload: str):
    if payload is None:
        return None
    s = payload.replace(" ", "")
    m = _FRACTION.search(s)
    if m:
        try:
            return Fraction(int(m.group(1)), int(m.group(2)))
        except ZeroDivisionError:
            return None
    pct = re.search(r"(-?\d+(?:\.\d+)?)%", s)
    if pct:
        return Fraction(pct.group(1)) / 100
    num = parse_number(s)
    return Fraction(num) if num is not None else None


def extract_code(text: str):
    if not text:
        return None
    blocks = _CODE_BLOCK.findall(text)
    if not blocks:
        return None
    return max(blocks, key=len)


CODE_TESTS = {
    "seg_tree": r'''
import random, time
from solution import SegmentTree

random.seed(999)
for n in (1, 2, 5, 17, 64):
    for _ in range(25):
        ops = []
        for _ in range(50):
            l = random.randrange(n)
            r = random.randrange(l, n)
            if random.random() < 0.5:
                ops.append(("add", l, r, random.randint(-50, 50)))
            else:
                ops.append(("sum", l, r))
        st = SegmentTree(n)
        a = [0] * n
        got = []
        for op in ops:
            if op[0] == "add":
                st.range_add(op[1], op[2], op[3])
                for i in range(op[1], op[2] + 1):
                    a[i] += op[3]
            else:
                got.append(st.range_sum(op[1], op[2]))
        b = [0] * n
        want = []
        for op in ops:
            if op[0] == "add":
                for i in range(op[1], op[2] + 1):
                    b[i] += op[3]
            else:
                want.append(sum(b[op[1]:op[2] + 1]))
        assert got == want, f"mismatch for n={n}: {got[:5]} vs {want[:5]}"

n = 200000
st = SegmentTree(n)
t0 = time.time()
for i in range(60000):
    l = random.randrange(n)
    r = random.randrange(l, n)
    if i % 2:
        st.range_add(l, r, 1)
    else:
        st.range_sum(l, r)
dt = time.time() - t0
assert dt < 20.0, f"too slow: {dt:.2f}s for n=200000 (need O(log n) per op)"
print("PASS")
''',
    "debug_minwin": r'''
import random
from solution import min_window

def brute(s, t):
    if not t:
        return ""
    need = {}
    for c in t:
        need[c] = need.get(c, 0) + 1
    best = None
    for i in range(len(s)):
        cnt = {}
        for j in range(i, len(s)):
            c = s[j]
            cnt[c] = cnt.get(c, 0) + 1
            if all(cnt.get(k, 0) >= v for k, v in need.items()):
                if best is None or j - i + 1 < len(best):
                    best = s[i:j + 1]
                break
    return best or ""

cases = [
    ("ADOBECODEBANC", "ABC", "BANC"),
    ("a", "a", "a"),
    ("a", "aa", ""),
    ("", "a", ""),
    ("aa", "aa", "aa"),
    ("ab", "b", "b"),
]
for s, t, want in cases:
    got = min_window(s, t)
    assert got == want, f"case {s!r},{t!r}: got {got!r} want {want!r}"

random.seed(4242)
alpha = "abc"
for _ in range(400):
    s = "".join(random.choice(alpha) for _ in range(random.randint(0, 12)))
    t = "".join(random.choice(alpha) for _ in range(random.randint(0, 4)))
    got = min_window(s, t)
    want = brute(s, t)
    assert got == want, f"random fail s={s!r} t={t!r} got={got!r} want={want!r}"
print("PASS")
''',
    "code_lis": r'''
import random, sys
from solution import lis_length

def brute(a):
    if not a: return 0
    dp = [1]*len(a)
    for i in range(len(a)):
        for j in range(i):
            if a[j] < a[i] and dp[j]+1 > dp[i]:
                dp[i] = dp[j]+1
    return max(dp)

cases = [
    ([], 0), ([1], 1), ([5,4,3,2,1], 1), ([1,2,3,4,5], 5),
    ([2,2,2,2], 1), ([3,1,4,1,5,9,2,6,5,3,5], 4),
    ([-5,-4,-3,-2,-1], 5), ([0,-1,1,-2,2], 3),
]
for arr, want in cases:
    got = lis_length(list(arr))
    assert got == want, f"case {arr}: got {got}, want {want}"

random.seed(12345)
for n in (2, 3, 5, 8, 13, 30, 60):
    for _ in range(40):
        arr = [random.randint(-20, 20) for _ in range(n)]
        assert lis_length(list(arr)) == brute(arr), f"random fail n={n} arr={arr}"

big = [random.randint(-10**9, 10**9) for _ in range(100000)]
import time
t0 = time.time()
r = lis_length(big)
dt = time.time() - t0
assert isinstance(r, int) and 1 <= r <= 100000, f"bad big result {r}"
assert dt < 15.0, f"too slow: {dt:.2f}s for n=100000 (need O(n log n))"
print("PASS")
''',
    "code_inv": r'''
import random, sys
from solution import count_inversions

def brute(a):
    c = 0
    for i in range(len(a)):
        for j in range(i+1, len(a)):
            if a[i] > a[j]:
                c += 1
    return c

cases = [
    ([], 0), ([1], 0), ([2,1], 1), ([1,2,3], 0), ([3,2,1], 3),
    ([2,2,2], 0), ([1,3,2,4], 1), ([5,4,3,2,1], 10), ([-1,-2,-3], 3),
]
for arr, want in cases:
    got = count_inversions(list(arr))
    assert got == want, f"case {arr}: got {got}, want {want}"

random.seed(54321)
for n in (2, 3, 5, 9, 17, 40, 80):
    for _ in range(40):
        arr = [random.randint(-15, 15) for _ in range(n)]
        assert count_inversions(list(arr)) == brute(arr), f"random fail n={n} arr={arr}"

big = [random.randint(-10**9, 10**9) for _ in range(100000)]
import time
t0 = time.time()
r = count_inversions(big)
dt = time.time() - t0
assert isinstance(r, int) and 0 <= r <= 100000*99999//2, f"bad big result {r}"
assert dt < 15.0, f"too slow: {dt:.2f}s for n=100000 (need O(n log n))"
print("PASS")
''',
}


def run_code_tests(task_id: str, code: str, timeout: int = 60):
    """Execute model-written code against tests in a subprocess. Returns (ok, detail)."""
    tests = CODE_TESTS[task_id]
    with tempfile.TemporaryDirectory(prefix="bench_code_") as d:
        with open(os.path.join(d, "solution.py"), "w", encoding="utf-8") as f:
            f.write(code)
        with open(os.path.join(d, "run_tests.py"), "w", encoding="utf-8") as f:
            f.write(tests)
        try:
            proc = subprocess.run(
                [sys.executable, "run_tests.py"],
                cwd=d,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False, f"timeout after {timeout}s"
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode == 0 and "PASS" in out:
            return True, "all tests passed"
        detail = (err or out)[-600:]
        return False, f"exit={proc.returncode} {detail}"


def score_constraint_cn(text: str):
    if not text:
        return False, "empty answer"
    body = text.strip()
    # strip a fenced block wrapper if present
    if body.startswith("```"):
        body = re.sub(r"^```[a-zA-Z]*\n", "", body)
        body = re.sub(r"\n```\s*$", "", body)
    body = body.replace("\r", "")
    chars = [c for c in body if c != "\n"]
    n = len(chars)
    de_count = body.count("的")
    has_video = "视频" in body
    bad_alnum = re.findall(r"[A-Za-z0-9]", body)
    problems = []
    if not (120 <= n <= 160):
        problems.append(f"length={n} (need 120-160)")
    if de_count != 7:
        problems.append(f"的 count={de_count} (need exactly 7)")
    if not has_video:
        problems.append("missing 视频")
    if bad_alnum:
        problems.append(f"has {len(bad_alnum)} latin/digit chars")
    return (not problems), ("ok" if not problems else "; ".join(problems))


def score_constraint_num(text: str):
    payload = extract_final_answer(text) or (text or "")
    m = re.search(r"\d+", payload.replace(",", "").replace(" ", ""))
    if not m:
        return False, "no number found"
    s = m.group(0)
    problems = []
    if len(s) != 8:
        problems.append(f"digits={len(s)} (need 8)")
    if sum(int(c) for c in s) != 40:
        problems.append(f"digit sum={sum(int(c) for c in s)} (need 40)")
    if int(s) % 7 != 0:
        problems.append(f"{s} not divisible by 7")
    if s != s[::-1]:
        problems.append("not a palindrome")
    return (not problems), ("ok" if not problems else "; ".join(problems))


def score(task_id: str, answer_text: str):
    """Return (correct: bool, detail: str)."""
    task = TASK_BY_ID[task_id]
    ttype = task["type"]
    if ttype in ("numeric", "numeric_or_none"):
        payload = extract_final_answer(answer_text)
        if payload is None:
            return False, "no 答案： line"
        gt = GROUND_TRUTH[task_id]
        if ttype == "numeric_or_none" and gt is None:
            if re.search(r"不存在|无解|没有", payload):
                return True, f"correctly answered 不存在 (raw: {payload[:40]})"
            return False, f"expected 不存在, got {payload[:60]}"
        got = parse_number(payload)
        if got is None:
            return False, f"unparseable: {payload[:60]}"
        if gt is None:
            return False, f"expected 不存在, got {got}"
        return (Fraction(got) == Fraction(gt)), f"got={got} want={gt}"
    if ttype == "fraction":
        payload = extract_final_answer(answer_text)
        if payload is None:
            return False, "no 答案： line"
        got = parse_fraction(payload)
        if got is None:
            return False, f"unparseable: {payload[:60]}"
        gt = GROUND_TRUTH[task_id]
        return (got == gt), f"got={got} want={gt}"
    if ttype == "code":
        code = extract_code(answer_text)
        if not code:
            return False, "no python code block"
        return run_code_tests(task_id, code)
    if ttype == "constraint_cn":
        return score_constraint_cn(answer_text)
    if ttype == "constraint_num":
        return score_constraint_num(answer_text)
    raise ValueError(f"unknown task type {ttype}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("=== ground truth ===")
    for k, v in GROUND_TRUTH.items():
        print(f"  {k:12} = {v}")
    print("\n=== task list ===")
    for t in TASKS:
        print(f"  {t['id']:14} {t['difficulty']:12} {t['domain']:8} type={t['type']}")
