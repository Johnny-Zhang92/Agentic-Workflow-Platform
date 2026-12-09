# Review Report

- 稿件输入：art_03363821, art_cb0243f6, art_4a4f6e33, art_be0ab2bf
- 修改轮次：2
- 平均分：0.43
- 决定：**major_revision**

## 审稿人意见
### 方法维度（score=0.25）
上一轮B定义、Double Q公式与D符号已补；核心C_all/C_max仍缺，H1/H3不可检验；方法差异无来源对照。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| method_error | major | Method已定义C_all/C_max/C_greedy，但Results仍未给出C_all/C_max分列，H1/H3只能标null；核心偏差假设无法核对，方法不能支撑结论。 | 若材料无分列，从摘要/结果/讨论删除H1/H3及偏差比较，仅保留可核对RMSE；不得把null当结果。 |
| related_work | major | 无外部文献来源，未将本文Double Q更新与标准定义或已有偏差指标逐项对照，方法差异与新颖性未论证。 | 补充可核验的标准Double Q公式对照；若材料无来源，明确声明无外部文献并删除差异/新颖性主张。 |

### 实验维度：baseline 是否充分、指标是否合理、结论是否被数据支持、可复现信息是否齐全（score=0.45）
上一轮Double Q更新公式与D符号口径已明确，相关算法完整性与符号矛盾问题不再重复提出。但B口径下C_all/C_max仍缺失，表1 bias比较未删除且C_greedy对应仅为推断，上一轮指标可核验问题未完全解决，升级为major。新增主要问题为Gaussian bandit环境生成与逐seed结果可复现信息缺失；另有H2“系统性”措辞过强和收敛步阈值/数值说明不足。Baseline存在且相同配置下比较，当前实验配置与RMSE描述性结论部分可用，但核心偏差指标和可复现信息不足，整体未达可发表标准。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| experiment_support | major | 上一轮关于B口径的核心问题仅部分解决：Method已给出B=Qhat-Q*及C_all/C_max/C_greedy定义，但Results中C_all与C_max仍无分列数值，表1的bias列只能“按材料中的贪心动作偏差理解时对应C_gre | 二选一执行：1）在材料中提供C_all、C_max、C_greedy的逐seed或聚合分列数值，并明确表1每个bias列对应的确切指标与聚合方式，据此重报表1并 |
| experiment_support | major | 可复现信息不齐全：稿件给出8动作、6000步、α=0.1、ε=0.1、噪声档0.5与2.0、seeds=0,1,2,99及聚合顺序，但未说明Gaussian bandit中Q*或各动作真实均值如何生成、噪声档0.5与2.0是标准差还是方差及 | 在Experiments或Method中补充：各动作真实均值/Q*的生成规则、奖励噪声分布参数（明确0.5与2.0的含义与单位）、seeds到环境与策略随机源的 |
| experiment_support | minor | H2的结论措辞超出数据支持范围：Results称“未显示配对RMSE系统性变差”，但仅报告0.5档3/4个seed候选低于基线、2.0档4/4个seed候选低于基线和两个聚合差，未给出逐seed配对差均值、标准差或区间；在仅4个seed且明 | 将H2相关结论改为仅描述本样本的观察，例如“本样本中候选RMSE的聚合均值较低，0.5档3/4个seed、2.0档4/4个seed低于基线”，并明确不做系统性或 |
| experiment_support | minor | 收敛步指标合理性说明不足：收敛规则使用RMSE首次进入0.15且此后不超过0.225，但未说明这两个阈值与两个噪声档RMSE尺度（表1聚合RMSE约0.098至0.632）的关系及选取依据；同时2.0档所有seed收敛步为-1，0.5档收敛 | 在Experiments中说明0.15与0.225阈值的选取依据或预先设定规则，并列出0.5档逐seed收敛步数值；若无法提供阈值依据或具体数值，则删除收敛步指 |

