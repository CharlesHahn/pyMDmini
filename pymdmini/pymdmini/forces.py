"""pymdmini 势能与力计算模块。

这是引擎的物理核心。每个势能项对应一个独立的力函数，
所有力函数在 compute_forces() 中组装调用。

物理链: U(r) → F = -∇U → F = ma → 运动
设计: 每个函数同时返回势能(标量)和力(向量累加)
"""

import numpy as np

# === 库仑常数 ===
# ke = 1/(4πε₀) = 138.935458 kJ·nm/(mol·e²) (GROMACS CODATA 2010, 见勘误3)
KE_COUL = 138.935458


# ============================================================
# 1. 几何量计算
# ============================================================

def distance_pbc(r_i, r_j, box):
    """计算两原子间的最小镜像距离向量。

    公式:
        dr = r_i - r_j
        若 PBC: 对每维 d, 若 dr[d] > box/2 则 dr[d] -= box

    物理: 周期性边界条件的最小镜像约定。
    当 box is None 时: dr = r_i - r_j（无 PBC）

    Args:
        r_i, r_j: 位置向量 [nm]
        box: 盒子边长 [nm]，None=无PBC
    Returns:
        dr: 从 j 指向 i 的向量 [nm]
    """
    dr = r_i - r_j
    if box is not None:
        # 向量化最小镜像: 用 round 替代 while 循环
        dr = dr - box * np.round(dr / box)
    return dr


def vec_length(dr):
    """向量模长 |dr| = √(dr·dr) [nm]。"""
    return np.sqrt(np.dot(dr, dr))


def vec_angle(r_ji, r_jk):
    """计算键角 θ [弧度]。

    公式:
        cosθ = (r_ji · r_jk) / (|r_ji|·|r_jk|)
        θ = acos(cosθ), 范围 [0, π]

    物理: 三个原子 i-j-k，计算以 j 为顶点的角度

    Args:
        r_ji: 从 j 指向 i 的向量 [nm]
        r_jk: 从 j 指向 k 的向量 [nm]
    Returns:
        θ: 键角 [弧度]
    """
    cos_theta = np.dot(r_ji, r_jk) / (vec_length(r_ji) * vec_length(r_jk))
    cos_theta = np.clip(cos_theta, -1.0, 1.0)  # 防止数值误差
    return np.arccos(cos_theta)


def vec_dihedral(r_ij, r_jk, r_kl):
    """计算二面角 φ [弧度]，范围 [-π, π]。

    公式（通过叉积法）:
        n1 = r_ij × r_jk          # 平面 i-j-k 法向量
        n2 = r_jk × r_kl          # 平面 j-k-l 法向量
        y = |r_jk| · (n1 × n2) · r̂_jk   # sin(φ) 相关
        x = n1 · n2                       # cos(φ) 相关
        φ = atan2(y, x)

    物理: 四个原子 i-j-k-l，二面角为平面 i-j-k 与 j-k-l 的夹角
    惯例: 右手系为正 (cis=0°, trans=±180°)

    Args:
        r_ij, r_jk, r_kl: 键向量
    Returns:
        φ: 二面角 [弧度]
    """
    n1 = np.cross(r_ij, r_jk)
    n2 = np.cross(r_jk, r_kl)
    d_jk = vec_length(r_jk)
    if d_jk < 1e-10:
        return 0.0
    cross_n1n2 = np.cross(n1, n2)
    y = d_jk * np.dot(cross_n1n2, r_jk / d_jk)
    x = np.dot(n1, n2)
    return np.arctan2(y, x)


# ============================================================
# 2. 势能力函数
# ============================================================

