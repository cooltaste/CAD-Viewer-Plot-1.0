# -*- coding: utf-8 -*-
"""出方案本排序引擎。

三套规则：
 A. 建筑工程单专业图序：封面→目录→设计说明→总平面→平面(一层二层...)→立面→剖面→大样→详图
 B. 多专业分组：建筑/建施→结构/结施→水电/电施→水施→暖通/暖施→动力/动施；
    每类内部按 A (室内设计图则按 C)，一类排完接下一类。
 C. 室内设计图：先分层(一层平面→吊顶→开关→电路→水路，再二层三层…屋面)，最后大样。
    同层内次序：原始结构→墙体定位→平面布置→吊顶布置→地面材质。
 大样/详图内部：按比例尺分母降序(1:50 在 1:10 前)。

对外接口：sort_items(items) -> 排好序的 items（原地不变，返回新列表）。
items 元素为 dict: {'frame':(x0,y0,x1,y1), 'name':图名, 'texts':[图框内文字...]}
缺字段时用 name 兜底。
"""
import re

# ---- 专业优先级（规则B） ----
DISCIPLINE = [
    ('建筑', ['建施', '建筑', 'architect']),
    ('结构', ['结施', '结构', 'struct']),
    ('电气', ['电施', '电气', '强电', '弱电', '照明', 'lectric']),
    ('给排水', ['水施', '给排水', '排水', '给水', '水路', '消防水', 'plumb']),
    ('暖通', ['暖施', '暖通', '通风', '空调', 'hvac']),
    ('动力', ['动施', '动力', '动力站']),
]
# 室内装修归入建筑
INTERIOR_HINT = ['装修', '装饰', '室内', '吊顶', '地面材质', '墙体定位', '原始结构']

# ---- 图类优先级（规则A） ----
# 数字越小越靠前
CATEGORY = {
    '封面': 0, '目录': 1, '设计说明': 2, '总平面': 3,
    '平面': 4, '立面': 5, '剖面': 6, '大样': 7, '详图': 8, '其他': 9,
}
# 同层内图类次序（规则C + 用户补充：原始结构→墙体定位→平面布置→吊顶→地面材质→开关→电路→水路）
SUBCATEGORY = [
    ('原始结构', ['原始结构', '原始建筑', '原始平面']),
    ('墙体定位', ['墙体定位', '隔墙定位', '放线']),
    ('平面布置', ['平面布置', '平面布置图']),  # 严格：只认“平面布置”，不含宽泛“布置图”
    ('吊顶', ['吊顶', '天花', '顶棚']),
    ('地面材质', ['地面材质', '材质', '铺装', '地面']),
    ('开关', ['开关']),
    ('电路', ['电路', '电气', '电施', '照明', '强弱电']),
    ('水路', ['水路', '给排水', '水施']),
]

CN_NUM = {'地下': -1, '负': -1, '底': -1,
          '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6,
          '七': 7, '八': 8, '九': 9, '十': 10}
ROOF_HINT = ['屋面', '屋顶', '阁楼', '顶层', '天面']


def _norm(s):
    return (s or '').replace(' ', '').replace('　', '').replace('\n', '')


def detect_discipline(text):
    t = _norm(text)
    for i, (label, kws) in enumerate(DISCIPLINE):
        for kw in kws:
            if kw in t:
                return i
    # 室内图 → 归建筑但标记为室内（返回建筑序0，靠 is_interior 判定）
    return 0


def is_interior(name, texts):
    t = _norm(name) + ''.join(_norm(x) for x in (texts or []))
    return any(h in t for h in INTERIOR_HINT)


def detect_category(name):
    t = _norm(name)
    # 先判特殊页
    if '封面' in t: return '封面'
    if '目录' in t: return '目录'
    if '设计说明' in t or ('说明' in t and '图' not in t): return '设计说明'
    if '总平面' in t or ('总图' in t): return '总平面'
    if '大样' in t: return '大样'
    if '详图' in t or '节点' in t: return '详图'
    if '立面' in t: return '立面'
    if '剖面' in t or '剖视' in t: return '剖面'
    if any(k in t for k in ('平面', '布置', '原始结构', '墙体定位', '吊顶', '天花',
                             '地面材质', '铺装', '开关', '电路', '水路', '给排水')):
        return '平面'
    return '其他'


