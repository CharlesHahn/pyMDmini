"""pymdmini 数据容器。

物理对应:
    Particle = 一个经典力学粒子 (质量 + 电荷 + 位置 + 速度 + 力)
    System   = N 粒子体系 (粒子集合 + 拓扑 + 模拟盒子)
"""

import numpy as np


class Particle:
    """一个经典力学粒子的全部信息。

    物理量: 质量(标量), 电荷(标量), 位置(3-向量), 速度(3-向量), 力(3-向量)
    对应: F = ma, 其中 m 为标量, a = F/m

    属性:
        name: 原子名（如 "OW", "HW1", "C"），仅用于 PDB 输出
        mass: 质量 [g/mol]。F = ma 中的 m
        charge: 电荷 [e]。U_coul = ke·q₁q₂/r 中的 q
        r: 位置向量 [nm]。r(t)
        v: 速度向量 [nm/ps]。v(t) = dr/dt
        f: 受力向量 [kJ/(mol·nm)]。F = ma, F = -∇U
        sigma: LJ 势阱零点 [nm]
        epsilon: LJ 势阱深度 [kJ/mol]
    """

    def __init__(self, name, mass, charge, r, v, sigma=0.0, epsilon=0.0):
        self.name = str(name)
        self.mass = float(mass)
        self.charge = float(charge)
        self.r = np.array(r, dtype=float)
        self.v = np.array(v, dtype=float)
        self.f = np.zeros(3, dtype=float)
        self.sigma = float(sigma)
        self.epsilon = float(epsilon)

    def __repr__(self):
        return (f"Particle({self.name}, m={self.mass:.1f}, q={self.charge:+.4f}, "
                f"r=({self.r[0]:.4f},{self.r[1]:.4f},{self.r[2]:.4f}))")


class System:
    """模拟系统容器 —— 所有粒子和相互作用的组织者。

    物理对应: "一个 N 粒子系统"
        NVE: 粒子数 N, 体积 V (=box³), 总能量 E 守恒
        NVT: N, V, 温度 T 恒定（通过速度缩放实现）
        NPT: N, 压力 P, 温度 T 恒定（盒子可变）

    属性:
        particles: 所有粒子的列表
        box: 立方盒边长 [nm]，None=无PBC
        step: 当前步数，每次积分+1
        bonds: 键拓扑 [(i, j, k_b, r0), ...]
        angles: 角拓扑 [(i, j, k, k_θ, θ₀), ...]
        dihedrals: 二面角拓扑 [(i, j, k, l, k_φ, n, δ), ...]
        pairs: 当前非键邻居对列表 [(i, j), ...]
        virial: 最新一次 compute_forces 计算的维里 Σr·F [kJ/mol]
    """

    def __init__(self, box_length=None):
        self.particles = []
        self.box = float(box_length) if box_length is not None else None
        self.step = 0
        self.bonds = []
        self.angles = []
        self.dihedrals = []
        self.impropers = []  # [(i, j, k, l, k_im, chi0), ...]
        self.pairs = []
        self.virial = 0.0

    def add_atom(self, name, mass, charge, r, v, sigma=0.0, epsilon=0.0):
        """添加一个粒子到系统末尾。

        物理: 向系统增加一个自由度（3个平动自由度）

        Args:
            name: 原子名（PDB输出用）
            mass: 质量 [g/mol]
            charge: 电荷 [e]
            r: 初始位置 [x, y, z] [nm]
            v: 初始速度 [vx, vy, vz] [nm/ps]
            sigma: LJ sigma [nm]
            epsilon: LJ epsilon [kJ/mol]
        Returns:
            idx: 新粒子的索引（用于拓扑引用）
        """
        idx = len(self.particles)
        self.particles.append(Particle(name, mass, charge, r, v, sigma, epsilon))
        return idx

    @property
    def natoms(self):
        """粒子总数。"""
        return len(self.particles)

    @property
    def mass_list(self):
        """所有质量列表。"""
        if not hasattr(self, '_mass_cache') or len(self._mass_cache) != self.natoms:
            self._mass_cache = np.array([p.mass for p in self.particles])
        return self._mass_cache

    def clear_force_cache(self):
        """清空缓存（修改粒子后调用）。"""
        self._mass_cache = np.array([p.mass for p in self.particles])
