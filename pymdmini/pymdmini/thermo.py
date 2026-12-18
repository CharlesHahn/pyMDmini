"""控温、控压、温度/压力计算。

物理常数:
    k_B = 0.008314462618 kJ/(mol·K)
    能量均分: ⟨E_kin⟩ = (N_f/2)·k_B·T

Berendsen 弱耦合方法:
    恒温器: λ = √[1 + (dt/τ)·(T₀/T - 1)]
    恒压器: μ = [1 - (β·dt/τ_P)·(P₀ - P)]^(1/3)
"""

import numpy as np

K_B = 0.008314462618  # Boltzmann 常数 [kJ/(mol·K)]
BAR_CONV = 16.6054    # 1 kJ/(mol·nm³) = 16.6054 bar


def kinetic_energy(system):
    """计算总动能 E_kin = ½·Σm_i·|v_i|² [kJ/mol]。"""
    ekin = 0.0
    for p in system.particles:
        ekin += 0.5 * p.mass * np.dot(p.v, p.v)
    return ekin


def temperature(system):
    """由动能计算即时温度 [K]。

    公式: T = 2·E_kin / (N_f·k_B)
    N_f = 3N - 3（去除整体平动自由度）

    Args:
        system: 模拟系统
    Returns:
        T: 温度 [K], 粒子数 ≤1 时返回 0
    """
    N = system.natoms
    if N <= 1:
        return 0.0
    N_f = 3 * N - 3
    ekin = kinetic_energy(system)
    return 2.0 * ekin / (N_f * K_B)


def berendsen_thermostat(system, T_target, tau, dt):
    """Berendsen 弱耦合恒温器。

    公式: λ = √[1 + (dt/τ)·(T₀/T - 1)]
    所有速度乘以 λ 以逼近目标温度。

    Args:
        system: 模拟系统（读写 particle.v）
        T_target: 目标温度 [K]
        tau: 耦合时间常数 [ps]（典型值 0.1-0.5）
        dt: 时间步长 [ps]
    """
    T = temperature(system)
    if T < 1e-10:
        return

    lam = np.sqrt(1.0 + (dt / tau) * (T_target / T - 1.0))
    for p in system.particles:
        p.v *= lam


def pressure_from_virial(system, T, box):
    """由维里定理计算压力 [bar]。

    公式: P = (N·k_B·T + W/3) / V
    其中 W = system.virial 是 compute_forces 中累加的维里
    Σ r_ij·F_ij [kJ/mol]（包含非键对及键/角/二面角/improper 贡献）。

    Args:
        system: 模拟系统（读取 natoms 与 virial）
        T: 当前温度 [K]
        box: 盒子边长 [nm]
    Returns:
        P: 压力 [bar]
    """
    V = box ** 3
    if V < 1e-30:
        return 0.0
    N = system.natoms
    virial = getattr(system, "virial", 0.0)
    P = (N * K_B * T + virial / 3.0) / V
    return P * BAR_CONV


def berendsen_barostat(system, P_target, tau_P, dt, beta=4.5e-5):
    """Berendsen 各向同性压控。

    公式: μ = [1 - (β·dt/τ_P)·(P₀ - P)]^(1/3)
    缩放所有坐标和盒子边长。

    Args:
        system: 模拟系统（读写 particle.r 和 system.box）
        P_target: 目标压力 [bar]
        tau_P: 压控耦合时间常数 [ps]
        dt: 时间步长 [ps]
        beta: 等温压缩率 [bar⁻¹]（水 300K: ~4.5×10⁻⁵，见勘误2）
    """
    T = temperature(system)
    P = pressure_from_virial(system, T, system.box)

    mu = (1.0 - beta * (dt / tau_P) * (P_target - P)) ** (1.0 / 3.0)
    mu = np.clip(mu, 0.99, 1.01)  # 每步最大缩放 ±1%

    # 缩放坐标（以盒子中心为原点）
    center = system.box / 2.0
    for p in system.particles:
        p.r = center + (p.r - center) * mu

    # 缩放盒子
    system.box *= mu


def maxwell_boltzmann_velocities(system, T, seed=None):
    """为系统分配 Maxwell-Boltzmann 速度分布。

    公式: P(v_i) ∝ exp(-m_i·v_i²/(2k_BT))
    v_i,d ∼ N(0, √(k_BT/m_i))
    然后减去质心速度，使整体动量为零。

    Args:
        system: 模拟系统（读写 particle.v）
        T: 温度 [K]
        seed: 随机种子（可选，用于复现）
    """
    if seed is not None:
        np.random.seed(seed)
    for p in system.particles:
        sigma = np.sqrt(K_B * T / p.mass)
        p.v = np.random.normal(0, sigma, 3)

    total_mass = sum(p.mass for p in system.particles)
    v_cm = np.zeros(3)
    for p in system.particles:
        v_cm += p.mass * p.v / total_mass
    for p in system.particles:
        p.v -= v_cm