def detect_subcategory(name):
    t = _norm(name)
    for i, (label, kws) in enumerate(SUBCATEGORY):
        for kw in kws:
            if kw in t:
                return i
    return 99


def detect_floor(name):
    """返回楼层号。地下/负=负数；地上=正数；屋面/阁楼=900+；无楼层=None。"""
    t = _norm(name)
    if any(h in t for h in ROOF_HINT):
        return 900  # 屋面/阁楼排最后
    # 地下X层 / 负X层 / B1
    m = re.search(r'(地下|负|B)([一二三四五六七八九十\d]+)层', t)
    if m:
        n = CN_NUM.get(m.group(2), int(m.group(2)) if m.group(2).isdigit() else 1)
        return -n
    m = re.search(r'B(\d+)', t, re.I)
    if m:
        return -int(m.group(1))
    if '地下层' in t or '地下室' in t:
        return -1
    # 第X层 / X层 / XF
    m = re.search(r'(?:地上)?([一二三四五六七八九十\d]+)层', t)
    if m:
        g = m.group(1)
        return CN_NUM.get(g, int(g) if g.isdigit() else 99)
    # 标准层
    if '标准层' in t:
        return 50
    # 纯数字层号 1F 2F
    m = re.search(r'(\d+)\s*[Ff]', t)
    if m:
        return int(m.group(1))
    return None


def detect_scale(name, texts):
    """解析比例尺分母（大样/详图用）。找不到返回 None。"""
    t = _norm(name) + ''.join(_norm(x) for x in (texts or []))
    m = re.search(r'[1lI]:[1lI]?[:：]?\s*(\d{1,4})', t)
    if m:
        return int(m.group(1))
    m = re.search(r'(\d{1,4})\s*[:：]\s*1', t)
    if m:
        return int(m.group(1))
    m = re.search(r'[Ss][Cc][Aa][Ll][Ee].*?1[\/:](\d{1,4})', t)
    if m:
        return int(m.group(1))
    return None


def sort_key(item, interior):
    name = item.get('name', '')
    texts = item.get('texts', []) or []
    disc = detect_discipline(name + ''.join(texts))
    # 室内装修图里“原始结构图”含“结构”二字，但属建筑/装修专业，不能拆到结施
    if interior and is_interior(name, texts):
        disc = 0
    cat = detect_category(name)
    sub = 9
    for i, (label, kws) in enumerate(SUBCATEGORY):
        if any(k in _norm(name) for k in kws):
            sub = i
            break
    # 提取楼层（屋面/阁楼=900 排最后；无楼层=500 中性）
    t = _norm(name)
    floor = detect_floor(name)
    if floor is None:
        floor = 500  # 无楼层的页(封面/目录/说明/总平面)排各自大类内

    scale = detect_scale(name, texts)
    # 大样/详图：比例尺分母降序 -> 用 -scale
    scale_key = -(scale or 0)  # 有比例分母的排前，分母大的更前

    # 构造排序键
    if interior:
        # 室内图：专业组 → 大类(封面目录说明总平面在前,平面类,大样详图最后)
        # 平面类内部：楼层 → 同层子次序
        cat_rank = CATEGORY.get(cat, 9)
        # 大样详图保持最后
        return (disc, cat_rank, floor if cat == '平面' else 0,
                sub if cat == '平面' else 0, scale_key, name)
    else:
        return (disc, CATEGORY.get(cat, 9), floor or 0, sub, scale_key, name)


def sort_items(items, force_interior=None):
    interior = force_interior
    if interior is None:
        interior = any(is_interior(it.get('name', ''), it.get('texts', [])) for it in items)
    return sorted(items, key=lambda it: sort_key(it, interior))
