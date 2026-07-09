"""Mock 数据：API 不可用时用于离线演示"""

from typing import Any

from .schemas import AnswerEvalResult, InterviewPlan, MatchAnalysisResult, QuestionListResult


def get_mock_response(prompt: str, schema: type) -> dict[str, Any]:
    name = getattr(schema, "__name__", str(schema))

    if name == "MatchAnalysisResult":
        return {
            "match_score": 68.0,
            "summary": "匹配度68分：具备社团活动策划、社群答疑与数据整理经历，与运营实习的执行类要求部分契合；但缺少互联网线上运营实战、活动复盘与增长分析经验，因此未能达到更高匹配。",
            "strengths": [
                "有社团招新活动的完整参与经历，涵盖宣传、社群答疑和现场执行",
                "具备基础的数据整理意识（收集 300+ 报名信息）",
                "有竞品资料整理和汇报经验，符合岗位中的信息收集要求",
            ],
            "weaknesses": [
                "无正式互联网运营实习经历，对线上活动策划理解可能偏浅",
                "缺少活动效果复盘和数据分析的具体案例",
                "尚未体现内容敏感度和用户增长相关思考",
            ],
            "suggestions": [
                "可迁移：社团招新中的宣传文案、群答疑、报名整理可对应运营的活动执行与社群维护能力",
                "可迁移：课程项目竞品整理经验可对应岗位的信息收集与归纳要求",
                "优先补齐：补充 1 个活动复盘案例（转化数据、改进点），强化数据意识",
                "优先补齐：了解目标公司典型线上活动类型，准备可讨论的运营案例",
            ],
        }

    if name == "QuestionListResult":
        return {
            "questions": [
                {
                    "question": "请详细介绍你在社团新生招募活动中负责的具体工作，以及你个人的贡献是什么？",
                    "focus_point": "项目经历真实性、个人贡献清晰度",
                },
                {
                    "question": "活动中收集到 300 余份报名信息后，你们是如何跟进和转化的？有没有做过效果复盘？",
                    "focus_point": "数据意识、活动复盘能力",
                },
                {
                    "question": "你在课程小组项目中整理竞品资料时，主要关注了哪些维度？得出了什么结论？",
                    "focus_point": "竞品分析能力、信息归纳能力",
                },
                {
                    "question": "如果让你策划一场线上用户增长活动，你会从哪几个步骤入手？",
                    "focus_point": "运营思维、活动策划逻辑",
                },
                {
                    "question": "你为什么想应聘市场运营实习？你认为自己最大的优势是什么？",
                    "focus_point": "求职动机、自我认知",
                },
                {
                    "question": "如果让你负责一次线上活动的用户触达，你会如何设计宣传节奏？",
                    "focus_point": "活动节奏规划、用户触达思路",
                },
                {
                    "question": "你过去经历中，哪一次协作让你印象最深？你在其中扮演什么角色？",
                    "focus_point": "协作能力、角色定位",
                },
                {
                    "question": "面对活动数据不理想时，你会从哪些维度排查原因？",
                    "focus_point": "问题分析、数据复盘意识",
                },
                {
                    "question": "你如何在有限时间内平衡多项活动执行任务？",
                    "focus_point": "时间管理、执行优先级",
                },
            ]
        }

    if name == "InterviewPlan":
        return {
            "match_analysis": get_mock_response(prompt, MatchAnalysisResult),
            "questions": get_mock_response(prompt, QuestionListResult)["questions"],
        }

    if name == "AnswerEvalResult":
        return {
            "score": 42.0,
            "diagnosis": [
                "回答过于笼统，未展开任何具体项目细节",
                "只提到'沟通能力不错'，缺乏事实支撑",
                "未说明个人在社团活动中的具体贡献和成果",
                "未体现与岗位要求的对应关系（活动策划、数据分析等）",
            ],
            "follow_up_risks": [
                "面试官很可能追问：你在社团活动中具体做了什么？",
                "可能被问：300 份报名数据的后续转化情况如何？",
                "可能被问：你提到的沟通能力有什么具体例子？",
            ],
            "optimization_suggestions": [
                "用 STAR 结构重组回答：情境→任务→行动→结果",
                "至少展开一个社团招新项目的具体案例",
                "将个人能力与岗位要求逐条对应",
                "加入量化数据增强说服力",
            ],
            "optimized_answer": (
                "我在社团新生招募活动中负责宣传文案、群答疑和报名整理，收集 300 余份报名信息并协助两场宣讲；"
                "课程项目中完成竞品资料整理与汇报。优势是执行力强、能将活动从策划到落地推进。"
                "[待补充：个人最关键贡献与转化数据]"
            ),
            "details_to_add": [
                "社团招新活动中你个人最关键的贡献是什么？",
                "300 份报名信息的后续转化率和活动效果数据",
                "竞品资料整理中得出的具体结论",
                "一个体现沟通能力的具体场景例子",
            ],
        }

    if name == "CapabilityProfileResult":
        return {
            "summary": "大三学生，具备社团活动策划、宣传文案、社群答疑与数据整理经历，适合运营/活动类实习岗位。",
            "core_skills": ["活动执行", "宣传文案", "社群答疑", "数据整理", "竞品收集"],
            "experience_highlights": [
                "社团招新收集300+报名信息并协助线下宣讲",
                "课程项目竞品资料整理与汇报",
            ],
            "target_job_types": ["市场运营实习", "活动运营实习", "用户运营实习"],
            "search_keywords": ["市场运营 实习", "活动运营 校招", "用户增长 实习"],
        }

    if name == "JobSelectionResult":
        return {
            "jobs": [
                {
                    "source_index": 0,
                    "job_title": "市场运营实习生",
                    "company_name": "某互联网科技",
                    "match_score": 78.0,
                    "recommendation_reason": "岗位强调活动策划与数据整理，与用户社团招新经历高度相关。",
                    "match_points": ["有活动执行与宣传经验", "具备数据整理意识"],
                    "gaps": ["缺少互联网线上运营实战", "无正式实习经历"],
                },
                {
                    "source_index": 1,
                    "job_title": "活动运营实习生",
                    "company_name": "某新媒体公司",
                    "match_score": 74.0,
                    "recommendation_reason": "侧重活动执行与用户增长，匹配用户项目经历。",
                    "match_points": ["有线下活动协助经验", "具备文案能力"],
                    "gaps": ["缺少增长策略相关案例"],
                },
                {
                    "source_index": 2,
                    "job_title": "用户运营实习生",
                    "company_name": "某电商平台",
                    "match_score": 70.0,
                    "recommendation_reason": "社群维护与活动复盘要求与用户背景部分契合。",
                    "match_points": ["有社群答疑经历", "有竞品信息收集经验"],
                    "gaps": ["缺少活动复盘量化结果"],
                },
            ]
        }

    raise ValueError(f"未找到 {schema.__name__} 的 Mock 数据")
