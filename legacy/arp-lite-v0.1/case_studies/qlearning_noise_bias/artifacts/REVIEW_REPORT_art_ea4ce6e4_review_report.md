# Review Report

- 稿件输入：art_63da4360, art_c97ae8e0, art_ba7afcce
- 修改轮次：0
- 平均分：0.37
- 决定：**major_revision**

## 审稿人意见
### 方法维度：研究问题是否清晰、方法是否成立、与已有方法的差异是否论证充分（score=0.35）
研究问题在bandit设定下表述较清楚，但方法存在关键可复现性和推断效度缺口：奖励噪声模型未定义，H1的“配对”统计量未明确，H2的配对RMSE未实际报告，H3三类口径未细化，Double Q在无自举bandit中的机制差异未论证，且缺少相关工作定位。当前仅能支持初步描述性比较，未达到可发表的方法标准。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| method_error | major | 奖励噪声模型未定义：方法只说明Q*由GaussianBandit在[-1,1]生成并固定，但没有给出奖励生成公式、噪声档0.5/2.0如何映射到噪声参数、奖励随机数与种子如何耦合。因此无法核对H1中不同噪声档的比较是否成立，也无法复现实验。 | 在Method中补充奖励生成公式（奖励分布、噪声参数、随机源及与Q*的关系），并说明0.5/2.0两个噪声档的具体参数；若材料未提供，则写null并标明不可复现 |
| method_error | major | H1要求比较“配对偏差抑制量”在两个噪声档的大小，但结果表1给出的是候选/基线bias均值及其差（-0.023149、-0.099029），未说明该差是否为逐种子配对抑制量的均值，也未给出逐种子配对差值或不确定性。用聚合均值直接判定H1方向 | 在Method中定义配对偏差抑制量的公式（逐种子、逐噪声的baseline bias减去candidate bias或反号），说明表1的bias差是均值差还是配 |
| method_error | major | H2声称检验同种子配对RMSE是否系统性变差，但Results只报告聚合RMSE和2.0档逐种子bias示例，未提供逐种子配对RMSE或配对RMSE差；仅凭两档聚合均值不能验证“配对RMSE一致变差/不变差”。 | 明确定义H2的配对RMSE统计量（逐种子/逐噪声的差及其汇总规则），并在结果中报告已有逐种子配对RMSE或配对差；若未计算，则把H2降级为未检验并删除相应支持结 |
| method_error | major | 三类偏差口径仅列名称，细化规则未提供（材料写null），导致H3无法判定，也使方法不可复现。 | 在Method中给出全动作偏差、max动作偏差、贪心/被选动作偏差的精确公式、动作选择规则和汇总方式，并报告对应结果；否则从研究问题中删除H3并明确未检验。 |
| idea_scope | major | 在无自举的bandit中，Double Q的两张表只被随机独立更新，动作选择用(Q1+Q2)/2；稿件也承认“双估计器只体现两表独立更新”。但未论证这种实现与标准Double Q-learning减少偏差的机制之间的关系，无法排除观测差异来 | 在Method/讨论中明确该bandit实现与标准Double Q-learning的机制差异，并说明它能支持什么结论、不能支持什么结论；若要声称Double  |
| related_work | major | 稿件没有提供相关工作或已有方法差异论证；来源、作者、DOI、URL、期刊均写未提供来源，因此无法判断本研究相对已有Double Q-learning与Q-learning比较的增量。 | 补充可核验的相关工作与引用，或明确声明未提供外部来源；在正文中逐点说明本方法与已有Double Q/Q-learning方法的机制差异和预期贡献。 |
| method_error | minor | Double Q更新只写“以0.5概率更新Q1，否则更新Q2”，未给出Q1/Q2的精确更新方程、目标值、tie-breaking和随机数流控制；两算法“共用探索”也未说明如何同步epsilon抽样与更新硬币。 | 在Method中补充Q1、Q2的精确更新公式，说明argmax并列处理、epsilon动作抽样、奖励噪声和更新表选择的随机源，并明确候选与基线如何共享随机数以保 |
| method_error | minor | 收敛步定义中“此后不再超过0.225”的观察窗口未明确，且结果只报告0.5档候选收敛步，未报告基线对应值；该指标的方法学定义和比较用途不完整。 | 明确“此后”的终止窗口（如直至num_steps结束）、未收敛与边界触发的处理；若使用收敛步比较，报告两算法逐种子/汇总结果，否则删除该指标或标为描述性辅助指标 |