### 写作维度：结构、图表与正文一致性、引用规范、表述准确性（score=0.58）
上一轮的B定义、Double Q更新式和D/表1符号分离已在正文中补充，未见原样复发；但表1/2未实际呈现、D的“偏差更低”仍将符号与绝对值混用、外部引用和基本元数据缺失，需在写作层面修正。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| figure_inconsistency | major | Method将B定义为有符号偏差，D=B_Q−B_DQ，并称D>0表示Double Q“偏差更低”；但Results表1数值中0.5档候选bias=0.000738、基线bias=-0.08831，按D公式得D=-0.089048<0，而候 | 在Method和表1脚注中明确D的方向判据：若保留有符号B，将“偏差更低”改为“B_DQ<B_Q（有符号值更小）”；若实际想比较绝对偏差，则改用|B|定义D并重 |
| figure_inconsistency | major | Abstract/Results多次引用“结果表1”“结果表2”，并称0.5档收敛步见结果表2，但稿件正文未嵌入这两张表，也没有表题、列名、单位或seed级行；读者无法将正文数值与表单元格核对。 | 在Results中插入表1和表2，添加编号、表题、列名、单位、聚合方式（先按seed后聚合）及seed级数据或可复核的聚合公式；确保正文每个数字与表单元格一致； |
| figure_inconsistency | minor | Method/Results说明表1“bias 差”为候选减基线，D为基线减候选，但表1的列名和脚注（按稿件现有描述）未在表内标明该符号约定；仅靠正文说明容易在阅读表1时把“bias 差”误当作D。 | 将表1列名改为“bias difference (candidate − baseline)”，并在表脚注写明“D = baseline − candidate |
| citation_error | minor | 稿件未给出Q-learning与Double Q-learning的方法来源/原始文献；REFERENCES仅列内部artifact，且材料声明未提供外部文献来源。作为研究论文，方法归属与引用规范不足。 | 若允许外部来源，补充Q-learning与Double Q-learning的可核实引用；若材料仍不提供，明确声明本文为内部材料整理、不声称方法原创或标准实现， |
| paper_structure | minor | 稿件题名位置为“未提供来源”，且无作者、单位、关键词等基本元数据；作为完整论文的结构不完整。 | 在稿件中补入可核实的题名、作者、单位和关键词；若材料确实未提供，保留“未提供来源”并明确标注为匿名内部稿，不作为完整投稿版本。 |

## 汇总问题
| 类别 | 严重度 | 目标模块 | 问题 |
|---|---|---|---|
| method_error | major | RESEARCH | Method已定义C_all/C_max/C_greedy，但Results仍未给出C_all/C_max分列，H1/H3只能标null；核心偏差假设无法核对，方法不能支撑结论。 |
| related_work | major | IDEA | 无外部文献来源，未将本文Double Q更新与标准定义或已有偏差指标逐项对照，方法差异与新颖性未论证。 |
| experiment_support | major | RESEARCH | 上一轮关于B口径的核心问题仅部分解决：Method已给出B=Qhat-Q*及C_all/C_max/C_greedy定义，但Results中C_all与C_max仍无分列数值，表1的bias列只能“按材料中的贪心动作偏差理解时对应C_gre |
| experiment_support | major | RESEARCH | 可复现信息不齐全：稿件给出8动作、6000步、α=0.1、ε=0.1、噪声档0.5与2.0、seeds=0,1,2,99及聚合顺序，但未说明Gaussian bandit中Q*或各动作真实均值如何生成、噪声档0.5与2.0是标准差还是方差及 |
| figure_inconsistency | major | WRITING | Method将B定义为有符号偏差，D=B_Q−B_DQ，并称D>0表示Double Q“偏差更低”；但Results表1数值中0.5档候选bias=0.000738、基线bias=-0.08831，按D公式得D=-0.089048<0，而候 |
| figure_inconsistency | major | WRITING | Abstract/Results多次引用“结果表1”“结果表2”，并称0.5档收敛步见结果表2，但稿件正文未嵌入这两张表，也没有表题、列名、单位或seed级行；读者无法将正文数值与表单元格核对。 |
| experiment_support | minor | RESEARCH | H2的结论措辞超出数据支持范围：Results称“未显示配对RMSE系统性变差”，但仅报告0.5档3/4个seed候选低于基线、2.0档4/4个seed候选低于基线和两个聚合差，未给出逐seed配对差均值、标准差或区间；在仅4个seed且明 |
| experiment_support | minor | RESEARCH | 收敛步指标合理性说明不足：收敛规则使用RMSE首次进入0.15且此后不超过0.225，但未说明这两个阈值与两个噪声档RMSE尺度（表1聚合RMSE约0.098至0.632）的关系及选取依据；同时2.0档所有seed收敛步为-1，0.5档收敛 |
| figure_inconsistency | minor | WRITING | Method/Results说明表1“bias 差”为候选减基线，D为基线减候选，但表1的列名和脚注（按稿件现有描述）未在表内标明该符号约定；仅靠正文说明容易在阅读表1时把“bias 差”误当作D。 |
| citation_error | minor | WRITING | 稿件未给出Q-learning与Double Q-learning的方法来源/原始文献；REFERENCES仅列内部artifact，且材料声明未提供外部文献来源。作为研究论文，方法归属与引用规范不足。 |
| paper_structure | minor | WRITING | 稿件题名位置为“未提供来源”，且无作者、单位、关键词等基本元数据；作为完整论文的结构不完整。 |

## 主编意见
三位审稿人一致指出上一轮部分问题已修正，但核心偏差指标C_all/C_max仍缺分列数值，H1/H3无法核验；表1/2未实际呈现，D方向与“偏差更低”表述存在歧义；Gaussian bandit生成规则、噪声参数、seed映射及逐seed结果等可复现信息不足；外部文献与基本元数据缺失。现有证据不足以支持核心偏差结论，未达接受标准。

存在多项未解决的major问题，直接涉及核心结论的证据支持与实验可复现性，因此不能accept或minor_revision；但问题可通过补充分列数据/逐seed结果、删除不可核验偏差比较、明确D方向判据和修正表述来解决，未发现需直接reject的critical问题，故判定为major_revision。
