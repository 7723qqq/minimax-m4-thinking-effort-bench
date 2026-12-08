"""Self-test for the scorer: every task must accept a correct answer and reject wrong ones.

Run: python bench/selftest.py
"""
import sys

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])

import tasks as T  # noqa: E402

FAILURES = []


def check(name: str, ok: bool, detail: str = "") -> None:
    status = "ok  " if ok else "FAIL"
    print(f"  [{status}] {name}{(' — ' + detail) if detail and not ok else ''}")
    if not ok:
        FAILURES.append(name)


def numeric_case(task_id: str, value, expect_ok: bool, label: str) -> None:
    text = f"一些推理过程。\n答案：{value}"
    ok, detail = T.score(task_id, text)
    check(f"{task_id} {label} ({value})", ok == expect_ok, f"scorer said {ok}: {detail}")


def build_cn_sample() -> str:
    """A paragraph satisfying: 120-160 chars, exactly 7 的, contains 视频, no latin/digits."""
    with_de = [
        "博丽神社坐落在幻想乡的边缘，",  # 的 x1
        "庭院里有一条铺着石板的参道，",  # 的 x2
        "两旁种满了高大的树木。",  # 的 x3
        "清晨的阳光洒在朱红色的鸟居上，",  # 的 x4
        "纸垂在微风里轻轻摇晃。",
        "巫女每天都会拿起扫帚，把落在地上的花瓣清扫干净。",  # 的 x5
        "远处的云朵慢慢飘过山间，",  # 的 x6
        "整座神社显得格外宁静。",
    ]
    filler = [
        "视频记录下神社四季景致。",
        "鸟居之下，人们静静地许下心愿。",
        "石灯笼旁边，流水声清脆悦耳。",
        "绘马架上挂满了祈愿木牌。",
        "落叶铺满角落，秋天已经到来。",
        "山风拂过树梢，带来远方气息。",
        "参道尽头，铃声偶尔响起。",
    ]
    text = "".join(with_de)
    i = 0
    while len(text) < 130 and i < len(filler):
        text += filler[i]
        i += 1
    return text


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("=== ground truth ===")
    for k, v in T.GROUND_TRUTH.items():
        print(f"  {k:12} = {v}")

    print("\n=== numeric tasks: correct answer accepted ===")
    for tid, gt in T.GROUND_TRUTH.items():
        if tid in ("monty4",):
            continue
        if gt is None:
            numeric_case(tid, "不存在", True, "none-answer")
        else:
            numeric_case(tid, gt, True, "exact")
    numeric_case("monty4", "3/8", True, "fraction")
    numeric_case("monty4", "0.375", True, "decimal")
    numeric_case("monty4", "37.5%", True, "percent")

    print("\n=== numeric tasks: wrong answers rejected ===")
    wrong = {
        "bday": 22,
        "fib01": 123,
        "monty4": "1/4",
        "coin_exp": 4,
        "sumpow": 771,
        "factzeros": 1000,
        "prime_p2p2": 5,
        "gcdsum": 1,
        "diffsq": 0,
        "derange8": 40320,
        "horses": 6,
        "fact_digits": 1000,
        "pell": 10,
        "triples": 41,
        "pow_tower": 7,
        "fact_sum_tail": 940312,
        "cube_roots_mod": 4,
        "perms_noadj": 479305,
        "digit_count_7": 85232507581,
        "crt_noncoprime": 998,
        "mod_chain": 398,
        "rational_sum": "1/2",
        "latin_fixed_row": 1345,
        "crt_chain": 29244,
        "rev_add": 937348843839,
        "mod_square_chain": 628301,
        "pow_mod_big": 308030,
        "mod_chain_long": 327,
        "rational_sum_long": "1/3",
        "crt_chain_long": 188677704,
        "rev_add_long": 13481070511497107432,
        "mod_square_chain_long": 89352,
        "pow_mod_huge": 173849,
    }
    for tid, val in wrong.items():
        numeric_case(tid, val, False, "wrong")
    check("sumpow no-answer-line rejected", T.score("sumpow", "我觉得是 772")[0] is False)

    print("\n=== code tasks ===")
    lis_ref = '''
def lis_length(nums):
    import bisect
    tails = []
    for x in nums:
        i = bisect.bisect_left(tails, x)
        if i == len(tails):
            tails.append(x)
        else:
            tails[i] = x
    return len(tails)
'''
    inv_ref = '''
def count_inversions(nums):
    a = list(nums)
    n = len(a)
    tmp = [0] * n
    def sort_count(lo, hi):
        if hi - lo < 2:
            return 0
        mid = (lo + hi) // 2
        c = sort_count(lo, mid) + sort_count(mid, hi)
        i, j, k = lo, mid, lo
        while i < mid and j < hi:
            if a[i] <= a[j]:
                tmp[k] = a[i]; i += 1
            else:
                tmp[k] = a[j]; j += 1
                c += mid - i
            k += 1
        while i < mid:
            tmp[k] = a[i]; i += 1; k += 1
        while j < hi:
            tmp[k] = a[j]; j += 1; k += 1
        a[lo:hi] = tmp[lo:hi]
        return c
    return sort_count(0, n)
'''
    ok, detail = T.score("code_lis", f"```python\n{lis_ref}```")
    check("code_lis reference passes", ok, detail)
    ok, detail = T.score("code_inv", f"```python\n{inv_ref}```")
    check("code_inv reference passes", ok, detail)
    ok, detail = T.score("code_lis", "```python\ndef lis_length(nums):\n    return 1\n```")
    check("code_lis wrong rejected", not ok, detail)
    ok, detail = T.score("code_inv", "```python\ndef count_inversions(nums):\n    return 0\n```")
    check("code_inv wrong rejected", not ok, detail)
    ok, detail = T.score("code_lis", "没有代码块")
    check("code_lis no-block rejected", not ok, detail)

    print("\n=== seg_tree ===")
    seg_ref = '''
class SegmentTree:
    def __init__(self, n):
        self.n = n
        self.size = 1
        while self.size < n:
            self.size *= 2
        self.tree = [0] * (2 * self.size)
        self.lazy = [0] * (2 * self.size)

    def _push(self, node, l, r):
        if self.lazy[node]:
            self.tree[node] += self.lazy[node] * (r - l + 1)
            if l != r:
                self.lazy[node * 2] += self.lazy[node]
                self.lazy[node * 2 + 1] += self.lazy[node]
            self.lazy[node] = 0

    def _add(self, node, l, r, ql, qr, x):
        self._push(node, l, r)
        if qr < l or r < ql:
            return
        if ql <= l and r <= qr:
            self.lazy[node] += x
            self._push(node, l, r)
            return
        mid = (l + r) // 2
        self._add(node * 2, l, mid, ql, qr, x)
        self._add(node * 2 + 1, mid + 1, r, ql, qr, x)
        self.tree[node] = self.tree[node * 2] + self.tree[node * 2 + 1]

    def _sum(self, node, l, r, ql, qr):
        self._push(node, l, r)
        if qr < l or r < ql:
            return 0
        if ql <= l and r <= qr:
            return self.tree[node]
        mid = (l + r) // 2
        return self._sum(node * 2, l, mid, ql, qr) + self._sum(node * 2 + 1, mid + 1, r, ql, qr)

    def range_add(self, l, r, x):
        self._add(1, 0, self.size - 1, l, r, x)

    def range_sum(self, l, r):
        return self._sum(1, 0, self.size - 1, l, r)
'''
    ok, detail = T.score("seg_tree", f"```python\n{seg_ref}```")
    check("seg_tree reference passes", ok, detail)
    seg_naive = '''
class SegmentTree:
    def __init__(self, n):
        self.a = [0] * n
    def range_add(self, l, r, x):
        for i in range(l, r + 1):
            self.a[i] += x
    def range_sum(self, l, r):
        return sum(self.a[l:r + 1])
'''
    ok, detail = T.score("seg_tree", f"```python\n{seg_naive}```")
    check("seg_tree O(n) rejected by time bound", not ok, detail)

    print("\n=== debug_minwin ===")
    minwin_fixed = '''
def min_window(s, t):
    if not s or not t:
        return ''
    need = {}
    for c in t:
        need[c] = need.get(c, 0) + 1
    window = {}
    left = 0
    best = (0, 0)
    best_len = float('inf')
    for right, c in enumerate(s):
        window[c] = window.get(c, 0) + 1
        while all(window.get(k, 0) >= v for k, v in need.items()):
            if right - left + 1 < best_len:
                best_len = right - left + 1
                best = (left, right + 1)
            window[s[left]] -= 1
            left += 1
    return s[best[0]:best[1]] if best_len != float('inf') else ''
'''
    ok, detail = T.score("debug_minwin", f"```python\n{minwin_fixed}```")
    check("debug_minwin fixed version passes", ok, detail)
    minwin_buggy = minwin_fixed.replace(">= v", "> v")
    ok, detail = T.score("debug_minwin", f"```python\n{minwin_buggy}```")
    check("debug_minwin original bug detected", not ok, detail)
    slow = '''
def count_inversions(nums):
    c = 0
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] > nums[j]:
                c += 1
    return c
'''
    ok, detail = T.score("code_inv", f"```python\n{slow}```")
    check("code_inv O(n^2) rejected by time bound", not ok, detail)

    print("\n=== constraint tasks ===")
    sample = build_cn_sample()
    n = len([c for c in sample if c != "\n"])
    print(f"  sample length={n} 的={sample.count('的')}")
    ok, detail = T.score("constraint_cn", sample)
    check("constraint_cn valid sample accepted", ok, detail)
    ok, detail = T.score("constraint_cn", sample + "的")
    check("constraint_cn extra 的 rejected", not ok, detail)
    ok, detail = T.score("constraint_cn", sample.replace("视频", "影像"))
    check("constraint_cn missing 视频 rejected", not ok, detail)
    ok, detail = T.score("constraint_cn", "短")
    check("constraint_cn too short rejected", not ok, detail)

    # find a valid 8-digit palindrome with digit sum 40 divisible by 7
    valid = None
    for half in range(1000, 10000):
        s = str(half) + str(half)[::-1]
        if sum(int(c) for c in s) == 40 and int(s) % 7 == 0:
            valid = s
            break
    print(f"  valid 8-digit palindrome sample = {valid}")
    if valid is None:
        check("constraint_num has a solution", False, "no sample found")
    else:
        ok, detail = T.score("constraint_num", f"推理...\n答案：{valid}")
        check("constraint_num valid accepted", ok, detail)
        bad = str(int(valid) + 7)
        ok, detail = T.score("constraint_num", f"答案：{bad}")
        check("constraint_num invalid rejected", not ok, detail)

    print("\n=== task count ===")
    print(f"  {len(T.TASKS)} tasks: {[t['id'] for t in T.TASKS]}")
    print(f"\n{'ALL SELFTESTS PASSED' if not FAILURES else 'FAILURES: ' + ', '.join(FAILURES)}")
    if FAILURES:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