### 实验维度：baseline 是否充分、指标是否合理、结论是否被数据支持、可复现信息是否齐全（score=0.35）
实验维度存在 baseline 匹配不足、关键指标定义不清、H1/H2 统计支持不足、H3 缺少口径定义与结果、环境与复现细节不完整等主要问题；当前证据只能支持描述性初步观察，未达到可发表标准。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| missing_baseline | major | 当前仅比较 double_q_learning 与 q_learning；方法中 Double Q 以 0.5 概率更新 Q1 或 Q2，而 Q-learning 每步更新单一 Q 表且两者均用 alpha=0.1，稿件未定义 Double | 明确 Double Q 的 Qhat 定义；增加匹配有效学习率/更新预算的对照（例如 Q-learning 使用匹配的 alpha，或增加双表平均 Q-lear |
| experiment_support | major | H1/H2 的结论主要基于 3 个种子和未提供类型的区间；H1 使用的“配对偏差抑制量”未明确是 signed bias 差还是绝对/平方偏差下降。2.0 档逐种子 signed bias 差为 -0.186879、-0.138612、+0 | 定义偏差抑制量（建议同时报告绝对偏差下降和 signed bias 变化）；报告逐种子配对 bias 差与 RMSE 差，并给出明确区间类型（如 bootstr |
| experiment_support | major | H3 声称检查全动作、max 动作、贪心/被选动作三类偏差口径方向一致性，但三类口径的细化规则未提供，且没有对应汇总结果；稿件已写 H3 无法判定、confidence 低。缺少该指标定义和结果使 H3 不可复现，也无法评估口径敏感性。 | 提供三类偏差口径的精确定义、计算公式和逐种子/汇总结果，或删除 H3 及其相关表述；若保留 H3，必须在 Results 中给出三类口径下的算法比较方向并明确判 |
| experiment_support | major | 可复现信息不完整：稿件未明确 Gaussian bandit 的奖励分布及噪声档 0.5/2.0 与分布参数的关系，未给出 Q*(a) 在 [-1,1] 上生成的具体公式，未说明 argmax/epsilon-greedy 的平局处理，也未 | 在正文或附录中给出环境与奖励采样方程、Q*(a) 生成公式、噪声参数映射、argmax/epsilon-greedy 平局规则、收敛步实现细节，并引用可访问的代 |

