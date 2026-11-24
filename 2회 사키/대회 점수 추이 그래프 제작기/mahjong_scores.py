"""실행: pip install matplotlib 후 python mahjong_scores.py"""
from decimal import Decimal
from pathlib import Path
import re, csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker
ROOT = Path(__file__).resolve().parent
# 팀 이름은 아래 따옴표 안의 표시 이름만 바꾸세요. 왼쪽 ID는 유지합니다.
TEAM_NAMES = {
    '바 팀': 'ヴァース 팀',
    '노 팀': '노텐리치의 품격 팀',
    '죽 팀': '죽창 팀',
    '랜 팀': '랜덤1 팀',
}
SESSION_LABELS = ['선봉', '차봉', '중견', '대장']
# 출력 크기(인치)와 해상도: 기본 1800 × 900 픽셀
FIGSIZE = (12, 6)
DPI = 150
SCORE_INPUT = """
1반장: 바 팀, 죽 팀, 노 팀, 랜 팀
100.0 100.0 100.0 100.0
102.0 100.0 100.0 98.0
99.9 98.9 98.9 102.3
105.1 96.3 97.6 101.0
102.5 96.3 97.6 103.6
107.7 95.0 96.3 101.0
118.3 94.0 96.3 91.4
118.3 102.3 96.3 83.1
116.8 100.8 97.8 83.6 //공탁금 10.0
114.7 110.0 93.8 81.5
113.7 110.0 85.1 91.2
113.7 96.7 98.4 91.2

2반장: 노 팀, 랜 팀, 바 팀, 죽 팀
98.4 91.2 113.7 96.7
104.2 85.4 113.7 96.7
103.2 77.1 113.7 106.0
111.2 69.1 113.7 106.0
111.2 68.1 126.7 94.0
111.7 68.6 125.2 92.5 // 공탁 20.0
111.7 66.0 129.8 92.5
109.1 66.0 132.4 92.5
118.1 57.0 132.4 92.5
116.8 55.7 136.3 91.2
108.8 64.7 136.3 90.2
107.3 65.2 134.8 91.7 // 공탁 10.0
106.7 63.6 134.2 95.5
104.5 72.2 132.0 91.3

3반장: 죽 팀, 랜 팀, 바 팀, 노 팀
91.3 72.2 132.0 104.5
97.1 72.2 132.0 98.7
101.3 72.2 127.8 98.7
101.3 73.8 127.8 97.1
99.8 75.3 126.3 97.6 // 공탁 10.0
98.3 76.8 124.8 98.1 // 공탁 20.0
97.3 78.8 123.8 97.1 // 공탁 30.0
109.2 69.9 123.8 97.1
118.1 66.9 119.9 95.1
118.1 64.0 119.9 98.0
130.4 60.9 116.8 91.9
143.4 56.9 111.8 87.9
143.4 62.4 106.3 87.9
153.4 73.4 106.3 66.9
149.2 73.4 106.3 71.1
146.2 71.4 102.3 80.1
146.2 74.0 99.7 80.1

4반장: 노 팀, 랜 팀, 바 팀, 죽 팀
80.1 74.0 99.7 146.2
80.1 62.0 111.7 146.2
78.1 62.0 113.7 146.2
83.0 57.1 113.7 146.2
83.5 57.6 112.2 144.7 // 공탁 20.0
103.8 51.5 106.1 138.6
116.4 51.5 93.5 138.6
116.4 60.4 84.6 138.6
116.4 60.4 92.3 130.9
114.9 63.4 91.3 130.4
115.4 61.9 91.8 130.9
"""
# SCORE_INPUT에 반장별 팀 순서와 보유 점수를 그대로 붙여 넣으세요.
# 각 반장의 첫 줄은 시작점입니다. 105.2 = 105,200점. // 뒤는 주석입니다.
TEAMS = list(TEAM_NAMES)
rows = []
ends = []
step = 0
h = 0
for line in SCORE_INPUT.strip().splitlines():
    body, _, comment = line.partition('//')
    body = body.strip()
    if not body:
        continue
    header = re.fullmatch(r'(\d+)반장\s*:\s*(.+)', body)
    if header:
        if h:
            if n < 1:
                raise ValueError(f'{h}반장에 국 종료 점수가 없습니다.')
            ends.append(step)
        h += 1
        if int(header[1]) != h or h > len(SESSION_LABELS):
            raise ValueError(f'반장 번호를 확인하세요: {body}')
        order = [s.strip() for s in header[2].split(',')]
        if len(order) != 4 or set(order) != set(TEAMS):
            raise ValueError(f'{h}반장 팀 순서를 확인하세요: {order}')
        n = -1
        continue
    if not h:
        raise ValueError('첫 줄에 반장 번호와 팀 순서를 입력하세요.')
    n += 1
    values = body.split()
    if len(values) != 4 or not all(re.fullmatch(r'[+-]?\d+(?:\.\d)?', v) for v in values):
        raise ValueError(f'{h}반장 {n}국: 정수 또는 소수 첫째 자리 점수 4개가 필요합니다.')
    scores = {team: int(Decimal(v) * 1000) for team, v in zip(order, values)}
    if n == 0 and rows:
        for team in TEAMS:
            if rows[-1][team] != scores[team]:
                print(f'{h}반장 시작 {team}: {rows[-1][team]:,} → {scores[team]:,}')
    if n > 0:
        step += 1
    total = sum(scores.values())
    if total != 400000:
        print(f'{h}반장 {n}국: {total:,} ({total-400000:+,}) {comment.strip()}')
    rows.append(dict(step=step, hanchan=h, round=n, **scores, total=total, comment=comment.strip()))
