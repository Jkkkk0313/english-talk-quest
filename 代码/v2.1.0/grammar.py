"""离线语法纠错：用一组正则规则检查中国学生最常犯的英语错误。

v1.1 新增模块。规则表 RULES 的每一项是
(pattern 正则, replacement 替换, explain 中文解释)，
新增规则只要往表里追加一行，不需要改任何判断逻辑。
"""

import re

RULES = [
    (r"\bi\b", "I", "第一人称代词 I 在任何位置都要大写。"),
    (r"\bI want\b", "I'd like", "点单、请求场景用 I'd like 比 I want 更礼貌。"),
    (r"\bI am agree\b", "I agree", "agree 本身是动词，前面不加 am。"),
    (r"\bHow much it cost\b", "How much does it cost", "特殊疑问句需要助动词 does。"),
    (r"\b(tell me|know)\s+where\s+(is|are)\s+the\b", r"\1 where the", "间接疑问句要用陈述语序：where the museum is。"),
    (r"\bmore better\b", "better", "better 已经是比较级，不再加 more。"),
    (r"\bdiscuss about\b", "discuss", "discuss 是及物动词，后面不加 about。"),
    (r"\bI very like\b", "I really like", "very 不能直接修饰动词，程度副词用 really。"),
    (r"\bopen the light\b", "turn on the light", "开灯是 turn on the light，不是 open。"),
    (r"\bI have (\d+) years? old\b", r"I am \1 years old", "年龄用 be 动词：I am 20 years old。"),
    (r"\baccording to my opinion\b", "in my opinion", "固定说法是 in my opinion。"),
    (r"\blook forward to meet\b", "look forward to meeting", "look forward to 后面接动名词。"),
    (r" {2,}", " ", "句中保留一个空格即可。"),
]

HAS_CHINESE = re.compile(r"[\u4e00-\u9fff]")


def check(text):
    """返回问题列表 [(原文片段, 建议写法, 中文解释), ...]，最多保留 3 条。"""
    issues = []
    for pattern, replacement, explain in RULES:
        for match in re.finditer(pattern, text):
            wrong = match.group(0)
            if pattern == r" {2,}":
                continue  # 多余空格不当作语法错误展示，只自动清理
            issues.append((wrong, match.expand(replacement), explain))
            if len(issues) >= 3:
                return issues
    return issues


def correct(text):
    """按规则表逐条修正，返回修正后的整句。"""
    fixed = text
    for pattern, replacement, _ in RULES:
        fixed = re.sub(pattern, replacement, fixed)
    return fixed.strip()


def has_chinese(text):
    """判断输入里是否混入中文，用于提示"请用英文作答"。"""
    return bool(HAS_CHINESE.search(text))