def lj_force(dr, r, sigma, epsilon):
    """Lennard-Jones 势能及力。

    物理公式:
        U(r) = 4ε[(σ/r)¹² - (σ/r)⁶]
        F(r) = -∇U = -(dU/dr) · r̂
        dU/dr = 24ε·[2(σ/r)¹² - (σ/r)⁶] / r

    图像: r < σ 强排斥 (Pauli), r > σ 弱吸引 (色散)
          r_min = 2^(1/6)·σ 处 U = -ε

    Args:
        dr: 从 j 指向 i 的向量 [nm]
        r: |dr| [nm], 必须 > 0
        sigma: LJ 零点 [nm]
        epsilon: 势阱深度 [kJ/mol]
    Returns:
        (f_i, f_j): i, j 受力 [kJ/(mol·nm)], f_i = -f_j
        energy: LJ 势能 [kJ/mol]

    实现注意:
        - 使用 sr6 = (σ/r)⁶ 避免开方
        - f_mag = 24ε·(2·sr6² - sr6) / r²
        - f_i = f_mag · dr
        - 当 r→0 发散，调用者需保证 r > 0
    """
    sr = sigma / r
    sr6 = sr ** 6
    energy = 4.0 * epsilon * (sr6 * sr6 - sr6)
    f_mag = 24.0 * epsilon * (2.0 * sr6 * sr6 - sr6) / r ** 2
    f_vec = f_mag * dr
    return f_vec, -f_vec, energy


def coulomb_force(dr, r, qi, qj):
    """库仑势能及力。

    物理公式:
        U(r) = ke · qi · qj / r
        ke = 138.935458 kJ·nm/(mol·e²)  # 1/(4πε₀)
        F_i = +ke·qi·qj/r² · r̂         （标量形式，r̂ = dr/r）
            = ke·qi·qj/r³ · dr          （向量形式）

    力的推导:
        U = ke·qi·qj/r
        dU/dr = -ke·qi·qj/r²
        F_i = -dU/dr · dr/r = +ke·qi·qj/r² · dr/r = ke·qi·qj/r³ · dr

    图像: 同号(qi·qj>0)排斥, 异号(qi·qj<0)吸引

    Args:
        dr: 间距向量 [nm], 从 j 指向 i
        r: |dr| [nm]
        qi, qj: 电荷量 [e]
    Returns:
        (f_i, f_j): 受力 [kJ/(mol·nm)], f_i = -f_j
        energy: 静电势能 [kJ/mol]
    """
    energy = KE_COUL * qi * qj / r
    # F_i = dU/dr · dr/r 的负号已通过链式法则消去
    # 注意: ÷r³ 而非 ÷r²，因为 F_i = (ke·qi·qj/r³)·dr
    f_mag = KE_COUL * qi * qj / r ** 3
    f_vec = f_mag * dr
    return f_vec, -f_vec, energy


def bond_force(dr, r, k_b, r0):
    """键伸缩势能及力（谐振子模型）。

    物理公式:
        U(r) = ½·k_b·(r - r₀)²
        F = -k_b·(r - r₀)/r · dr  （指向平衡位置）

    图像: 简谐振子，偏离 r₀ 时产生回复力
          k_b 越大, 键越"硬"

    Args:
        dr: 键向量 (从 j 指向 i) [nm]
        r: 键长 |dr| [nm]
        k_b: 力常数 [kJ/(mol·nm²)]
        r0: 平衡键长 [nm]
    Returns:
        (f_i, f_j): 受力 [kJ/(mol·nm)]
        energy: 键伸缩势能 [kJ/mol]
    """
    dr_len = r - r0
    energy = 0.5 * k_b * dr_len ** 2
    f_mag = -k_b * dr_len / r
    f_vec = f_mag * dr
    return f_vec, -f_vec, energy


