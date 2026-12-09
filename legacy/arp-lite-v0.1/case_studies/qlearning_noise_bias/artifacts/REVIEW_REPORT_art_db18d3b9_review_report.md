# Review Report

- 稿件输入：art_05dcb6a6, art_49b77ac6, art_7d7c65dc, art_55ff1f85
- 修改轮次：1
- 平均分：0.30
- 决定：**major_revision**

## 审稿人意见
### 方法（score=0.2）
方法维度未达到可发表标准：核心偏差指标B口径为null却报告bias比较，Double Q-learning更新规则不完整，D_s与表1差符号口径矛盾，且缺少与已有方法的差异论证。上一轮关于奖励公式标注null、H1弱化为聚合比较、H2降级未检验的修改已按材料限制处理，但上述新问题仍使方法成立性与结论可解释性不足。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| method_error | critical | Method明确写“主偏差B口径为null，需预定义C_all/C_max/C_greedy”，但Results与Discussion仍报告并比较bias及bias差。由于核心指标B未定义，无法判断表1的bias数值含义，也无法核对H1的方 | 在Method中给出B的精确定义（是有符号偏差还是绝对偏差、针对全动作/最大Q值/贪心动作中的哪一种），并给出C_all/C_max/C_greedy规则；据此 |
| algorithm_error | major | Double Q-learning实现规则不完整：Method只给出Q1(0)=Q2(0)=0、以0.5概率更新Q1否则Q2、按(Q1+Q2)/2选动作，未给出更新目标值如何使用另一张Q表、更新方向及行为策略等细节，无法确认候选实现是标准D | 在Method中补全Double Q-learning更新公式（包括目标值、更新表选择、动作选择规则）并与Q-learning并列；若材料缺失，则标null并声 |
| method_error | major | 符号口径矛盾：Method定义D_s(σ)=B_{Q,s}(σ)-B_{DQ,s}(σ)，正值表示Double Q偏差更低；Results说明表1 bias差为候选聚合bias减基线聚合bias。以0.5档为例，表1候选bias=0.000 | 统一D_s与表1差的符号，明确bias定义，并据此重算或重述H1；若无法统一，删除“偏差抑制/偏差更低/趋势”结论，仅报告无方向性描述。 |
| related_work | major | 材料明确不引入文献，Introduction未提供与已有Q-learning/Double Q-learning方法的差异论证，也未说明本文相对已有工作的贡献；来源未提供。因此无法评估方法新颖性与差异是否充分。 | 若本文定位为内部复现/实证报告，在Introduction明确声明并限定贡献范围；否则补充与已有方法的差异讨论及可核验来源；来源未提供时写“未提供来源”，不得编 |
| method_error | minor | Method称方案文本中4000步/种子0–2与实际执行不一致处从执行记录，实际配置为6000步/种子{0,1,2,99}，但未说明偏离方案的原因及其对假设检验的影响。 | 在Method明确最终执行配置，并说明与方案文本不一致的原因及对比较结论的影响；若无法说明，将结论限定为实际执行配置下的探索性结果，不声称验证原方案。 |

### 实验维度（score=0.35）
上一轮方法问题中，噪声模型缺失已以 null 标明不可复现、H1 已弱化为聚合均值比较、H2 已降级为未检验，按要求不再重复。实验维度上，Q-learning 基线存在且表1聚合 RMSE 数值支持候选更低的描述性观察；但主偏差口径、噪声映射/随机源、逐种子配对结果及收敛步等指标定义仍缺失，导致不可复现且无法验证配对结论。建议大修后重审。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| experiment_support | major | Method/Results 将奖励生成公式、0.5/2.0 噪声参数映射、奖励随机源与 Q* 耦合、主偏差 B 及 C_all/C_max/C_greedy 规则标为 null；因此表1的 bias 字段和 H1 相关比较缺少可核对定义， | 在 Method/附录中给出上述缺失定义（奖励分布与噪声映射、随机源与种子耦合、B 及三类口径）；若材料确实未提供，则保留 null，并在 Results 中不 |
| experiment_support | major | 结果表1的 bias 差明确为候选聚合 bias 减基线聚合 bias，而 Method 中 D_s 定义为 B_Q-B_DQ；二者符号方向相反，且主偏差 B 未定义，读者无法判断 0.089048/0.254845 对应偏差抑制、绝对偏差 | 明确表1 bias 的物理定义（有符号/绝对、贪心/全动作、聚合规则），并在表头或正文给出与 D_s 的符号关系；若无法定义 B，则删除对 bias 差方向的解 |
| experiment_support | major | 材料清单列有 raw_runs.csv/metrics_by_seed.csv（如 art_79987e4d、art_8688979d 等），但 Results 仅给部分逐种子示例，未报告完整的逐种子 B_Q/B_DQ、RMSE_Q/RMS | 从已列出的逐种子结果/原始数据中补全表格：每个噪声档、每个种子的 Q 与 Double Q 的 bias、RMSE、收敛步，以及 D_s 和 ΔRMSE_s；若 |
| experiment_support | minor | Experiments 声称指标包括策略收益与收敛步，但 Results 未报告策略收益；表2出现收敛步 35 但未定义收敛判据、阈值或计算窗口，指标不可复核。 | 补充策略收益结果，或从指标列表中删除；定义收敛步的判据（阈值、窗口、终止条件）并据此标注表2，若无法定义则删除收敛步数值。 |

