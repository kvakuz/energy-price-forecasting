"""Day-ahead battery schedule as a linear programme.

The battery is a price taker on the day-ahead market. At the gate closure (D-1 12:00) it
commits a schedule for all periods of day D, and is then paid the actual clearing prices.

Decision variables per period t (length ``dt`` hours):
``c_t`` charging power, ``d_t`` discharging power (MW), ``s_t`` state of charge (MWh).

    s_t = s_{t-1} + eta_c * c_t * dt - d_t * dt / eta_d
    0 <= c_t, d_t <= P,    0 <= s_t <= E,    s_start = s_end = E * soc0

Profit in scenario k: sum_t p_tk (d_t - c_t) dt - cost * sum_t d_t dt.

* one price vector (deterministic): maximise the profit for that vector;
* several scenarios: maximise (1 - lam) * E[profit] + lam * CVaR_alpha[profit], the standard
  risk-averse formulation (Rockafellar & Uryasev 2000). With ``lam = 0`` this is the
  risk-neutral stochastic programme, which, because profit is linear in prices, equals the
  deterministic problem on the *mean* scenario.

A fixed start/end state of charge makes every day an independent problem.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.optimize import linprog


@dataclass(frozen=True)
class Battery:
    power_mw: float = 1.0
    energy_mwh: float = 2.0
    eta_charge: float = 0.94  # round trip 0.94^2 ~ 0.88 (typical Li-ion incl. inverter)
    eta_discharge: float = 0.94
    soc0: float = 0.5  # start and end of every day at 50% state of charge
    cost_pln_mwh: float = 40.0  # degradation cost per MWh discharged


@dataclass
class Schedule:
    charge: np.ndarray
    discharge: np.ndarray
    soc: np.ndarray

    @property
    def net(self) -> np.ndarray:
        """Energy sold to the grid per period, MW (negative = bought)."""
        return self.discharge - self.charge


def profit(sched: Schedule, prices: np.ndarray, battery: Battery, dt: float = 0.25) -> float:
    """Realised profit (PLN) of a committed schedule at the given prices."""
    return float(
        np.sum(np.asarray(prices) * sched.net) * dt
        - battery.cost_pln_mwh * sched.discharge.sum() * dt
    )


def optimise(
    prices: np.ndarray,
    battery: Battery = Battery(),
    dt: float = 0.25,
    lam: float = 0.0,
    alpha: float = 0.1,
) -> Schedule:
    """``prices``: shape (T,) for one forecast or (T, K) for K equally likely scenarios."""
    P = np.asarray(prices, float)
    if P.ndim == 1:
        P = P[:, None]
    T, K = P.shape
    b = battery
    risk = lam > 0 and K > 1
    n = 3 * T + (1 + K if risk else 0)  # c, d, s, [eta, z_1..z_K]
    ic, id_, is_ = np.arange(T), T + np.arange(T), 2 * T + np.arange(T)

    # Objective (linprog minimises): -(1 - lam) * mean profit  [- lam * CVaR]
    w = 1.0 - lam if risk else 1.0
    mean_p = P.mean(axis=1)
    cost = np.zeros(n)
    cost[ic] = w * mean_p * dt
    cost[id_] = -w * (mean_p - b.cost_pln_mwh) * dt

    # State of charge dynamics (equalities).
    rows, cols, vals = [], [], []
    for t in range(T):
        rows += [t, t, t]
        cols += [is_[t], ic[t], id_[t]]
        vals += [1.0, -b.eta_charge * dt, dt / b.eta_discharge]
        if t > 0:
            rows.append(t)
            cols.append(is_[t - 1])
            vals.append(-1.0)
    s0 = b.energy_mwh * b.soc0
    A_eq = sparse.coo_matrix((vals, (rows, cols)), shape=(T + 1, n)).tolil()
    A_eq[T, is_[T - 1]] = 1.0
    b_eq = np.zeros(T + 1)
    b_eq[0] = s0
    b_eq[T] = s0

    A_ub, b_ub = None, None
    if risk:
        i_eta, iz = 3 * T, 3 * T + 1 + np.arange(K)
        cost[i_eta] = -lam
        cost[iz] = lam / (alpha * K)
        # eta - profit_k - z_k <= 0
        A = sparse.lil_matrix((K, n))
        for k in range(K):
            A[k, ic] = P[:, k] * dt
            A[k, id_] = -(P[:, k] - b.cost_pln_mwh) * dt
            A[k, i_eta] = 1.0
            A[k, iz[k]] = -1.0
        A_ub, b_ub = A.tocsr(), np.zeros(K)

    bounds = [(0, b.power_mw)] * (2 * T) + [(0, b.energy_mwh)] * T
    if risk:
        bounds += [(None, None)] + [(0, None)] * K
    res = linprog(
        cost, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq.tocsr(), b_eq=b_eq, bounds=bounds, method="highs"
    )
    if not res.success:
        raise RuntimeError(f"battery LP failed: {res.message}")
    x = res.x
    return Schedule(charge=x[ic], discharge=x[id_], soc=x[is_])
