"""Shamir secret sharing over Zr: polynomials and Lagrange interpolation.

A gate with threshold ``t`` gets a random polynomial ``q`` of degree ``t - 1``. Its secret is
``q(0)`` and child number ``i`` (1-based) gets the share ``q(i)``. Any ``t`` shares determine
``q`` (and so ``q(0)``). ``t - 1`` shares reveal nothing about ``q(0)``.

All arithmetic is mod the prime ``r``, so division means multiplying by a modular inverse.
"""
from __future__ import annotations

import secrets
from typing import Sequence


def random_poly(constant: int, degree: int, r: int) -> list[int]:
    """Coefficients [a0, a1, ..., a_degree] with a0 = constant and random higher coefficients."""
    if degree < 0:
        raise ValueError("degree must be >= 0")
    return [constant % r] + [secrets.randbelow(r) for _ in range(degree)]


def eval_poly(coeffs: Sequence[int], x: int, r: int) -> int:
    """Horner's rule: a0 + a1 x + a2 x^2 + ... (mod r)."""
    acc = 0
    for a in reversed(coeffs):
        acc = (acc * x + a) % r
    return acc


def lagrange_coeffs(xs: Sequence[int], z: int, r: int) -> list[int]:
    """L_i(z) = Π_{j≠i} (z - x_j) / (x_i - x_j)  mod r, for each x_i in ``xs``.

    Then q(z) = Σ q(x_i) · L_i(z) for any polynomial of degree < len(xs). The x_i must be
    distinct; otherwise x_i - x_j = 0 has no inverse.
    """
    if len(set(x % r for x in xs)) != len(xs):
        raise ValueError("interpolation points must be distinct")
    out = []
    for i, xi in enumerate(xs):
        num, den = 1, 1
        for j, xj in enumerate(xs):
            if i != j:
                num = num * (z - xj) % r
                den = den * (xi - xj) % r
        out.append(num * pow(den, -1, r) % r)
    return out


def interpolate_coeffs(points: Sequence[tuple[int, int]], r: int) -> list[int]:
    """Coefficient form of the unique polynomial of degree < len(points) through ``points``.

    Used by the policy-extension code to build a polynomial that keeps some fixed values, such
    as q(0) and q(index_of_old_root), while its other values are random.
    """
    xs = [p[0] for p in points]
    if len(set(x % r for x in xs)) != len(xs):
        raise ValueError("interpolation points must be distinct")
    n = len(points)
    result = [0] * n
    for i, (xi, yi) in enumerate(points):
        # basis polynomial ℓ_i(x) = Π_{j≠i} (x - x_j)/(x_i - x_j), built coefficient-wise
        basis = [1]
        den = 1
        for j, (xj, _) in enumerate(points):
            if j == i:
                continue
            basis = [((basis[k - 1] if k > 0 else 0) - xj * (basis[k] if k < len(basis) else 0)) % r
                     for k in range(len(basis) + 1)]
            den = den * (xi - xj) % r
        scale = yi * pow(den, -1, r) % r
        for k in range(n):
            result[k] = (result[k] + basis[k] * scale) % r
    return result


def poly_with_constraints(fixed: dict[int, int], degree: int, r: int) -> list[int]:
    """Random polynomial of the given degree that passes through all ``fixed`` points {x: y}.

    Requires len(fixed) <= degree + 1. The missing points are filled with random values at
    fresh x coordinates, which gives a uniformly random polynomial subject to the constraints.
    """
    if len(fixed) > degree + 1:
        raise ValueError("too many constraints for this degree")
    pts = dict((x % r, y % r) for x, y in fixed.items())
    x = 1
    while len(pts) < degree + 1:
        # use large x values so they never collide with child indices 1..n
        cand = (r - x) % r
        if cand not in pts:
            pts[cand] = secrets.randbelow(r)
        x += 1
    return interpolate_coeffs(list(pts.items()), r)