### 写作维度：结构、图表与正文一致性、引用规范、表述准确性（score=0.35）
上一轮三项方法问题在稿件中已分别以标null并声明不可复现、弱化H1为聚合均值比较、将H2记为未检验处理，视为已解决，本轮不重复。写作维度仍存在假设编号未定义、表1/表2未插入且表注聚合规则缺失、元语言混入正文、内部Artifact来源未按规范引用等主要问题，未达到可发表标准。

| 类别 | 严重度 | 问题 | 要求 |
|---|---|---|---|
| paper_structure | major | 摘要、Results、Discussion反复引用H1-H3，但正文没有在Introduction或Method中完整列出H1-H3的命题、比较对象、指标与判定口径，假设编号悬空，读者无法对应。 | 在Introduction或Method中新增“假设”段落，逐条写出H1-H3的完整陈述、变量、方向与判定规则；对因口径缺失而无法检验的假设，在同一处明确标注“ |
| figure_inconsistency | major | 正文多次引用“结果表1”“结果表2”，但稿件未插入表格本身，仅以文字摘述若干数值；表1的聚合统计量（候选/基线bias与RMSE是何种聚合、样本数n）和表2“部分逐种子”的覆盖范围均未在表注中定义，无法核对图表与正文一致性。 | 在Results中插入表1和表2，表1表注定义bias/RMSE的计算公式、符号方向、聚合函数与样本数，表2表注列出包含的噪声档、种子、方法及字段范围；若材料未 |
| figure_inconsistency | minor | 摘要称表2给出部分逐种子bias、RMSE与收敛步，但正文只列DQL seed0的bias/RMSE/收敛步及个别seed99的bias，未说明这些示例是否代表表2全部“部分”内容，也未列基线对应字段，示例与表2完整内容无法对应。 | 在表2中完整列出所有已提供的逐种子字段（至少方法、种子、噪声档、bias、RMSE、收敛步），正文只引用表中可见值；若材料仅提供部分字段，在表2表注明确“仅包含 |
| paper_structure | major | 稿件大量使用数据审计/元审稿语言，如标题“未提供来源”、摘要和正文中的“null”“材料要求”“从执行记录”“来源未提供”“不编造作者、DOI、URL或期刊”等，结构上更像内部报告而非规范学术论文，破坏摘要、方法、结果与讨论的学术表述。 | 重写相关段落：标题改用研究主题或标注“未提供标题”；摘要只保留研究问题、数据、主要发现与限制；将缺失项集中到Limitations，用“未提供/不可获得”而非“ |
| citation_error | major | 正文声称所有事实与数字来自内部材料，但没有在Method、Experiments、Results中按Artifact ID或引用标注具体来源；稿件内也没有呈现材料与来源表，引用规范不足。 | 在首次使用数据处标注材料表中列出的对应Artifact ID（仅使用材料中已有的ID），并在文末增加“材料与来源”表列出Artifact ID、类型和文件；不得 |
| citation_error | minor | 稿件无外部文献引用且无参考文献列表；材料说明未提供外部文献来源，但正文仅反复写“来源未提供”，未以规范声明说明本文不引用外部文献，引用政策不清晰。 | 在Introduction或文末明确声明“未提供外部文献来源，本文不引用外部文献”，并保留内部材料Artifact ID表；若后续补充文献，须逐条核验，不得编造 |
| paper_structure | minor | 结构缺少独立的Conclusion章节，Discussion与Limitations混合，结论仅以“仅作初步证据”等短语出现，未形成与已报告聚合结果和未检验假设相对应的明确结论。 | 增加简短Conclusion或在Discussion末尾给出明确结论，限定于已报告的聚合RMSE观察，并逐条对应H1-H3的已检验/未检验状态，不引入新结果。 |