### 写作维度：结构、图表与正文一致性、引用规范、表述准确性（score=0.4）
写作维度存在多项主要问题：标题/作者元数据和正文占位符未清理；表1和表2被正文引用但稿件未提供完整表格；无参考文献/引用与数据来源映射；H3三类偏差口径未定义导致核心假设不可评估；bias差与抑制量符号表述需统一。数值内部核算基本一致，但当前未达可发表标准。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| paper_structure | major | 稿件标题字段为“未提供来源”，Introduction 与 Limitations 中出现“来源、作者、DOI、URL、期刊未提供来源”的正文句子；这使稿件缺少完整题名/作者元数据，并把投稿元信息混入科学叙述。 | 在投稿元数据中补齐真实标题、作者与单位（若需匿名审稿，使用匿名标记）；从 Introduction 和 Limitations 正文删除来源缺失占位句，将来源说 |
| figure_inconsistency | major | Abstract、Results 和 Discussion 多处引用“结果表1”“结果表2”，但稿件正文没有提供表1/表2的实际表格、表题、列定义和完整数据；读者无法核对表内数值与正文是否一致。 | 在正文或补充材料中加入完整表1和表2，包含表题、算法标签、噪声档、seed 聚合方式、bias/RMSE/收敛步等列及全部数值；逐项核对 Abstract/Re |
| citation_error | major | 稿件没有 References 部分或任何正文引用；材料明确“未提供外部文献来源”，References 材料仅列出内部 Artifact ID，但稿件正文也未引用这些 Artifact ID 或提供 Data/Code Availabil | 增加 References 和 Data/Code Availability：若使用外部文献，只列可核验的真实来源并逐条正文引用；若没有外部文献，明确声明本文为 |
| paper_structure | major | H3 依赖“全动作偏差、max动作偏差、贪心/被选动作偏差”三类口径，但 Method 明确写“细化规则未提供，null”；核心假设的指标定义缺失，导致 H3 不可复现、不可判定。 | 在 Method 中给出三类偏差的精确公式、动作集合/分母、与 Q* 对齐方式及聚合顺序；若无法提供，则从 Introduction、Abstract、Disc |
| figure_inconsistency | minor | Results 用负值报告 bias 差（-0.023149、-0.099029），Abstract/Discussion 则用正值“抑制量”（0.023149、0.099029）并比较大小；符号约定未统一，易与表内数值混淆。 | 统一定义 Δbias = candidate - baseline，说明负值表示候选偏差更低；在 Abstract/Results/Discussion/H1  |
| paper_structure | minor | Results 对 0.5 档只报告候选算法收敛步（35、28、51，均值38.0，标准差9.626353），未报告基线 q_learning 的收敛步；而 2.0 档写“两算法收敛步均为-1”。指标报告不完整。 | 在结果表或正文中补齐 0.5 档基线 q_learning 的逐种子收敛步、均值与总体标准差，或明确注明该指标不适用于基线及原因；确保两档均按同一口径报告。 |

