# 未提供来源

## Abstract
本稿依据给定研究包整理 Q-learning 与 Double Q-learning 在 Gaussian bandit 上的初步比较。方法中重定义全动作有符号偏差 B，并给出 C_all、C_max、C_greedy 与差值 D 的口径；D 统一为基线减候选，D>0 表示 Double Q 偏差更低。实验固定 8 动作、6000 步、α=0.1、ε=0.1，噪声档为 0.5 与 2.0，seeds 为 0、1、2、99，先按 seed 后聚合。结果表 1 与结果表 2 显示候选 RMSE 在该样本中较低，但 C_all/C_max/C_greedy 分列不足，H1 与 H3 不能核对，标为 null；H2 仅作描述性报告，不做显著性推断。

## Introduction
材料关注 Q-learning 与 Double Q-learning 的偏差及 RMSE 差异，预设 H1：主口径 C_all 下 D 在 2.0 档大于 0.5 档；H2：配对 RMSE 不系统性变差；H3：三口径方向一致。给定材料未提供论文标题、作者、DOI、URL 或期刊名，来源记为“未提供来源”。本稿不新增实验、数据或文献，只按材料中的定义与数值整理。

## Method
Q-learning 更新为 \(Q(a)\leftarrow Q(a)+\alpha[r-Q(a)]\)。Double Q 以 0.5 概率更新 Q1，否则更新 Q2；更新式为 \(Q_i(a)\leftarrow Q_i(a)+\alpha[r+\gamma Q_{\text{other}}(\arg\max_a Q_i(a))-Q_i(a)]\)，bandit 取 γ=0 后退化为 \(Q_i(a)\leftarrow Q_i(a)+\alpha[r-Q_i(a)]\)。动作选择采用 ε-greedy，Double Q 用 \(\arg\max_a (Q1(a)+Q2(a))/2\)。定义 \(B=\hat Q-Q^*\) 为全动作有符号偏差；\(C_{\text{all}}=\operatorname{mean}(B)\)，\(C_{\max}=B(\arg\max \hat Q)\)，\(C_{\text{greedy}}=B(\text{贪心动作})\)。统一 \(D=B_Q-B_{DQ}\)，即基线减候选，D>0 表示 Double Q 偏差更低。结果表 1 的“bias 差”为候选减基线，故其符号与 D 相反，报告时需分开。

## Experiments
实验使用 8 个动作、6000 步、α=0.1、ε=0.1；噪声档为 0.5 与 2.0；seeds 为 0、1、2、99。聚合顺序为先按 seed 计算指标，再对 seed 求均值与总体标准差。RMSE 在第 6000 步对全动作计算；配对 RMSE 按同一 seed 对齐。收敛步使用 RMSE 首次进入 0.15 且此后不再超过 0.225 的规则，未收敛记 -1。材料未提供 C_all/C_max/C_greedy 的分列数值。

## Results
结果表 1 报告候选与基线的聚合 bias、bias 差及 RMSE：噪声 0.5 档候选 bias=0.000738、基线 bias=-0.08831、bias 差=0.089048、候选 RMSE=0.097888、基线 RMSE=0.123334；噪声 2.0 档候选 bias=0.002848、基线 bias=-0.251997、bias 差=0.254845、候选 RMSE=0.425972、基线 RMSE=0.631706。若按 D=基线减候选换算，则 D 在 0.5 档为 -0.089048，在 2.0 档为 -0.254845；该换算不改变“结果表 1 的 bias 差为候选减基线”的原始口径。结果表 1 的 bias 列仅能按材料中的贪心动作偏差理解时对应 C_greedy；C_all 与 C_max 未提供分列，故 H1 主口径不能核对，标为 null。

结果表 2 的逐 seed RMSE 显示：0.5 档 4 个 seed 中 3 个候选 RMSE 低于基线，聚合差为 0.097888-0.123334=-0.025446；2.0 档 4 个 seed 均低于基线，聚合差为 0.425972-0.631706=-0.205734。该结果在描述性意义上未显示配对 RMSE 系统性变差，但未做显著性推断，样本仅 4 个 seed。2.0 档两算法所有 seed 的收敛步均为 -1；0.5 档收敛步见结果表 2。H3 需 C_all、C_max、C_greedy 三口径方向，材料未提供完整分列，标为 null。

## Discussion
按给定公式，Double Q 的更新与动作选择已并列说明；但材料不足以与标准实现做代码级等价性验证，因此不声称其为标准实现的完整复现。结果表 1 的 C_greedy 换算下 D 在 2.0 档不大于 0.5 档，但 H1 指定主口径 C_all，不能据此判断 H1。H2 仅支持“本样本中候选 RMSE 较低”的描述性观察；H3 因口径缺失不能核对。结论逐条为：H1 待定（null）；H2 描述性初步支持、不做统计推断；H3 待定（null）。

## Limitations
仅两个噪声档、四个 seed，属初步趋势，不外推。C_all、C_max、C_greedy 分列不足，偏差口径与 D 符号是核心限制；未统一前不解释为偏差抑制。未提供来源的标题、作者、DOI、URL、期刊名均不补写。未进行显著性检验，未新增实验或数据。