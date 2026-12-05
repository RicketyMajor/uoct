"""MCLP con p cámaras (Church y ReVelle, 1974): voraz, exacto, lexicográfico y curva f*(B).
Los MILP se resuelven con HiGHS (highspy) a través de la interfaz appsi de Pyomo."""
import time

import pyomo.environ as pyo
from pyomo.contrib.appsi.base import TerminationCondition
from pyomo.contrib.appsi.solvers import Highs

from .cobertura import cobertura, cubre_desde


def voraz(N, w, F, p):
    """Agrega de a una la ubicación que más cobertura nueva aporta.
    Garantía: al menos 1 − 1/e ≈ 63 % del óptimo (Nemhauser, Wolsey y Fisher, 1978)."""
    cubre = cubre_desde(N)
    X, cubiertos = [], set()
    for _ in range(min(p, len(F))):
        j = max((j for j in F if j not in X), key=lambda j: sum(w[i] for i in cubre.get(j, set()) - cubiertos))
        X.append(j)
        cubiertos |= cubre.get(j, set())
    return X


def _modelo(N, w, F, p):
    m = pyo.ConcreteModel()
    m.x = pyo.Var(F, domain=pyo.Binary)                  # x_j = 1: cámara en j
    m.y = pyo.Var(list(N), bounds=(0, 1))                # y_i = 1: cruce i cubierto
    m.cob = pyo.Constraint(list(N), rule=lambda m, i: m.y[i] <= sum(m.x[j] for j in N[i]))
    m.p = pyo.Constraint(expr=sum(m.x[j] for j in F) <= p)
    m.f = pyo.Expression(expr=sum(w[i] * m.y[i] for i in N))
    return m


def _resolver(m, limite=None, info=None):
    """HiGHS con gap 0 (el óptimo exacto). Con `limite` (s) puede cortar antes: entonces
    devuelve la mejor solución encontrada e informa el gap que quedó."""
    opt = Highs()
    opt.config.mip_gap = 0                               # óptimo exacto, no a un 0,01 %
    opt.config.load_solution = False
    if limite is not None:
        opt.config.time_limit = limite
    t0 = time.perf_counter()
    res = opt.solve(m)
    seg = time.perf_counter() - t0
    if res.best_feasible_objective is None:
        raise RuntimeError(f"HiGHS no encontró solución factible ({res.termination_condition})")
    res.solution_loader.load_vars()
    mejor, cota = res.best_feasible_objective, res.best_objective_bound
    gap = abs(cota - mejor) / max(abs(mejor), 1e-9)
    if info is not None:
        info.update(segundos=seg, gap=gap, optimo=res.termination_condition == TerminationCondition.optimal)
    return {j for j in m.x if pyo.value(m.x[j]) > 0.5}


def exacto(N, w, F, p, C=(), B=None, limite=None, info=None):
    """Óptimo del MCLP. Con B, a lo más B ubicaciones fuera de C (los traslados).
    Σ x_j ≤ p y no = p: la cobertura no baja al agregar cámaras, y con B = 0 el modelo
    sigue factible aunque C tenga dos cámaras en un mismo cruce.
    `info` (dict) se llena con los segundos, el gap y si se probó el óptimo."""
    m = _modelo(N, w, F, p)
    if B is not None:
        fuera = [j for j in F if j not in set(C)]
        m.B = pyo.Constraint(expr=sum(m.x[j] for j in fuera) <= B)
    m.obj = pyo.Objective(expr=m.f, sense=pyo.maximize)
    X = _resolver(m, limite, info)
    return X, cobertura(X, N, w)


def lexicografico(N, w, F, p, C, alfa=1.0, limite=None, info=None):
    """Primero la máxima cobertura f*; entre las soluciones con f ≥ alfa·f*, la que conserva más
    ubicaciones de C. Es el orden lexicográfico del coaching (▶ 15:26–17:31), resuelto en
    dos fases en vez de ponderar por una cota: el mismo orden, sin errores numéricos con
    pesos reales. Con alfa < 1, cuánto se ahorra en traslados cediendo cobertura (KS).
    `limite` vale para cada fase; `info` se llena con {"fase1": …, "fase2": …}."""
    i1, i2 = {}, {}
    _, fstar = exacto(N, w, F, p, limite=limite, info=i1)
    m = _modelo(N, w, F, p)
    m.piso = pyo.Constraint(expr=m.f >= alfa * fstar - 1e-6 * max(1.0, fstar))
    m.obj = pyo.Objective(expr=sum(m.x[j] for j in F if j in set(C)), sense=pyo.maximize)
    X = _resolver(m, limite, i2)
    if info is not None:
        info.update(fase1=i1, fase2=i2)
    return X, cobertura(X, N, w), len(X & set(C))


def curva_B(N, w, F, p, C, Bmax, limite=None, info=None):
    """f*(B) para B = 0..Bmax: la mejor cobertura con a lo más B ubicaciones nuevas.
    `info` suma los segundos de los Bmax + 1 MILP, guarda el mayor gap y si todos son óptimos."""
    curva, infos = [], []
    for B in range(Bmax + 1):
        infos.append({})
        curva.append((B, exacto(N, w, F, p, C, B, limite, infos[-1])[1]))
    if info is not None:
        info.update(segundos=sum(i["segundos"] for i in infos), gap=max(i["gap"] for i in infos),
                    optimo=all(i["optimo"] for i in infos), n=len(infos), max=max(i["segundos"] for i in infos))
    return curva