## 汇总问题
| 类别 | 严重度 | 目标模块 | 问题 |
|---|---|---|---|
| method_error | major | RESEARCH | 奖励噪声模型未定义：方法只说明Q*由GaussianBandit在[-1,1]生成并固定，但没有给出奖励生成公式、噪声档0.5/2.0如何映射到噪声参数、奖励随机数与种子如何耦合。因此无法核对H1中不同噪声档的比较是否成立，也无法复现实验。 |
| method_error | major | RESEARCH | H1要求比较“配对偏差抑制量”在两个噪声档的大小，但结果表1给出的是候选/基线bias均值及其差（-0.023149、-0.099029），未说明该差是否为逐种子配对抑制量的均值，也未给出逐种子配对差值或不确定性。用聚合均值直接判定H1方向 |
| method_error | major | RESEARCH | H2声称检验同种子配对RMSE是否系统性变差，但Results只报告聚合RMSE和2.0档逐种子bias示例，未提供逐种子配对RMSE或配对RMSE差；仅凭两档聚合均值不能验证“配对RMSE一致变差/不变差”。 |
| method_error | major | RESEARCH | 三类偏差口径仅列名称，细化规则未提供（材料写null），导致H3无法判定，也使方法不可复现。 |
| idea_scope | major | IDEA | 在无自举的bandit中，Double Q的两张表只被随机独立更新，动作选择用(Q1+Q2)/2；稿件也承认“双估计器只体现两表独立更新”。但未论证这种实现与标准Double Q-learning减少偏差的机制之间的关系，无法排除观测差异来 |
| related_work | major | IDEA | 稿件没有提供相关工作或已有方法差异论证；来源、作者、DOI、URL、期刊均写未提供来源，因此无法判断本研究相对已有Double Q-learning与Q-learning比较的增量。 |
| missing_baseline | major | RESEARCH | 当前仅比较 double_q_learning 与 q_learning；方法中 Double Q 以 0.5 概率更新 Q1 或 Q2，而 Q-learning 每步更新单一 Q 表且两者均用 alpha=0.1，稿件未定义 Double |
| experiment_support | major | RESEARCH | H1/H2 的结论主要基于 3 个种子和未提供类型的区间；H1 使用的“配对偏差抑制量”未明确是 signed bias 差还是绝对/平方偏差下降。2.0 档逐种子 signed bias 差为 -0.186879、-0.138612、+0 |
| experiment_support | major | RESEARCH | H3 声称检查全动作、max 动作、贪心/被选动作三类偏差口径方向一致性，但三类口径的细化规则未提供，且没有对应汇总结果；稿件已写 H3 无法判定、confidence 低。缺少该指标定义和结果使 H3 不可复现，也无法评估口径敏感性。 |
| experiment_support | major | RESEARCH | 可复现信息不完整：稿件未明确 Gaussian bandit 的奖励分布及噪声档 0.5/2.0 与分布参数的关系，未给出 Q*(a) 在 [-1,1] 上生成的具体公式，未说明 argmax/epsilon-greedy 的平局处理，也未 |
| paper_structure | major | WRITING | 稿件标题字段为“未提供来源”，Introduction 与 Limitations 中出现“来源、作者、DOI、URL、期刊未提供来源”的正文句子；这使稿件缺少完整题名/作者元数据，并把投稿元信息混入科学叙述。 |
| figure_inconsistency | major | WRITING | Abstract、Results 和 Discussion 多处引用“结果表1”“结果表2”，但稿件正文没有提供表1/表2的实际表格、表题、列定义和完整数据；读者无法核对表内数值与正文是否一致。 |
| citation_error | major | WRITING | 稿件没有 References 部分或任何正文引用；材料明确“未提供外部文献来源”，References 材料仅列出内部 Artifact ID，但稿件正文也未引用这些 Artifact ID 或提供 Data/Code Availabil |
| paper_structure | major | WRITING | H3 依赖“全动作偏差、max动作偏差、贪心/被选动作偏差”三类口径，但 Method 明确写“细化规则未提供，null”；核心假设的指标定义缺失，导致 H3 不可复现、不可判定。 |
| method_error | minor | RESEARCH | Double Q更新只写“以0.5概率更新Q1，否则更新Q2”，未给出Q1/Q2的精确更新方程、目标值、tie-breaking和随机数流控制；两算法“共用探索”也未说明如何同步epsilon抽样与更新硬币。 |
| method_error | minor | RESEARCH | 收敛步定义中“此后不再超过0.225”的观察窗口未明确，且结果只报告0.5档候选收敛步，未报告基线对应值；该指标的方法学定义和比较用途不完整。 |
| figure_inconsistency | minor | WRITING | Results 用负值报告 bias 差（-0.023149、-0.099029），Abstract/Discussion 则用正值“抑制量”（0.023149、0.099029）并比较大小；符号约定未统一，易与表内数值混淆。 |
| paper_structure | minor | WRITING | Results 对 0.5 档只报告候选算法收敛步（35、28、51，均值38.0，标准差9.626353），未报告基线 q_learning 的收敛步；而 2.0 档写“两算法收敛步均为-1”。指标报告不完整。 |

## 主编意见
三位审稿人均指出多项 major 问题：奖励噪声模型与随机源未定义，H1/H2 的配对统计量未定义或未报告逐种子结果，H3 三类偏差口径缺失导致不可判定；Double Q 在无自举 bandit 中的机制差异未论证，baseline 的有效学习率/更新预算匹配不足；表1/表2 未在稿件中提供，参考文献、数据/代码可用性和来源映射缺失，标题/作者元数据及正文占位符未清理。平均分 0.37。当前证据只能支持描述性初步观察，不足以支持核心结论，但问题可通过补充方法定义、逐种子配对分析、匹配基线/消融、完整表格与引用/来源映射等重大修改解决。

未发现明确标记为 critical 的问题，但存在多项 major 问题，且证据不足以支持核心结论，按规则不得 accept。稿件需要重大修改：补充可复现的奖励生成与随机数控制、明确并报告 H1/H2 的配对统计量、定义或删除 H3、论证 Double Q 机制并增加匹配有效更新预算的对照、补齐表1/表2、参考文献及数据/代码可用性映射。因此决定为 major_revision。
