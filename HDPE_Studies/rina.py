"""RINA Workboats 2025, Part B, Ch 5 Sec 3 [2.1.4–6], ordinary HDPE plating.

Local checks per pressure case. See RULES.md for scope, assumptions and exclusions.
No vessel pressure, stock size selection, panel FEM, or approval is implied.
"""
from math import isclose, isfinite, sqrt


def _positive(key, x):
    if not isinstance(x, bool):
        try:
            value = float(x)
            if isfinite(value) and value > 0:
                return value
        except (TypeError, ValueError, OverflowError):
            pass
    raise ValueError(f"{key} must be finite and positive")


def calculate(zone, length_mm, spacing_mm, p_kpa, *, E=950., Reh=22., slamming=False):
    """Return thickness demands in mm for one load case, E and Reh in MPa.

    length_mm is stiffener span, spacing_mm is stiffener pitch. Do not swap.
    Bottom: compare separate sea and, if applicable, impact results by maximum.
    Side: sea pressure only. deflection_mm is a thickness, not displacement.
    """
    if zone not in ('bottom', 'side'):
        raise ValueError("zone must be 'bottom' or 'side'")
    if not isinstance(slamming, bool) or (slamming and zone != 'bottom'):
        raise ValueError("slamming must be bool and is only supported for bottom")

    try:
        result = _size(_positive('length_mm', length_mm), _positive('spacing_mm', spacing_mm),
                       _positive('p_kpa', p_kpa), _positive('E', E), _positive('Reh', Reh), slamming)
    except ArithmeticError as exc:
        raise ValueError('Check the RINA dimensions, pressure and material units.') from exc
    if any(isinstance(v, float) and (not isfinite(v) or v <= 0.) for v in result.values()):
        raise ValueError('Check the RINA dimensions, pressure and material units.')
    return result


def _size(length_mm, spacing_mm, p_kpa, E, Reh, slamming):
    # Ch 3 Sec 2 [2.2, 2.6.1, 2.6.3, 2.6.5] and Ch 5 Sec 3 [2.1.6].
    s = spacing_mm
    ratio = length_mm / s
    mu_sq = 1.1 - 0.5 / ratio
    if mu_sq <= 0:
        raise ValueError("Check span and pitch. The RINA strength factor is nonpositive.")
    mu = min(1., sqrt(mu_sq))
    sigma = Reh / (1.45 if slamming else 1.60)
    strength = 22.4 * mu * (s / 1000.) * sqrt(p_kpa / sigma)

    # Fixed edges, unit width, I = t**3 / 12 per mm, p in N/mm².
    mu2 = (0.475 if ratio <= 1 else 1. if ratio >= 2 else
           1. - 2.1 * (1. - ratio / 2.)**2)
    limit = 0.025 * s
    p_mpa = p_kpa / 1000.
    by_deflection = s * (mu2 * p_mpa / (32. * 0.025 * E))**(1. / 3.)
    t = max(strength, by_deflection)
    f = mu2 * p_mpa * s**4 / (384. * E * t**3 / 12.)
    return {
        'thickness_mm': t,
        'strength_mm': strength,
        'minimum_mm': None,  # Ch 5 [2.1.4] does not import aluminium [2.3].
        'deflection_mm': by_deflection,
        'governing': 'strength' if strength >= by_deflection else 'deflection',
        'case': 'slamming' if slamming else 'sea',
        'sigma_allow_mpa': sigma, 'mu': mu, 'mu2': mu2,
        'deflection_limit_mm': limit, 'f_at_required_t_mm': f,
    }


def test_rina():
    """Arithmetic and unit tests, independent of any FEM or material test."""
    def check(a, b):
        if not isclose(a, b, rel_tol=1e-9, abs_tol=1e-12):
            raise AssertionError((a, b))

    sample = calculate('bottom', 600, 400, 20)
    check(sample['sigma_allow_mpa'], 13.75)
    check(sample['strength_mm'], 9.461825821626)
    check(sample['deflection_mm'], 11.352645193888)
    check(sample['thickness_mm'], 11.352645193888)
    check(sample['f_at_required_t_mm'], 10.)
    check(calculate('bottom', 600, 400, 20, slamming=True)['strength_mm'], 9.007389828088)
    for r, k in ((0.95, 0.475), (1, 0.475), (1.5, 0.86875), (2, 1.), (6, 1.)):
        check(calculate('side', 400*r, 400, 20)['mu2'], k)
    check(calculate('side', 2400, 400, 20)['mu'], 1.)
    high = calculate('bottom', 600, 400, 180, slamming=True)
    check(high['thickness_mm'], 3.*9.007389828088)
    if high['f_at_required_t_mm'] >= high['deflection_limit_mm']:
        raise AssertionError('high-pressure case should be strength-controlled')
    for args, slam in [(('side', 600, 400, 20), True), (('bottom', 600, 400, 0), False),
                       (('side', 600, 400, float('nan')), False), (('side', 10, 400, 20), False)]:
        try:
            calculate(*args, slamming=slam)
        except ValueError:
            continue
        raise AssertionError('invalid case accepted')


if __name__ == '__main__':
    test_rina()
    print('RINA arithmetic tests OK')