## 汇总问题
| 类别 | 严重度 | 目标模块 | 问题 |
|---|---|---|---|
| method_error | critical | RESEARCH | Method明确写“主偏差B口径为null，需预定义C_all/C_max/C_greedy”，但Results与Discussion仍报告并比较bias及bias差。由于核心指标B未定义，无法判断表1的bias数值含义，也无法核对H1的方 |
| algorithm_error | major | RESEARCH | Double Q-learning实现规则不完整：Method只给出Q1(0)=Q2(0)=0、以0.5概率更新Q1否则Q2、按(Q1+Q2)/2选动作，未给出更新目标值如何使用另一张Q表、更新方向及行为策略等细节，无法确认候选实现是标准D |
| method_error | major | RESEARCH | 符号口径矛盾：Method定义D_s(σ)=B_{Q,s}(σ)-B_{DQ,s}(σ)，正值表示Double Q偏差更低；Results说明表1 bias差为候选聚合bias减基线聚合bias。以0.5档为例，表1候选bias=0.000 |
| related_work | major | IDEA | 材料明确不引入文献，Introduction未提供与已有Q-learning/Double Q-learning方法的差异论证，也未说明本文相对已有工作的贡献；来源未提供。因此无法评估方法新颖性与差异是否充分。 |
| experiment_support | major | RESEARCH | Method/Results 将奖励生成公式、0.5/2.0 噪声参数映射、奖励随机源与 Q* 耦合、主偏差 B 及 C_all/C_max/C_greedy 规则标为 null；因此表1的 bias 字段和 H1 相关比较缺少可核对定义， |
| experiment_support | major | RESEARCH | 结果表1的 bias 差明确为候选聚合 bias 减基线聚合 bias，而 Method 中 D_s 定义为 B_Q-B_DQ；二者符号方向相反，且主偏差 B 未定义，读者无法判断 0.089048/0.254845 对应偏差抑制、绝对偏差 |
| experiment_support | major | RESEARCH | 材料清单列有 raw_runs.csv/metrics_by_seed.csv（如 art_79987e4d、art_8688979d 等），但 Results 仅给部分逐种子示例，未报告完整的逐种子 B_Q/B_DQ、RMSE_Q/RMS |
| paper_structure | major | WRITING | 摘要、Results、Discussion反复引用H1-H3，但正文没有在Introduction或Method中完整列出H1-H3的命题、比较对象、指标与判定口径，假设编号悬空，读者无法对应。 |
| figure_inconsistency | major | WRITING | 正文多次引用“结果表1”“结果表2”，但稿件未插入表格本身，仅以文字摘述若干数值；表1的聚合统计量（候选/基线bias与RMSE是何种聚合、样本数n）和表2“部分逐种子”的覆盖范围均未在表注中定义，无法核对图表与正文一致性。 |
| paper_structure | major | WRITING | 稿件大量使用数据审计/元审稿语言，如标题“未提供来源”、摘要和正文中的“null”“材料要求”“从执行记录”“来源未提供”“不编造作者、DOI、URL或期刊”等，结构上更像内部报告而非规范学术论文，破坏摘要、方法、结果与讨论的学术表述。 |
| citation_error | major | WRITING | 正文声称所有事实与数字来自内部材料，但没有在Method、Experiments、Results中按Artifact ID或引用标注具体来源；稿件内也没有呈现材料与来源表，引用规范不足。 |
| method_error | minor | RESEARCH | Method称方案文本中4000步/种子0–2与实际执行不一致处从执行记录，实际配置为6000步/种子{0,1,2,99}，但未说明偏离方案的原因及其对假设检验的影响。 |
| experiment_support | minor | RESEARCH | Experiments 声称指标包括策略收益与收敛步，但 Results 未报告策略收益；表2出现收敛步 35 但未定义收敛判据、阈值或计算窗口，指标不可复核。 |
| figure_inconsistency | minor | WRITING | 摘要称表2给出部分逐种子bias、RMSE与收敛步，但正文只列DQL seed0的bias/RMSE/收敛步及个别seed99的bias，未说明这些示例是否代表表2全部“部分”内容，也未列基线对应字段，示例与表2完整内容无法对应。 |
| citation_error | minor | WRITING | 稿件无外部文献引用且无参考文献列表；材料说明未提供外部文献来源，但正文仅反复写“来源未提供”，未以规范声明说明本文不引用外部文献，引用政策不清晰。 |
| paper_structure | minor | WRITING | 结构缺少独立的Conclusion章节，Discussion与Limitations混合，结论仅以“仅作初步证据”等短语出现，未形成与已报告聚合结果和未检验假设相对应的明确结论。 |

## 主编意见
三位审稿人平均分0.30。方法维度存在 critical 问题：主偏差指标 B 的口径为 null，但 Results 与 Discussion 仍报告并比较 bias 及 bias 差，导致核心指标不可解释，H1 方向与结论无法核对。另有 Double Q-learning 更新规则不完整、D_s 与表1 bias 差符号口径矛盾、实验定义与逐种子配对数据缺失、写作中假设编号和表格/来源引用不规范等 major/minor 问题。

存在 critical 问题，按规则不得 accept；核心 bias 结论缺乏可定义、可核对证据，实验不可完全复现，证据不足以支持依赖 bias 比较和 H1-H3 的核心结论。问题可通过补充定义、统一符号、重报表1/H1、补全算法与逐种子结果、规范写作和来源引用进行大修后重审，因此决定 major_revision。