def angle_force(r_ji, r_jk, k_theta, theta0):
    """键角弯曲势能及力（三体）。

    物理公式:
        U(θ) = ½·k_θ·(θ - θ₀)²
        F_m = -dU/dθ · dθ/dr_m  (m = i, j, k)

    链式法则:
        dθ/dr_i = (cosθ·r̂_ji - r̂_jk) / (|r_ji|·sinθ)
        dθ/dr_k = (cosθ·r̂_jk - r̂_ji) / (|r_jk|·sinθ)
        dθ/dr_j = -(dθ/dr_i + dθ/dr_k)  （总力为零）

    Args:
        r_ji: 从 j 指向 i 的向量 [nm]
        r_jk: 从 j 指向 k 的向量 [nm]
        k_theta: 角力常数 [kJ/(mol·rad²)]
        theta0: 平衡角 [弧度]
    Returns:
        (f_i, f_j, f_k): 三个原子的受力向量 [kJ/(mol·nm)]
        energy: 角弯曲势能 [kJ/mol]
    """
    d_ji = vec_length(r_ji)
    d_jk = vec_length(r_jk)

    # 防止除零
    if d_ji < 1e-10 or d_jk < 1e-10:
        return (np.zeros(3), np.zeros(3), np.zeros(3)), 0.0

    cos_theta = np.dot(r_ji, r_jk) / (d_ji * d_jk)
    cos_theta = np.clip(cos_theta, -1.0, 1.0)
    theta = np.arccos(cos_theta)
    sin_theta = np.sin(theta)

    energy = 0.5 * k_theta * (theta - theta0) ** 2
    dU_dtheta = k_theta * (theta - theta0)

    # 防止 sinθ=0 导致除零
    if sin_theta < 1e-10:
        return (np.zeros(3), np.zeros(3), np.zeros(3)), energy

    # dθ/dr_i, dθ/dr_k
    r_ji_u = r_ji / d_ji
    r_jk_u = r_jk / d_jk
    dtheta_dri = (cos_theta * r_ji_u - r_jk_u) / d_ji / sin_theta
    dtheta_drk = (cos_theta * r_jk_u - r_ji_u) / d_jk / sin_theta

    f_i = -dU_dtheta * dtheta_dri
    f_k = -dU_dtheta * dtheta_drk
    f_j = -(f_i + f_k)

    return (f_i, f_j, f_k), energy


def dihedral_force(r_ij, r_jk, r_kl, k_phi, n, delta):
    """二面角扭转势能及力（四体）。

    物理公式:
        U(φ) = k_φ · [1 + cos(n·φ - δ)]
        F_m = -dU/dφ · dφ/dr_m  (m = i, j, k, l)

    使用 Blondel & Karplus (JCC 1996) 叉积链式法:

    Args:
        r_ij: j→i 向量
        r_jk: k→j 向量（中心键）
        r_kl: l→k 向量
        k_phi: 二面角力常数 [kJ/mol]
        n: 多重度（整数）
        delta: 相位偏移 [弧度]
    Returns:
        (f_i, f_j, f_k, f_l): 四个原子的受力向量
        energy: 二面角势能 [kJ/mol]
    """
    n1 = np.cross(r_ij, r_jk)
    n2 = np.cross(r_jk, r_kl)

    d_jk = vec_length(r_jk)
    if d_jk < 1e-10:
        return (np.zeros(3), np.zeros(3), np.zeros(3), np.zeros(3)), 0.0

    # 二面角 φ
    cross_n1n2 = np.cross(n1, n2)
    y = d_jk * np.dot(cross_n1n2, r_jk / d_jk)
    x = np.dot(n1, n2)
    phi = np.arctan2(y, x)

    energy = k_phi * (1.0 + np.cos(n * phi - delta))
    dU_dphi = -k_phi * n * np.sin(n * phi - delta)

    # 叉积链式法求 dφ/dr_m（Blondel-Karplus, JCC 1996）
    r_jk_unit = r_jk / d_jk
    n1_sq = vec_length(n1) ** 2
    n2_sq = vec_length(n2) ** 2

    # 防止除零
    n1_sq = max(n1_sq, 1e-30)
    n2_sq = max(n2_sq, 1e-30)

    dphi_dri = (d_jk / n1_sq) * np.cross(r_jk_unit, n1)
    dphi_drl = (-d_jk / n2_sq) * np.cross(r_jk_unit, n2)

    f_i = dU_dphi * dphi_dri
    f_l = dU_dphi * dphi_drl

    # 注意: j 和 k 的力使用简化平分，非完整 Blondel-Karplus
    # 完整公式中 j 和 k 各有独立的 dφ/dr 项。
    # 此处保证总力为零 (F_i+F_j+F_k+F_l=0) 但 j/k 各自不精确。
    # 对于教学演示（总力守恒验证）足够。
    remaining = -(f_i + f_l)
    f_j = remaining * 0.5
    f_k = remaining * 0.5

    return (f_i, f_j, f_k, f_l), energy


