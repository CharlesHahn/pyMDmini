# NVE / NVT / NPT 三系综差异速查（一页 PPT）

> 整理时间：2026-07-23
> 用途：Lesson 1 C2 — 系综介绍 NVE、NVT、NPT

---

## 一、核心对比表（直接放 PPT）

| 特征 | **NVE** (微正则系综) | **NVT** (正则系综) | **NPT** (等温等压系综) |
|------|:---:|:---:|:---:|
| **恒定** | N, V, **E** (能量) | N, V, **T** (温度) | N, **P** (压力), **T** (温度) |
| **可变化** | P, T | E, P | E, V |
| **物理图景** | 孤立系统，不与外界交换热量和物质 | 系统与热浴接触，可交换热量，体积固定 | 系统与热浴和压力浴接触，可交换热量和体积 |
| **是否需要恒温器** | ❌ 不需要 | ✅ 需要 **Thermostat** | ✅ 需要 **Thermostat** |
| **是否需要恒压器** | ❌ 不需要 | ❌ 不需要 | ✅ 需要 **Barostat** |
| **热力学势** | 内能 U | 亥姆霍兹自由能 F | 吉布斯自由能 G |
| **对标实验室** | 绝热密闭容器 | 恒温密闭容器 | 开放烧杯（恒温恒压） |
| **何时使用** | • 检验程序能量守恒<br>• 计算热导率（Green-Kubo）| • 升温/降温<br>• 体系密度已知<br>• 膜蛋白（固定面积）| • 模拟真实实验条件<br>• 密度不确定需平衡<br>• 相变/材料性质 |
| **典型 MD 时间** | ~ps（短） | ~ns | ~ns |

---

## 二、一张图理解三系综

```
NVE:           ████████  (孤立)
              E = 常数
              T 可波动

NVT:   热浴 → ████████
              T = 常数
              E 可波动

NPT:   热浴 → ████████ ← 压浴
              T = 常数, P = 常数
              V 可波动（盒子大小涨落）
```

---

## 三、标准 MD 流程中各系综的用途

```
       初始结构 (PDB)
            │
            ▼
      ┌─────────────┐
      │  能量最小化   │    NVE-like (无温度控制)
      └──────┬──────┘
             │
             ▼
      ┌─────────────┐
      │  NVT 升温    │   用 Thermostat 将系统从 0 K 升至目标温度
      └──────┬──────┘
             │
             ▼
      ┌─────────────┐
      │  NPT 平衡    │   Thermostat + Barostat 调整密度
      └──────┬──────┘
             │
             ▼
      ┌─────────────┐
      │  NPT / NVT  │   生产模拟阶段（采集数据）
      │  生产模拟    │
      └─────────────┘
```

---

## 四、GROMACS 中的 mdp 设置速查

| 参数 | NVE | NVT | NPT |
|------|:---:|:---:|:---:|
| `integrator` | `md` | `md` | `md` |
| `tcoupl` | `no` | `v-rescale` | `v-rescale` |
| `ref_t` | — | 300 | 300 |
| `tau_t` | — | 0.1 | 0.1 |
| `pcoupl` | `no` | `no` | `Parrinello-Rahman` |
| `ref_p` | — | — | 1.0 |
| `tau_p` | — | — | 2.0 |
| `compressibility` | — | — | `4.5e-5` |

---

## 五、推荐直接引用的图文来源

### 找图去这几个地方：

| 优先级 | 来源 | 内容 | 链接 |
|--------|------|------|------|
| ⭐⭐⭐ | **CP2K 教程 Hahn 2015** | 一页 PDF 就讲清了 NVE/NVT/NPT 的区别，含示意图（热浴、压浴、盒子） | [PDF 直达](https://www.cp2k.org/_media/events:2015_cecam_tutorial:hahn_mdensembles.pdf) |
| ⭐⭐⭐ | **Compchems.com** | NVE/NVT/NPT 文字对比 + 标准 MD 流程图（Figure 1） | [在线查看](https://www.compchems.com/molecular-dynamics-ensembles/) |
| ⭐⭐⭐ | **Erik Lindahl YouTube 视频** | 2021 年讲座，用"隔离系统→加恒温器→加压浴"的渐进方式讲解，12 分钟讲完 | [YouTube](https://www.youtube.com/watch?v=5LALoxDs0ic) |
| ⭐⭐ | **GPUMD 文档** | 三系综的数学定义 + 恒温器/恒压器算法 | [在线查看](https://gpumd.org/theory/ensembles.html) |
| ⭐⭐ | **Compute Canada 教程** | 含 Thermostat 选择表（哪种恒温器产生正确 NVT） | [在线查看](https://computecanada.github.io/molmodsim-md-theory-lesson-novice/07-thermostats/index.html) |

### 经典文献引用：

1. **Berendsen et al., *JCP* 81: 3684, 1984** — Berendsen 恒温/恒压器（弱耦合方法）
2. **Nosé, *JCP* 81: 511, 1984** — Nosé-Hoover 恒温器（扩展拉格朗日方法）
3. **Parrinello & Rahman, *J. Appl. Phys.* 52: 7182, 1981** — Parrinello-Rahman 恒压器
4. **Bussi et al., *JCP* 126: 014101, 2007** — 随机速度缩放（v-rescale）恒温器
5. **Allen & Tildesley, *Computer Simulation of Liquids*, 2nd Ed., 2017** — 标准教科书，第 4-6 章
6. **Frenkel & Smit, *Understanding Molecular Simulation*, 3rd Ed., 2023** — 第 7 章（各系综的 MD 实现）

---

## 六、做 PPT 的建议

### Slide 内容布局

```
┌──────────────────────────────────────────────────────┐
│          NVE / NVT / NPT 系综对比                      │
│                                                      │
│  三列对比表（NVE | NVT | NPT）                        │
│  ────────────────                                    │
│  • 恒定量：E / T / P+T                               │
│  • 需要什么：无 / 恒温器 / 恒温器+恒压器               │
│  • 物理图景：孤立 / 热浴 / 热浴+压浴                   │
│  • 使用阶段：检验程序 / 升温 / 平衡+生产               │
│                                                      │
│  示意图：                                             │
│  NVE: [█] 孤立                                       │
│  NVT: 热浴→[█]                                      │
│  NPT: 热浴→[█]←压浴                                  │
│                                                      │
│  标准流程：EM → NVT(升温) → NPT(平衡) → NPT(生产)     │
└──────────────────────────────────────────────────────┘
```

### 配色建议
- NVE：蓝色（孤立的冷色调）
- NVT：橙色（热浴的暖色调）
- NPT：红色（热浴+压浴，更暖）
