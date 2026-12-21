"""PDB 多帧轨迹文件写入。

格式:
    MODEL ... ENDMDL 之间为一帧
    CRYST1 记录盒子尺寸（单位 Å）
    ATOM 记录原子坐标（单位 Å）
    坐标内部为 nm，输出时 ×10 → Å
"""

import numpy as np


def open_traj(filename):
    """打开轨迹文件用于写入。

    Usage:
        fout = open_traj("trajectory.pdb")
        ...
        close_traj(fout)
    """
    return open(filename, 'w', encoding='utf-8')


def write_pdb_frame(system, fout, step=None):
    """将当前系统状态写为一帧 PDB（针对 System 对象的完整写入）。

    Args:
        system: 模拟系统（读取 particle.r, particle.name）
        fout: 已打开的文件对象
        step: 帧号（默认用 system.step）
    """
    if step is None:
        step = system.step

    fout.write(f"TITLE    t = {step}\n")

    # CRYST1: 坐标 ×10: nm → Å
    if system.box is not None:
        box_ang = system.box * 10
        fout.write(f"CRYST1{box_ang:9.3f}{box_ang:9.3f}{box_ang:9.3f}"
                   f"  90.00  90.00  90.00 P 1           1\n")
    else:
        fout.write("CRYST1  100.000  100.000  100.000  90.00  90.00  90.00 P 1           1\n")

    fout.write(f"MODEL    {step:5d}\n")

    for i, p in enumerate(system.particles):
        x, y, z = p.r * 10  # nm → Å
        name = p.name[:4].rjust(4)
        elem = p.name.rstrip("0123456789")[:2].upper() if p.name else "  "
        fout.write(f"ATOM  {i+1:5d} {name} SYS  {1:4d}    "
                   f"{x:8.3f}{y:8.3f}{z:8.3f}{1.00:6.2f}{0.00:6.2f}          {elem:>2}\n")

    fout.write("TER\n")

    # CONECT bonding records (来自 system.bonds)
    written_pairs = set()
    for bond in system.bonds:
        i, j = bond[0] + 1, bond[1] + 1  # PDB 是 1-indexed
        pair = (min(i, j), max(i, j))
        if pair not in written_pairs:
            fout.write(f"CONECT{i:5d}{j:5d}\n")
            written_pairs.add(pair)

    fout.write("ENDMDL\n")


def write_pdb_frame_simple(coords, names, step, fout):
    """简易一帧 PDB 写入（用于 Demo 1-3 无 topology 的系统）。

    Args:
        coords: 坐标列表 [[x,y,z], ...]，单位 nm
        names: 原子名列表 ["X", ...]
        step: 帧号
        fout: 文件对象
    """
    fout.write(f"TITLE    t = {step}\n")
    fout.write("CRYST1  100.000  100.000  100.000  90.00  90.00  90.00 P 1           1\n")
    fout.write(f"MODEL    {step:5d}\n")

    for i, (c, name) in enumerate(zip(coords, names)):
        x, y, z = np.array(c) * 10
        name_fmt = name[:4].rjust(4)
        elem = name.rstrip("0123456789")[:2].upper() if name else "  "
        fout.write(f"ATOM  {i+1:5d} {name_fmt} SYS  {1:4d}    "
                   f"{x:8.3f}{y:8.3f}{z:8.3f}{1.00:6.2f}{0.00:6.2f}          {elem:>2}\n")

    fout.write("TER\nENDMDL\n")


def close_traj(fout):
    """关闭轨迹文件。"""
    fout.close()
