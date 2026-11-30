#!/usr/bin/env python3
"""
古法身韵8月销售看板 - 日报截图生成器
从 data.js 读取数据生成白底简洁风格的日报截图
"""

import json, os, re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch
import numpy as np
from datetime import datetime

# ===== 配置（路径自适应，本地与 GitHub Actions 通用） =====
_HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.environ.get('SHOT_OUT_DIR', _HERE)
DATA_JS_PATH = os.environ.get('DATA_JS_PATH', os.path.join(_HERE, 'data.js'))

def _find_font():
    import glob
    cands = [
        '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
        '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/truetype/arphic/uming.ttc',
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    for pat in ('/usr/share/fonts/**/*CJK*', '/usr/share/fonts/**/*wqy*', '/usr/share/fonts/**/*.ttc'):
        hits = glob.glob(pat, recursive=True)
        if hits:
            return sorted(hits)[0]
    raise RuntimeError('未找到中文字体，请安装 fonts-wqy-microhei')

FONT_PATH = _find_font()

# ===== 中文字体设置 =====
prop = fm.FontProperties(fname=FONT_PATH)
plt.rcParams['axes.unicode_minus'] = False

# ===== 颜色主题 =====
BG = '#FFFFFF'
CARD_BG = '#F7F8FC'
DARK_TEXT = '#1A1A2E'
MID_TEXT = '#4A4A6A'
LIGHT_TEXT = '#8888A0'
BLUE = '#3B82F6'
GREEN = '#10B981'
GOLD = '#F59E0B'
RED = '#EF4444'
PURPLE = '#8B5CF6'
DIVIDER = '#E5E7EB'

def parse_data_js(path):
    """从 data.js 解析 DASHBOARD_DATA"""
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 提取 JSON 部分
    match = re.search(r'(?:const|var|let)\s+DASHBOARD_DATA\s*=\s*(\{.*?\});\s*$', content, re.DOTALL)
    if not match:
        raise ValueError("无法从 data.js 解析 DASHBOARD_DATA")
    
    return json.loads(match.group(1))

def generate_screenshot(data=None):
    """生成日报截图"""
    if data is None:
        data = parse_data_js(DATA_JS_PATH)
    
    # 提取数据（适配 data.js 结构 - 与 script.js 一致）
    last_updated = data.get('lastUpdated', '')
    summary = data['summary']
    targets = data['targets']
    team = {t['name']: t for t in data['team']}
    channels = data.get('channels', {'regular': [], 'live': []})
    daily_trend = data['dailyTrend']
    
    # 计算关键指标
    total_amount = summary['totalCompleted']
    total_orders = summary['totalOrders']
    total_regular = sum(ch['amount'] for ch in channels.get('regular', []))
    total_live = sum(ch['amount'] for ch in channels.get('live', []))
    total_leads = summary['leadsCompleted']
    avg_order = summary['avgOrderValue']
    
    # 每日数据 - 兼容 "8/26" 和 "2026-08-26" 两种格式
    daily = {}
    for d in daily_trend:
        date_str = d['date']
        # 兼容 "09/01" / "2026-09-01" / "9/1" 等格式，提取 月/日
        month_num = None
        if '-' in date_str and len(date_str.split('-')) == 3:
            month_num = date_str.split('-')[1].lstrip('0')
            day_num = date_str.split('-')[2].lstrip('0')
        elif '/' in date_str:
            month_num = date_str.split('/')[0].lstrip('0')
            day_num = date_str.split('/')[1].lstrip('0')
        else:
            day_num = date_str
        daily[day_num] = {
            'total': d['total'],
            'regular': d['regular'],
            'live': d['live'],
            'month': month_num,
        }
    
    # 渠道数据
    channel_reg = {}
    for ch in channels.get('regular', []):
        channel_reg[ch['name']] = {'amount': ch['amount'], 'orders': ch['orders']}
    
    channel_live = {}
    for ch in channels.get('live', []):
        channel_live[ch['name']] = {'amount': ch['amount'], 'orders': ch['orders']}
    
    # 构建 report 结构 —— 从 data.team 遍历所有成员（叶/武/张涵之）
    person = {}
    team = data.get('team', [])
    for m in team:
        person[m['name']] = {
            'total': m.get('completed', 0),
            'orders': m.get('orders', 0),
            'target': m.get('target', 0),
            'regular': m.get('regular', {}).get('completed', 0),
            'regular_orders': m.get('regular', {}).get('orders_completed', 0),
            'live': m.get('live', {}).get('completed', 0),
            'live_orders': m.get('live', {}).get('orders_completed', 0),
            'leads': m.get('leads', 0),
        }
    # 数据所属月份（优先取 data.month，其次取 dailyTrend 首日，兜底当月）
    data_month = None
    if data.get('month'):
        try:
            data_month = int(str(data['month']).split('-')[1])
        except Exception:
            data_month = None
    if data_month is None and daily_trend:
        first = str(daily_trend[0].get('date', ''))
        try:
            data_month = int(first.split('/')[0]) if '/' in first else int(first.split('-')[1])
        except Exception:
            data_month = None
    if data_month is None:
        data_month = datetime.now().month

    r = {
        'last_updated': last_updated,
        'data_month': data_month,
        'total_amount': total_amount,
        'total_orders': total_orders,
        'total_regular': total_regular,
        'total_live': total_live,
        'leads': total_leads,
        'avg_order': avg_order,
        'person': person,
        'daily': daily,
        'channel_reg': channel_reg,
        'channel_live': channel_live,
    }
    
    return render_screenshot(r)

def render_screenshot(r):
    """渲染截图"""
    # 获取今天日期
    today = datetime.now().strftime('%Y年%m月%d日')
    today_short = datetime.now().strftime('%Y%m%d')
    
    fig = plt.figure(figsize=(10.8, 21), facecolor=BG, dpi=150)
    y_cursor = 0.975

    def add_text(y, text, size=14, color=DARK_TEXT, ha='center', va='top', weight='normal', x=0.5):
        fp = fm.FontProperties(fname=FONT_PATH, weight=weight, size=size)
        fig.text(x, y, text, fontproperties=fp, color=color, ha=ha, va=va)

    def add_card(x, y, w, h, fc=CARD_BG):
        ax = fig.add_axes([x, y, w, h], facecolor='none')
        ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis('off')
        rect = FancyBboxPatch((0.02,0.05), 0.96, 0.9, boxstyle="round,pad=0.03",
                              facecolor=fc, edgecolor='none')
        ax.add_patch(rect)
        return ax

    # ===== TITLE =====
    add_text(y_cursor, f"古法身韵 · {r.get('data_month', datetime.now().month)}月销售日报", size=28, weight='bold', color=DARK_TEXT)
    y_cursor -= 0.018
    add_text(y_cursor, today, size=14, color=LIGHT_TEXT)
    y_cursor -= 0.022

    # ===== Divider =====
    ax_d = fig.add_axes([0.06, y_cursor, 0.88, 0.001], facecolor=DIVIDER); ax_d.axis('off')
    y_cursor -= 0.025

    # ===== 3 KPI CARDS =====
    kpi_data = [
        ('总业绩', f"¥{r['total_amount']/10000:.1f}万", f"目标{r['total_amount']/600000*100:.1f}%", BLUE),
        ('总成交', f"{r['total_orders']}单", f"客单¥{r['total_amount']/r['total_orders']:,.0f}", GREEN),
        ('总留资', f"{r['leads']}条", f"目标{r['leads']/1010*100:.0f}%", GOLD),
    ]
    for i, (label, value, sub, color) in enumerate(kpi_data):
        x = 0.04 + i * 0.32
        ax = add_card(x, y_cursor - 0.085, 0.30, 0.085)
        ax.text(0.5, 0.78, label, fontproperties=fm.FontProperties(fname=FONT_PATH, size=12), color=LIGHT_TEXT, ha='center', va='center')
        ax.text(0.5, 0.48, value, fontproperties=fm.FontProperties(fname=FONT_PATH, size=20, weight='bold'), color=color, ha='center', va='center')
        ax.text(0.5, 0.15, sub, fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=MID_TEXT, ha='center', va='center')
    y_cursor -= 0.11

    # ===== OVERALL PROGRESS =====
    add_text(y_cursor, '总体完成进度', size=16, weight='bold', ha='left', x=0.06, color=DARK_TEXT)
    y_cursor -= 0.018

    progress_items = [
        ('总业绩', r['total_amount'], 600000, BLUE, '¥60万'),
        ('常规业绩', r['total_regular'], 371396, GREEN, '¥37.1万'),
        ('直播业绩', r['total_live'], 228000, GOLD, '¥22.8万'),
        ('总留资', r['leads'], 1010, PURPLE, '1010条'),
    ]

    for i, (label, current, target, color, target_str) in enumerate(progress_items):
        col = i % 2
        row = i // 2
        x = 0.04 + col * 0.47
        y = y_cursor - 0.085 - row * 0.09
        w, h = 0.44, 0.08
        
        ax = add_card(x, y, w, h)
        pct = current / target * 100
        
        # Label + percentage
        ax.text(0.06, 0.78, label, fontproperties=fm.FontProperties(fname=FONT_PATH, size=11), color=MID_TEXT, va='center')
        ax.text(0.94, 0.78, f"{pct:.1f}%", fontproperties=fm.FontProperties(fname=FONT_PATH, size=14, weight='bold'), color=color, ha='right', va='center')
        
        # Progress bar
        bar_y = 0.3
        bar_h = 0.2
        ax.add_patch(FancyBboxPatch((0.06, bar_y), 0.72, bar_h, boxstyle="round,pad=0.02",
                                    facecolor='#E5E7EB', edgecolor='none'))
        fill_w = 0.72 * min(pct/100, 1)
        ax.add_patch(FancyBboxPatch((0.06, bar_y), fill_w, bar_h, boxstyle="round,pad=0.02",
                                    facecolor=color, edgecolor='none', alpha=0.8))
        
        # Current value
        if label == '总留资':
            val_str = f"{int(current)}/{target_str}"
        else:
            val_str = f"¥{current/10000:.1f}万/{target_str}"
        ax.text(0.94, 0.38, val_str, fontproperties=fm.FontProperties(fname=FONT_PATH, size=8), color=LIGHT_TEXT, ha='right', va='center')

    y_cursor -= 0.20

    # ===== PERSON PROGRESS =====
    add_text(y_cursor, '个人进度', size=16, weight='bold', ha='left', x=0.06, color=DARK_TEXT)
    y_cursor -= 0.018

    # 成员顺序：叶、武、张；配色 叶蓝/武绿/张橙
    person_colors = [('叶小鲲', BLUE), ('武艳阳', GREEN), ('张涵之', '#f59e0b'), ('刘蓉', '#06b6d4')]
    for person, color in person_colors:
        if person not in r['person']:
            continue
        s = r['person'][person]
        has_target = (s.get('target', 0) or 0) > 0
        target = s.get('target', 0) or 300000
        rate = s['total'] / target * 100 if has_target else 0
        
        ax = add_card(0.04, y_cursor - 0.105, 0.92, 0.105)
        ax.text(0.06, 0.82, person, fontproperties=fm.FontProperties(fname=FONT_PATH, size=16, weight='bold'), color=DARK_TEXT, va='center')
        ax.text(0.94, 0.82, f"¥{s['total']:,.0f}", fontproperties=fm.FontProperties(fname=FONT_PATH, size=18, weight='bold'), color=color, ha='right', va='center')
        
        if has_target:
            bar_y_pos = 0.52; bar_h = 0.12
            ax.add_patch(FancyBboxPatch((0.06, bar_y_pos), 0.88, bar_h, boxstyle="round,pad=0.02",
                                        facecolor='#E5E7EB', edgecolor='none'))
            fill_w = 0.88 * min(rate/100, 1)
            ax.add_patch(FancyBboxPatch((0.06, bar_y_pos), fill_w, bar_h, boxstyle="round,pad=0.02",
                                        facecolor=color, edgecolor='none', alpha=0.8))
            ax.text(0.5, bar_y_pos + bar_h/2, f"{rate:.1f}%", fontproperties=fm.FontProperties(fname=FONT_PATH, size=10, weight='bold'), color='white', ha='center', va='center')
        else:
            ax.text(0.5, 0.52, '未设目标 · 仅统计业绩', fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=MID_TEXT, ha='center', va='center')
        
        ax.text(0.06, 0.22, f"常规 ¥{s['regular']:,.0f} ({s['regular_orders']}单)", 
                fontproperties=fm.FontProperties(fname=FONT_PATH, size=11), color=MID_TEXT, va='center')
        ax.text(0.50, 0.22, f"直播 ¥{s['live']:,.0f} ({s['live_orders']}单)", 
                fontproperties=fm.FontProperties(fname=FONT_PATH, size=11), color=GOLD, va='center')
        # 张涵之不统计留资
        if s['leads'] > 0:
            ax.text(0.94, 0.22, f"留资{s['leads']}条", 
                    fontproperties=fm.FontProperties(fname=FONT_PATH, size=11), color=MID_TEXT, ha='right', va='center')
        else:
            ax.text(0.94, 0.22, f"{s['orders']}单", 
                    fontproperties=fm.FontProperties(fname=FONT_PATH, size=11), color=MID_TEXT, ha='right', va='center')
        
        y_cursor -= 0.12
    y_cursor -= 0.015

    # ===== DAILY TREND CHART =====
    add_text(y_cursor, '每日业绩走势', size=16, weight='bold', ha='left', x=0.06, color=DARK_TEXT)
    y_cursor -= 0.015

    ax_chart = fig.add_axes([0.06, y_cursor - 0.22, 0.88, 0.22], facecolor=BG)
    days = sorted(r['daily'].keys(), key=int)
    totals = [r['daily'][d]['total']/10000 for d in days]
    lives = [r['daily'][d]['live']/10000 for d in days]
    regs = [r['daily'][d]['regular']/10000 for d in days]
    labels = []
    for key in days:
        mn = r['daily'][key].get('month')
        if mn:
            labels.append(f"{mn}/{key}")
        else:
            labels.append(key)
    x_pos = np.arange(len(days))

    width = 0.32
    ax_chart.bar(x_pos - width/2, regs, width, label='常规', color=BLUE, alpha=0.8, zorder=3)
    ax_chart.bar(x_pos + width/2, lives, width, label='直播', color=GOLD, alpha=0.8, zorder=3)
    ax_chart.plot(x_pos, totals, 'D-', color=GREEN, linewidth=2.5, markersize=5, zorder=4, label='总计')

    for i, t in enumerate(totals):
        if t > 0.5:
            ax_chart.annotate(f'{t:.1f}', (x_pos[i], t), textcoords="offset points", xytext=(0, 10),
                             fontproperties=fm.FontProperties(fname=FONT_PATH, size=8), color=MID_TEXT, ha='center')

    ax_chart.set_xticks(x_pos)
    ax_chart.set_xticklabels(labels, fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=MID_TEXT)
    ax_chart.set_ylabel('万元', fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=LIGHT_TEXT)
    ax_chart.tick_params(colors=MID_TEXT, labelsize=9)
    ax_chart.spines['top'].set_visible(False); ax_chart.spines['right'].set_visible(False)
    ax_chart.spines['left'].set_color(DIVIDER); ax_chart.spines['bottom'].set_color(DIVIDER)
    ax_chart.grid(axis='y', color='#F0F0F5', linewidth=0.8, zorder=0)
    ax_chart.legend(prop=fm.FontProperties(fname=FONT_PATH, size=10), loc='upper left', frameon=False)
    ax_chart.set_ylim(0, max(totals) * 1.3)
    y_cursor -= 0.25

    # ===== CHANNEL BREAKDOWN =====
    add_text(y_cursor, '渠道明细', size=16, weight='bold', ha='left', x=0.06, color=DARK_TEXT)
    y_cursor -= 0.022

    add_text(y_cursor, '▎常规渠道', size=13, weight='bold', ha='left', x=0.06, color=BLUE)
    y_cursor -= 0.018

    reg_sorted = sorted(r['channel_reg'].items(), key=lambda x: -x[1]['amount'])
    for ch, v in reg_sorted:
        ax = fig.add_axes([0.06, y_cursor - 0.017, 0.88, 0.017], facecolor='none')
        ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis('off')
        ax.text(0.0, 0.5, ch, fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=MID_TEXT, va='center')
        ax.text(0.60, 0.5, f"¥{v['amount']:,.0f}", fontproperties=fm.FontProperties(fname=FONT_PATH, size=10, weight='bold'), color=DARK_TEXT, va='center')
        ax.text(0.82, 0.5, f"{v['orders']}单", fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=MID_TEXT, va='center')
        bar_w = 0.12 * (v['amount'] / reg_sorted[0][1]['amount'])
        ax.add_patch(FancyBboxPatch((0.92, 0.25), 0.12, 0.5, boxstyle="round,pad=0.01", facecolor='#E5E7EB', edgecolor='none'))
        ax.add_patch(FancyBboxPatch((0.92, 0.25), bar_w, 0.5, boxstyle="round,pad=0.01", facecolor=BLUE, edgecolor='none', alpha=0.7))
        y_cursor -= 0.021

    y_cursor -= 0.008
    add_text(y_cursor, '▎直播渠道', size=13, weight='bold', ha='left', x=0.06, color=GOLD)
    y_cursor -= 0.018

    live_sorted = sorted(r['channel_live'].items(), key=lambda x: -x[1]['amount'])
    for ch, v in live_sorted:
        ax = fig.add_axes([0.06, y_cursor - 0.017, 0.88, 0.017], facecolor='none')
        ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis('off')
        ax.text(0.0, 0.5, ch, fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=MID_TEXT, va='center')
        ax.text(0.60, 0.5, f"¥{v['amount']:,.0f}", fontproperties=fm.FontProperties(fname=FONT_PATH, size=10, weight='bold'), color=DARK_TEXT, va='center')
        ax.text(0.82, 0.5, f"{v['orders']}单", fontproperties=fm.FontProperties(fname=FONT_PATH, size=10), color=MID_TEXT, va='center')
        bar_w = 0.12 * (v['amount'] / live_sorted[0][1]['amount'])
        ax.add_patch(FancyBboxPatch((0.92, 0.25), 0.12, 0.5, boxstyle="round,pad=0.01", facecolor='#E5E7EB', edgecolor='none'))
        ax.add_patch(FancyBboxPatch((0.92, 0.25), bar_w, 0.5, boxstyle="round,pad=0.01", facecolor=GOLD, edgecolor='none', alpha=0.7))
        y_cursor -= 0.021

    # ===== FOOTER =====
    y_cursor -= 0.02
    ax_d2 = fig.add_axes([0.06, y_cursor, 0.88, 0.001], facecolor=DIVIDER); ax_d2.axis('off')
    y_cursor -= 0.013
    add_text(y_cursor, '统计叶小鲲+武艳阳+张涵之+刘蓉线上/线下课程业绩 | 不含退款 | 张涵之、刘蓉仅统计业绩不留资', size=9, color=LIGHT_TEXT)

    output_path = os.path.join(OUTPUT_DIR, f'看板日报_{today_short}.png')
    fig.savefig(output_path, dpi=150, facecolor=BG, bbox_inches='tight', pad_inches=0.2)
    plt.close()
    
    return output_path


if __name__ == '__main__':
    output = generate_screenshot()
    print(f"截图已生成: {output}")
