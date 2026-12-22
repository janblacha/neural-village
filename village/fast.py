"""
The fast version of the villagers' thinking and learning.

It does the same sums as brain.py, but translated to machine code by Numba when the program
starts, and shared out over the processor's cores. brain.py stays the reference:
tools/check_fast_brain.py checks that both give the same results. No villager's result depends
on which core computed it, so the same seed still replays the same history.

If Numba isn't installed, the simulation uses brain.py alone: slower, same villagers.
"""
import os

import numpy as np


def _threads():
    """One per real core. Set the environment variable VILLAGE_THREADS to choose the number
    yourself, for instance 1 when running many worlds side by side."""
    want = os.environ.get("VILLAGE_THREADS", "")
    logical = os.cpu_count() or 1
    if want.isdigit() and int(want) > 0:
        return min(int(want), logical)
    return max(1, min(8, logical // 2))


AVAILABLE = False
if not os.environ.get("VILLAGE_SLOW_BRAIN"):
    try:
        import numba
        from numba import njit, prange, get_thread_id
        AVAILABLE = True
    except ImportError:
        pass


def describe():
    """One line for the start of a run: which version of the brains is in use."""
    if not AVAILABLE:
        return "Brains: plain version (slow; see 'Speed' in README.md)."
    n = _threads()
    return f"Brains: fast version, sharing the work over {n} processor core{'s' if n > 1 else ''}."


if AVAILABLE:
    numba.set_num_threads(_threads())
    F, I32 = np.float32, np.int32
    # 'contract' lets the processor multiply and add in one go. Nothing here may depend on
    # how the work is split up, or the same seed would stop giving the same history.
    quick = dict(cache=True, fastmath={"contract"}, error_model="numpy", boundscheck=False)

    @njit(inline="always", **quick)
    def _tanh(z):
        """tanh as a fraction of two polynomials, accurate to a few units in the 7th digit.
        (the coefficients used by the Eigen library)"""
        x = min(max(z, F(-7.90531110763549805)), F(7.90531110763549805))
        s = x * x
        p = s * F(-2.76076847742355e-16) + F(2.00018790482477e-13)
        p = p * s + F(-8.60467152213735e-11)
        p = p * s + F(5.12229709037114e-08)
        p = p * s + F(1.48572235717979e-05)
        p = p * s + F(6.37261928875436e-04)
        p = p * s + F(4.89352455891786e-03)
        q = s * F(1.19825839466702e-06) + F(1.18534705686654e-04)
        q = q * s + F(2.26843463243900e-03)
        q = q * s + F(4.89352518554385e-03)
        return x * p / q

    @njit(**quick)
    def tanh_all(x):
        for i in range(x.size):
            x[i] = _tanh(x[i])

    @njit(**quick)
    def _unpack_half(src, dst, tmp):
        """compactly stored (half precision) senses -> ordinary numbers"""
        n = src.size
        asfloat = tmp.view(np.float32)
        for i in range(n):
            h = np.uint32(src[i])
            tmp[i] = np.uint32(((h & np.uint32(0x8000)) << np.uint32(16)) | ((h & np.uint32(0x7FFF)) << np.uint32(13)))
        for i in range(n):
            dst[i] = asfloat[i] * F(5.192296858534828e33)      # 2**112 corrects the exponent

    @njit(**quick)
    def _mul(A, B, C, n, m, w):
        """C += A @ B for A (n, m), B (m, w), C (n, w)"""
        m4 = m // 4 * 4
        for i in range(n):
            c = C[i]
            for l in range(0, m4, 4):
                a0, a1, a2, a3 = A[i, l], A[i, l + 1], A[i, l + 2], A[i, l + 3]
                b0, b1, b2, b3 = B[l], B[l + 1], B[l + 2], B[l + 3]
                for j in range(w):
                    c[j] += a0 * b0[j] + a1 * b1[j] + a2 * b2[j] + a3 * b3[j]
            for l in range(m4, m):
                a0, b0 = A[i, l], B[l]
                for j in range(w):
                    c[j] += a0 * b0[j]

    @njit(**quick)
    def _mul_at(A, B, C, n, m, w):
        """C += A.T @ B for A (n, m), B (n, w), C (m, w)"""
        n4 = n // 4 * 4
        for i in range(m):
            c = C[i]
            for l in range(0, n4, 4):
                a0, a1, a2, a3 = A[l, i], A[l + 1, i], A[l + 2, i], A[l + 3, i]
                b0, b1, b2, b3 = B[l], B[l + 1], B[l + 2], B[l + 3]
                for j in range(w):
                    c[j] += a0 * b0[j] + a1 * b1[j] + a2 * b2[j] + a3 * b3[j]
            for l in range(n4, n):
                a0, b0 = A[l, i], B[l]
                for j in range(w):
                    c[j] += a0 * b0[j]

    @njit(**quick)
    def _forward(th, o, x, a1, a2, q, n, I, H1, H2, A):
        """one brain part: senses x -> hidden layers a1, a2 -> how good each option looks, q"""
        W1, b1 = th[o[0]:o[1]].reshape(I, H1), th[o[1]:o[2]]
        W2, b2 = th[o[2]:o[3]].reshape(H1, H2), th[o[3]:o[4]]
        W3, b3 = th[o[4]:o[5]].reshape(H2, A), th[o[5]:o[6]]
        for i in range(n):
            a1[i, :] = b1
        _mul(x, W1, a1, n, I, H1)
        for i in range(n):
            r = a1[i]
            for j in range(H1):
                r[j] = _tanh(r[j])
            a2[i, :] = b2
        _mul(a1, W2, a2, n, H1, H2)
        for i in range(n):
            r = a2[i]
            for j in range(H2):
                r[j] = _tanh(r[j])
            q[i, :] = b3
        _mul(a2, W3, q, n, H2, A)

    @njit(**quick)
    def _values(theta, o, N, I, H1, H2, A, self_mask, slots, obs, out):
        x, a1, a2 = np.empty((1, I), F), np.empty((1, H1), F), np.empty((1, H2), F)
        q = np.empty((1, A), F)
        for e in range(slots.size):
            for part in range(2):
                for i in range(I):
                    x[0, i] = obs[e, i] * (self_mask[i] if part == 0 else F(1.0))
                _forward(theta[part * N + slots[e]], o, x, a1, a2, q, 1, I, H1, H2, A)
                for i in range(A):
                    out[e, i] = q[0, i] if part == 0 else out[e, i] + q[0, i]

    @njit(**quick)
    def _adam(th, tg, m, v, g, scale, lr, ts):
        for i in range(th.size):
            gi = g[i] * scale
            m[i] = F(0.9) * m[i] + F(0.1) * gi
            v[i] = F(0.999) * v[i] + F(0.001) * gi * gi
            th[i] -= lr * m[i] / (np.sqrt(v[i]) + F(1e-8))
            tg[i] += ts * (th[i] - tg[i])

    @njit(**quick)
    def _learn_one(s, ii, jj, w_own, w_watch, lr, sizes, o, br_off, br_n, self_mask, limits,
                   r_obs, r_next, d_obs, r_act, d_act, r_nmask, d_mask, r_rew, r_disc,
                   theta, target, m_, v_, X, A1, A2, Q, QT, DQ, D1, D2, W2t, W3t, g, tmp):
        N, I, H1, H2, A, NB, B = sizes
        surprise, margin, clip, ts = limits
        # what is remembered: own memories | watched moments | where I ended up
        xs, xc = X[0], X[1]
        for b in range(B):
            _unpack_half(r_obs[s, ii[b]], xc[b], tmp)
            _unpack_half(d_obs[s, jj[b]], xc[B + b], tmp)
            _unpack_half(r_next[s, ii[b]], xc[2 * B + b], tmp)
        for b in range(3 * B):        # the SELF part cannot see the senses about children
            for i in range(I):
                xs[b, i] = xc[b, i] * self_mask[i]
        for part in range(2):
            row = part * N + s
            _forward(target[row], o, X[part, 2 * B:], A1[part], A2[part], QT[part], B, I, H1, H2, A)
            _forward(theta[row], o, X[part], A1[part], A2[part], Q[part], 3 * B, I, H1, H2, A)
        DQ[:] = F(0.0)

        g_own, g_watch = F(w_own / B), F(w_watch / B)
        for br in range(NB):
            off, n = br_off[br], br_n[br]
            for b in range(B):
                mem = ii[b]
                # where I ended up: which option of this choice would the whole brain pick there?
                best, top_v = 0, F(-np.inf)
                for i in range(n):
                    qv = Q[0, 2 * B + b, off + i] + Q[1, 2 * B + b, off + i] if r_nmask[s, mem, off + i] else F(-1e9)
                    if qv > top_v:
                        best, top_v = i, qv
                a = off + r_act[s, mem, br]
                for part in range(2):
                    y = r_rew[s, mem, part] + r_disc[s, mem] * QT[part, b, off + best]
                    DQ[part, b, a] = min(max(Q[part, b, a] - y, -surprise), surprise) * g_own
                # watching: make the parent's choice the preferred one in the parent's situation
                if g_watch != F(0.0):
                    dm = jj[b]
                    shown = d_act[s, dm, br]
                    top, top_v = 0, F(-np.inf)
                    for i in range(n):
                        if d_mask[s, dm, off + i]:
                            qv = Q[0, B + b, off + i] + Q[1, B + b, off + i]
                            if i != shown:
                                qv += margin
                        else:
                            qv = F(-1e9)
                        if qv > top_v:
                            top, top_v = i, qv
                    if top != shown:
                        for part in range(2):
                            DQ[part, B + b, off + top] = g_watch
                            DQ[part, B + b, off + shown] = -g_watch

        # only moments that carry a lesson are worked through (the others would only add zeros)
        rows = 2 * B if g_watch != F(0.0) else B
        for part in range(2):
            row = part * N + s
            th = theta[row]
            W2, W3 = th[o[2]:o[3]].reshape(H1, H2), th[o[4]:o[5]].reshape(H2, A)
            for i in range(H1):
                for j in range(H2):
                    W2t[j, i] = W2[i, j]
            for i in range(H2):
                for j in range(A):
                    W3t[j, i] = W3[i, j]
            a1, a2, dq = A1[part], A2[part], DQ[part]
            g[:] = F(0.0)
            D1[:rows] = F(0.0)
            D2[:rows] = F(0.0)
            _mul_at(a2, dq, g[o[4]:o[5]].reshape(H2, A), rows, H2, A)
            _mul(dq, W3t, D2, rows, A, H2)
            for b in range(rows):
                d, t = D2[b], a2[b]
                for i in range(H2):
                    d[i] *= F(1.0) - t[i] * t[i]
            _mul_at(a1, D2, g[o[2]:o[3]].reshape(H1, H2), rows, H1, H2)
            _mul(D2, W2t, D1, rows, H2, H1)
            for b in range(rows):
                d, t = D1[b], a1[b]
                for i in range(H1):
                    d[i] *= F(1.0) - t[i] * t[i]
            _mul_at(X[part], D1, g[o[0]:o[1]].reshape(I, H1), rows, I, H1)
            gb1, gb2, gb3 = g[o[1]:o[2]], g[o[3]:o[4]], g[o[5]:o[6]]
            for b in range(rows):
                for i in range(H1):
                    gb1[i] += D1[b, i]
                for i in range(H2):
                    gb2[i] += D2[b, i]
                for i in range(A):
                    gb3[i] += dq[b, i]
            total = 0.0
            for i in range(g.size):
                total += np.float64(g[i]) * np.float64(g[i])
            scale = min(F(1.0), clip / (F(np.sqrt(total)) + F(1e-8)))
            _adam(th, target[row], m_[row], v_[row], g, scale, F(lr), ts)

    def _learn_all(slots, ii, jj, w_own, w_watch, lr, sizes, o, br_off, br_n, self_mask, limits, mem, net, work):
        for e in prange(slots.size):
            t = get_thread_id()
            _learn_one(slots[e], ii[e], jj[e], w_own[e], w_watch[e], lr[e], sizes, o, br_off, br_n, self_mask, limits,
                       mem[0], mem[1], mem[2], mem[3], mem[4], mem[5], mem[6], mem[7], mem[8],
                       net[0], net[1], net[2], net[3],
                       work[0][t], work[1][t], work[2][t], work[3][t], work[4][t], work[5][t], work[6][t], work[7][t],
                       work[8][t], work[9][t], work[10][t], work[11][t])

    _learn_shared = njit(parallel=True, **quick)(_learn_all)


class FastBrains:
    """Hands one set of brains (see brain.py) to the fast code, which works on them in place."""

    def __init__(self, b):
        net, cfg = b.net, b.cfg
        h1, h2 = net.layout[1][0], net.layout[3][0]
        B, I, A = cfg.BATCH, b.I, b.A
        self.sizes = (b.N, I, h1, h2, A, b.NB, B)
        self.o = np.cumsum([0] + net.sizes).astype(np.int64)
        self.off, self.n = np.array(b.offsets, np.int64), np.array(b.branches, np.int64)
        self.mask = b.self_mask
        self.limits = tuple(np.float32(x) for x in (cfg.SURPRISE_LIMIT, cfg.IMITATION_MARGIN, cfg.GRAD_CLIP,
                                                    cfg.TARGET_SMOOTHING))
        u16 = np.uint16
        self.mem = (b.r_obs.view(u16), b.r_next.view(u16), b.d_obs.view(u16), b.r_act, b.d_act,
                    b.r_nmask, b.d_mask, b.r_rew, b.r_disc)
        self.net = (net.theta, net.target, net.m, net.v)
        T, f = numba.get_num_threads(), np.float32
        self.work = tuple(np.zeros((T,) + s, t) for s, t in (
            ((2, 3 * B, I), f), ((2, 3 * B, h1), f), ((2, 3 * B, h2), f), ((2, 3 * B, A), f), ((2, B, A), f),
            ((2, 2 * B, A), f), ((2 * B, h1), f), ((2 * B, h2), f), ((h2, h1), f), ((A, h2), f),
            ((int(self.o[-1]),), f), ((I,), np.uint32)))

    def values(self, slots, obs):
        N, I, h1, h2, A = self.sizes[:5]
        out = np.empty((len(slots), A), np.float32)
        _values(self.net[0], self.o, N, I, h1, h2, A, self.mask, slots, obs, out)
        return out

    def learn(self, slots, ii, jj, w_own, w_watch, lr):
        _learn_shared(slots, ii, jj, w_own, w_watch, lr, self.sizes, self.o, self.off, self.n, self.mask,
                      self.limits, self.mem, self.net, self.work)