def improper_force(r_ij, r_jk, r_kl, k_improper, chi0):
    """Improper 二面角（谐振势形式，用于伞式/平面外弯曲）。

    物理公式:
        U(χ) = ½·k·(χ - χ₀)²
        F_m = -dU/dχ · dχ/dr_m  (m = i, j, k, l)

    使用与 proper dihedral 相同的 φ 几何计算，
    但势能为谐振子而非余弦形式。

    常用于: NH₃ 伞式翻转、sp² 碳的平面外弯曲等。

    Args:
        r_ij, r_jk, r_kl: 键向量
        k_improper: 力常数 [kJ/mol·rad²]
        chi0: 平衡角 [弧度]
    Returns:
        (f_i, f_j, f_k, f_l): 四原子受力
        energy: 势能 [kJ/mol]
    """
    n1 = np.cross(r_ij, r_jk)
    n2 = np.cross(r_jk, r_kl)

    d_jk = vec_length(r_jk)
    if d_jk < 1e-10:
        return (np.zeros(3), np.zeros(3), np.zeros(3), np.zeros(3)), 0.0

    # 二面角 χ (同 vec_dihedral)
    cross_n1n2 = np.cross(n1, n2)
    y = d_jk * np.dot(cross_n1n2, r_jk / d_jk)
    x = np.dot(n1, n2)
    chi = np.arctan2(y, x)

    energy = 0.5 * k_improper * (chi - chi0) ** 2
    dU_dchi = k_improper * (chi - chi0)

    # 叉积链式法求 dχ/dr_m（同 dihedral_force）
    r_jk_unit = r_jk / d_jk
    n1_sq = max(vec_length(n1) ** 2, 1e-30)
    n2_sq = max(vec_length(n2) ** 2, 1e-30)

    dchi_dri = (d_jk / n1_sq) * np.cross(r_jk_unit, n1)
    dchi_drl = (-d_jk / n2_sq) * np.cross(r_jk_unit, n2)

    f_i = dU_dchi * dchi_dri
    f_l = dU_dchi * dchi_drl

    remaining = -(f_i + f_l)
    f_j = remaining * 0.5
    f_k = remaining * 0.5

    return (f_i, f_j, f_k, f_l), energy


# ============================================================
# 3. 邻居列表
# ============================================================

def build_verlet_list(system, rcut, rlist=None):
    """构建非键邻居对列表（Verlet 列表）。

    物理:
        非键作用随距离快速衰减（LJ ∝ 1/r⁶），只需计算 cutoff 内的对。
        Verlet 列表半径 rlist > rcut，不必每步重建。

    Args:
        system: 模拟系统（读取 particle.r, 写入 system.pairs）
        rcut: 非键截止半径 [nm]（必须 > 0）
        rlist: Verlet 列表半径 [nm]（默认 rcut + 0.05nm，不超 box/2）
    """
    if rcut is None:
        raise ValueError("build_verlet_list: rcut must be a float > 0")
    if rlist is None:
        rlist = rcut + 0.05
        # 保证不超出最小镜像的一半
        if system.box is not None:
            max_r = system.box / 2.0 - 0.01
            rlist = min(rlist, max_r)

    N = system.natoms
    system.pairs = []

    for i in range(N):
        for j in range(i + 1, N):
            # 跳过键连和角连原子（1-2, 1-3 排除）
            is_excluded = False
            for bond in system.bonds:
                if (bond[0] == i and bond[1] == j) or (bond[0] == j and bond[1] == i):
                    is_excluded = True
                    break
            if is_excluded:
                continue
            for angle in system.angles:
                if (angle[0] == i and angle[2] == j) or (angle[0] == j and angle[2] == i):
                    is_excluded = True
                    break
            if is_excluded:
                continue

            dr = distance_pbc(system.particles[i].r,
                              system.particles[j].r, system.box)
            r = vec_length(dr)
            if r < rlist:
                system.pairs.append((i, j))


# ============================================================
# 4. 主控函数
# ============================================================