if not rows or n < 1:
    raise ValueError('시작 점수와 국 종료 점수가 필요합니다.')
ends.append(step)
with (ROOT/'mahjong_scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
font=ROOT/'NotoSansCJKkr-Regular.otf'
if font.exists():
    font_manager.fontManager.addfont(str(font))
    plt.rcParams['font.family']=font_manager.FontProperties(fname=str(font)).get_name()
plt.rcParams['axes.unicode_minus']=False
fig,ax=plt.subplots(figsize=FIGSIZE,dpi=DPI)
fig.patch.set_facecolor('#f7f9fc');ax.set_facecolor('#ffffff')
fig.subplots_adjust(left=.09,right=.80,top=.91,bottom=.08)
colors=['#2463c5','#159a86','#b54fad','#e78425']
x=[r['step'] for r in rows]
for t,c in zip(TEAMS,colors):
    y=[r[t] for r in rows]
    ax.plot(x,y,color=c,lw=2.4,marker='o',ms=3.2,label=TEAM_NAMES[t])
    ax.annotate(f'{TEAM_NAMES[t]}  {y[-1]:,}',(x[-1],y[-1]),xytext=(12,0),textcoords='offset points',va='center',color=c,fontsize=12,fontweight='bold')
start=0
for h,end in enumerate(ends,1):
    ax.axvspan(start,end,alpha=.035 if h%2 else .075,color='#2463c5',zorder=0)
    ax.text((start+end)/2,1.035,SESSION_LABELS[h-1],transform=ax.get_xaxis_transform(),ha='center',fontsize=12,color='#475569')
    if h<len(ends): ax.axvline(end,color='#abb7c7',lw=1,ls='--')
    start=end
ax.axhline(100000,color='#8b98aa',lw=1,ls='--',alpha=.6)
ax.set_xlim(0, step)
ax.margins(y=.06)
ticks = set(range(0, step + 1, 5))
ax.set_xticks(sorted({t for t in ticks if all(abs(t-e)>1 for e in ends)} | set(ends) | {0}))
ax.yaxis.set_major_locator(ticker.MultipleLocator(20000))
ax.yaxis.set_major_formatter(ticker.StrMethodFormatter('{x:,.0f}'))
ax.set_ylabel('팀 누적 점수',fontsize=11)
ax.grid(axis='y',color='#dbe2eb',lw=.7);ax.set_axisbelow(True)
for sp in ax.spines.values():sp.set_visible(False)
ax.tick_params(length=0,labelsize=10,pad=8)
fig.add_artist(plt.Rectangle((0, 0), 1, 1, transform=fig.transFigure,
                             fill=False, edgecolor='black', linewidth=2, zorder=100))
fig.savefig(ROOT/'mahjong_scores_hd.png',dpi=DPI)
plt.close(fig)
