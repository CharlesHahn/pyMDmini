"""Velocity Verlet 积分器。

物理（辛算法，保相空间体积）:
    Step 1: v(t+½) = v(t) + ½·a(t)·dt         半步加速
    Step 2: r(t+1) = r(t) + v(t+½)·dt          全步位移
    Step 3: a(t+1) = F(r(t+1))/m               新位置新力
    Step 4: v(t+1) = v(t+½) + ½·a(t+1)·dt     半步校正
"""

import numpy as np
from .forces import compute_forces


def velocity_verlet(system, dt, rcut=None):
    """一步 Velocity Verlet 积分。

    首步调用时（system.step == 0）会先计算当前坐标上的力，
    确保第一步使用 F(t=0)（Particle.f 初始为零）。

    Args:
        system: 模拟系统（读写 particle.r, v, f）
        dt: 时间步长 [ps]
        rcut: 非键截止半径 [nm]，传给 compute_forces
    Returns:
        epot: 新位置的势能 [kJ/mol]
        ekin: 当前步的动能 [kJ/mol]
    """
    # 首步前确保初始力已计算
    if system.step == 0:
        compute_forces(system, rcut)

    # Step 1: 半步加速 v(t+½Δt) = v(t) + ½·a(t)·Δt
    for p in system.particles:
        p.v += 0.5 * p.f / p.mass * dt

    # Step 2: 全步位移 r(t+Δt) = r(t) + v(t+½Δt)·Δt
    for p in system.particles:
        p.r += p.v * dt

    # Step 3: 新位置算新力 a(t+Δt) = F(r(t+Δt))/m
    epot = compute_forces(system, rcut)

    # Step 4: 半步校正 v(t+Δt) = v(t+½Δt) + ½·a(t+Δt)·Δt
    for p in system.particles:
        p.v += 0.5 * p.f / p.mass * dt

    # 计算动能 E_kin = ½·Σm_i·|v_i|²
    ekin = 0.0
    for p in system.particles:
        ekin += 0.5 * p.mass * np.dot(p.v, p.v)

    system.step += 1
    return epot, ekin


def wrap_coordinates(system):
    """将所有粒子折叠回主盒子（仅用于 PBC 系统）。

    物理: r_new[d] = r_old[d] mod box[d]
    必须在 PBC 系统中每步调用，保证坐标在主盒内。
    """
    if system.box is None:
        return
    box = system.box
    for p in system.particles:
        for d in range(3):
            while p.r[d] < 0:
                p.r[d] += box
            while p.r[d] >= box:
                p.r[d] -= box