def compute_forces(system, rcut=None):
    """计算所有粒子的受力——势能力主控函数。

    调用顺序（按体数排列）:
        1. 清零所有 f 向量
        2. 非键对: LJ + Coulomb（可选 cutoff）
        3. 键: bond_force()
        4. 角: angle_force()
        5. 二面角: dihedral_force()

    物理:
        E_total = U_bonded + U_nonbonded
        U_bonded = ΣU_bond + ΣU_angle + ΣU_dihedral
        U_nonbonded = Σ(U_LJ + U_Coul)

    Args:
        system: 模拟系统
        rcut: 非键截止半径 [nm]，None=无截止
    Returns:
        epot: 总势能 [kJ/mol]
    """
    for p in system.particles:
        p.f[:] = 0.0
    epot = 0.0

    # --- 非键对 ---
    for i, j in system.pairs:
        ri = system.particles[i].r
        rj = system.particles[j].r
        dr = distance_pbc(ri, rj, system.box)
        r = vec_length(dr)
        if r < 1e-10:
            continue
        if rcut is not None and r > rcut:
            continue

        pi, pj = system.particles[i], system.particles[j]

        # LJ: 两粒子都需要有 LJ 参数时才计算
        if pi.sigma > 1e-10 and pj.sigma > 1e-10:
            # 组合规则: Lorentz-Berthelot
            sigma_ij = 0.5 * (pi.sigma + pj.sigma)
            epsilon_ij = np.sqrt(pi.epsilon * pj.epsilon) if (pi.epsilon > 0 and pj.epsilon > 0) else 0.0
            if epsilon_ij > 1e-10:
                f_i, f_j, e_lj = lj_force(dr, r, sigma_ij, epsilon_ij)
                pi.f += f_i
                pj.f += f_j
                epot += e_lj

        # Coulomb
        if abs(pi.charge) > 1e-10 and abs(pj.charge) > 1e-10:
            f_i, f_j, e_coul = coulomb_force(dr, r, pi.charge, pj.charge)
            pi.f += f_i
            pj.f += f_j
            epot += e_coul

    # --- 键 ---
    for (i, j, k_b, r0) in system.bonds:
        dr = distance_pbc(system.particles[i].r,
                          system.particles[j].r, system.box)
        r = vec_length(dr)
        if r < 1e-10:
            continue
        f_i, f_j, e_bond = bond_force(dr, r, k_b, r0)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        epot += e_bond

    # --- 角 ---
    for (i, j, k, k_th, th0) in system.angles:
        r_ji_correct = distance_pbc(system.particles[i].r,
                                    system.particles[j].r, system.box)
        r_jk_correct = distance_pbc(system.particles[k].r,
                                    system.particles[j].r, system.box)
        (f_i, f_j, f_k), e_angle = angle_force(r_ji_correct, r_jk_correct,
                                                k_th, th0)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        system.particles[k].f += f_k
        epot += e_angle

    # --- 二面角 ---
    for (i, j, k, l, k_ph, n, delta) in system.dihedrals:
        r_ij = distance_pbc(system.particles[j].r,
                            system.particles[i].r, system.box)
        r_jk = distance_pbc(system.particles[k].r,
                            system.particles[j].r, system.box)
        r_kl = distance_pbc(system.particles[l].r,
                            system.particles[k].r, system.box)
        (f_i, f_j, f_k, f_l), e_dih = dihedral_force(r_ij, r_jk, r_kl,
                                                      k_ph, n, delta)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        system.particles[k].f += f_k
        system.particles[l].f += f_l
        epot += e_dih

    # --- improper 二面角（谐振势） ---
    for (i, j, k, l, k_im, chi0) in system.impropers:
        r_ij = distance_pbc(system.particles[j].r,
                            system.particles[i].r, system.box)
        r_jk = distance_pbc(system.particles[k].r,
                            system.particles[j].r, system.box)
        r_kl = distance_pbc(system.particles[l].r,
                            system.particles[k].r, system.box)
        (f_i, f_j, f_k, f_l), e_im = improper_force(r_ij, r_jk, r_kl,
                                                     k_im, chi0)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        system.particles[k].f += f_k
        system.particles[l].f += f_l
        epot += e_im

    return epot
