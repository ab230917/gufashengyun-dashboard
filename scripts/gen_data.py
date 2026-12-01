#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""古法身韵9月销售看板 - 数据拉取、data.js更新与GitHub推送(每日定时)"""
import json, time, sys, os, base64
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from collections import defaultdict

APP_ID=os.environ.get('FEISHU_APP_ID','cli_aac6033544a19bdf')
APP_SECRET=os.environ['FEISHU_APP_SECRET']
BASE='Zv4Gbp3TdaJwVDs9omEcN21xnEg'
ORDERS_TBL='tbl6X7rDL5c9MkcZ'
LEADS_TBL='tbl4pTcnUwsN819F'
OUT=os.environ.get('OUT_PATH','data.js')
HERE=os.path.dirname(os.path.abspath(OUT)) or '.'
BJT=timezone(timedelta(hours=8))

import socket

def req(method,url,data=None,headers=None,retries=4):
    headers=headers or {}
    body=None
    if data is not None:
        body=json.dumps(data).encode(); headers['Content-Type']='application/json; charset=utf-8'
    r=Request(url,data=body,headers=headers,method=method)
    last=None
    for i in range(retries+1):
        try:
            with urlopen(r,timeout=60) as resp:
                d=json.loads(resp.read().decode())
            # 飞书限流/临时业务错误：HTTP 200 但 body.code != 0
            code=d.get('code',0)
            if code not in (0,None):
                msg=str(d.get('msg',''))[:200]
                last=RuntimeError(f'feishu code={code} msg={msg}')
                if i<retries:
                    print(f'feishu code={code} ({msg}) retry {i+1}/{retries}',file=sys.stderr)
                    time.sleep(2*(i+1)); continue
                raise last
            return d
        except HTTPError as e:
            body=e.read().decode(errors='replace') if e.fp else ''
            # 重试条件：5xx 服务端错误；或飞书 1254607（数据未就绪，稍后重试）
            retryable = (e.code>=500 and e.code<600) or ('1254607' in body) or ('try again later' in body.lower())
            if retryable and i<retries:
                last=e
                print(f'HTTP {e.code} retry {i+1}/{retries}: {body[:200]}',file=sys.stderr)
                time.sleep(2*(i+1)); continue
            print('HTTP Error',e.code,body,file=sys.stderr); raise
        except (TimeoutError, socket.timeout, ConnectionError, OSError) as e:
            if i<retries:
                last=e
                print(f'{type(e).__name__} retry {i+1}/{retries}',file=sys.stderr)
                time.sleep(2*(i+1)); continue
            print('Network Error after retries:',e,file=sys.stderr); raise
    raise last

def get_token():
    d=req('POST','https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal',{'app_id':APP_ID,'app_secret':APP_SECRET})
    return d['tenant_access_token']

def pull(token,tbl,page_size=500):
    allrec=[]; pt=None
    while True:
        url=f'https://open.feishu.cn/open-apis/bitable/v1/apps/{BASE}/tables/{tbl}/records?page_size={page_size}'
        if pt: url+=f'&page_token={pt}'
        d=req('GET',url,headers={'Authorization':f'Bearer {token}'})
        d=d['data']
        allrec.extend(d.get('items',[]))
        if d.get('has_more'):
            pt=d.get('page_token'); time.sleep(0.2)
        else:
            break
    return allrec

def ev(v):
    if v is None: return None
    if isinstance(v,list):
        if not v: return None
        if isinstance(v[0],dict): return v[0].get('text',v[0].get('name',str(v[0])))
        return v[0]
    if isinstance(v,dict): return v.get('text',v.get('name',str(v)))
    return v

def pdate(v):
    if v is None: return None
    if isinstance(v,(int,float)): return datetime.fromtimestamp(v/1000,tz=BJT)
    if isinstance(v,str):
        for fmt in ['%Y-%m-%d %H:%M:%S','%Y-%m-%d','%Y/%m/%d']:
            try: return datetime.strptime(v,fmt).replace(tzinfo=BJT)
            except: pass
    return None

# 动态月份筛选：优先当月；当月尚无有效数据时回落到最近有数据的月份（跨月首日保护）
_NOW=datetime.now(BJT)
TARGET=(_NOW.year,_NOW.month)
def is_cur(dt): return dt is not None and dt.year==TARGET[0] and dt.month==TARGET[1]

token=get_token()
orders=pull(token,ORDERS_TBL)
leads=pull(token,LEADS_TBL)
print('orders total',len(orders),'leads total',len(leads))

COURSE_EXCLUDE=('师资','服装','住宿')
def valid_course(c):
    if not c: return False
    for k in COURSE_EXCLUDE:
        if k in str(c): return False
    return True

def is_live(src):
    s=str(src or '')
    return ('口播' in s) or ('直播' in s)

# ===== 月份解析：当月无有效数据时回落到最近有数据的月份 =====
def _resolve_month():
    ym_orders=set(); ym_leads=set()
    for rec in orders:
        f=rec.get('fields',{})
        amt=ev(f.get('实收金额'))
        try: amt=float(amt)
        except: amt=0.0
        if amt<=0: continue
        st=ev(f.get('收款状态'))
        if st and str(st).strip()=='退款': continue
        if ev(f.get('成交归属')) not in ('叶小鲲','武艳阳','张涵之','刘蓉'): continue
        if not valid_course(ev(f.get('成交课程'))): continue
        dt=pdate(ev(f.get('付/退款时间') or f.get('付退款时间')))
        if dt: ym_orders.add((dt.year,dt.month))
    for rec in leads:
        f=rec.get('fields',{})
        if ev(f.get('跟进人')) not in ('叶小鲲','武艳阳'): continue
        dt=pdate(ev(f.get('首次留资时间')))
        if dt: ym_leads.add((dt.year,dt.month))
    allm=ym_orders|ym_leads
    if (_NOW.year,_NOW.month) in allm: return (_NOW.year,_NOW.month),'current'
    if allm: return max(allm),'fallback_prev'
    return (_NOW.year,_NOW.month),'current_empty'

if os.environ.get('FORCE_MONTH'):
    _y,_m=os.environ['FORCE_MONTH'].split('-')
    TARGET=(int(_y),int(_m)); MONTH_MODE='forced'
else:
    TARGET,MONTH_MODE=_resolve_month()
print('target month',TARGET,'mode',MONTH_MODE)

member_leads=defaultdict(int)
for rec in leads:
    f=rec.get('fields',{})
    dt=pdate(ev(f.get('首次留资时间')))
    if not is_cur(dt): continue
    follower=ev(f.get('跟进人'))
    # 张涵之的留资不统计（只统计业绩）
    if follower in ('叶小鲲','武艳阳'):
        member_leads[follower]+=1

stats={m:{'total':0,'orders':0,'regular':0,'reg_orders':0,'live':0,'live_orders':0} for m in ('叶小鲲','武艳阳','张涵之','刘蓉')}
chan_reg=defaultdict(lambda:{'amount':0,'orders':0})
chan_live=defaultdict(lambda:{'amount':0,'orders':0})
daily=defaultdict(lambda:{'total':0,'live':0,'regular':0,'live_orders':0,'regular_orders':0,'total_orders':0})

for rec in orders:
    f=rec.get('fields',{})
    amt=ev(f.get('实收金额'))
    try: amt=float(amt)
    except: amt=0.0
    t=f.get('付/退款时间') or f.get('付退款时间')
    dt=pdate(ev(t))
    if not is_cur(dt): continue
    status=ev(f.get('收款状态'))
    if status and str(status).strip()=='退款': continue
    if amt<=0: continue
    owner=ev(f.get('成交归属'))
    if owner not in ('叶小鲲','武艳阳','张涵之','刘蓉'): continue
    course=ev(f.get('成交课程'))
    if not valid_course(course): continue
    src=ev(f.get('来源账号')) or '未知'
    live=is_live(src)

    s=stats[owner]
    s['total']+=amt; s['orders']+=1
    if live:
        s['live']+=amt; s['live_orders']+=1
    else:
        s['regular']+=amt; s['reg_orders']+=1
    if live:
        chan_live[src]['amount']+=amt; chan_live[src]['orders']+=1
    else:
        chan_reg[src]['amount']+=amt; chan_reg[src]['orders']+=1
    day=dt.strftime('%m/%d')
    d=daily[day]; d['total']+=amt; d['total_orders']+=1
    if live: d['live']+=amt; d['live_orders']+=1
    else: d['regular']+=amt; d['regular_orders']+=1

total=sum(s['total'] for s in stats.values())
total_orders=sum(s['orders'] for s in stats.values())
regular=sum(s['regular'] for s in stats.values())
live=sum(s['live'] for s in stats.values())
live_orders=sum(s['live_orders'] for s in stats.values())
leads_total=sum(member_leads.values())
avg=int(total/total_orders) if total_orders else 0
# 总目标口径保持叶小鲲+武艳阳（张涵之不设目标）
target_total = 600000
rate=round(total/target_total*100,2)

team=[]
for m,av in (('叶小鲲','🥋'),('武艳阳','💃')):
    s=stats[m]
    team.append({
      'name':m,'avatar':av,'leads':member_leads[m],'orders':s['orders'],
      'completed':int(s['total']),'target':300000,'rate':round(s['total']/300000*100,2),
      'conversionRate':round(s['orders']/member_leads[m]*100,1) if member_leads[m] else 0.0,
      'regular':{'completed':int(s['regular']),'target':185698,'orders_completed':s['reg_orders']},
      'live':{'completed':int(s['live']),'target':114000,'orders_completed':s['live_orders'],'orders_target':50}
    })
# 张涵之：只统计业绩，不留资、不设目标
if '张涵之' in stats:
    s=stats['张涵之']
    team.append({
      'name':'张涵之','avatar':'🌼','leads':0,'orders':s['orders'],
      'completed':int(s['total']),'target':0,'rate':0,
      'conversionRate':0.0,
      'regular':{'completed':int(s['regular']),'target':0,'orders_completed':s['reg_orders']},
      'live':{'completed':int(s['live']),'target':0,'orders_completed':s['live_orders'],'orders_target':0}
    })
# 刘蓉：只统计业绩，不留资、不设目标（同张涵之逻辑）
if '刘蓉' in stats:
    s=stats['刘蓉']
    team.append({
      'name':'刘蓉','avatar':'🌷','leads':0,'orders':s['orders'],
      'completed':int(s['total']),'target':0,'rate':0,
      'conversionRate':0.0,
      'regular':{'completed':int(s['regular']),'target':0,'orders_completed':s['reg_orders']},
      'live':{'completed':int(s['live']),'target':0,'orders_completed':s['live_orders'],'orders_target':0}
    })

daily_list=[]
for day in sorted(daily.keys(), key=lambda x:(int(x.split('/')[0]),int(x.split('/')[1]))):
    d=daily[day]
    daily_list.append({'date':day,'total':int(d['total']),'live':int(d['live']),'regular':int(d['regular']),
      'live_orders':int(d['live_orders']),'regular_orders':int(d['regular_orders']),'total_orders':int(d['total_orders'])})

data={
 'lastUpdated': datetime.now(BJT).isoformat(),
 'month': f'{TARGET[0]}-{TARGET[1]:02d}',
 'targets':{'total':600000,'regular':371396,'live':228000,'liveOrders':100},
 'summary':{'totalCompleted':int(total),'totalRate':rate,'regularCompleted':int(regular),'liveCompleted':int(live),
   'liveOrdersCompleted':live_orders,'leadsCompleted':leads_total,'totalOrders':total_orders,'avgOrderValue':avg,'leadsTarget':1010},
 'team':team,
 'channels':{
   'regular':[{'name':k,'amount':int(v['amount']),'orders':int(v['orders'])} for k,v in sorted(chan_reg.items(),key=lambda x:-x[1]['amount'])],
   'live':[{'name':k,'amount':int(v['amount']),'orders':int(v['orders'])} for k,v in sorted(chan_live.items(),key=lambda x:-x[1]['amount'])]
 },
 'dailyTrend':daily_list
}

js='const DASHBOARD_DATA = '+json.dumps(data,ensure_ascii=False,indent=2)+';\n'
with open(OUT,'w',encoding='utf-8') as f: f.write(js)

# save today summary for diff
summary={}
for m in ('叶小鲲','武艳阳','张涵之','刘蓉'):
    s=stats[m]
    summary[m]={'total':int(s['total']),'orders':s['orders'],'regular':int(s['regular']),'reg_orders':s['reg_orders'],'live':int(s['live']),'live_orders':s['live_orders'],'leads':member_leads[m]}
out_summary={'total':int(total),'orders':total_orders,'regular':int(regular),'live':int(live),'leads':leads_total,
  'live_orders':live_orders,'avg':avg,'rate':rate,'team':summary,'lastUpdated':data['lastUpdated']}
with open(os.path.join(HERE,'today_summary.json'),'w',encoding='utf-8') as f: json.dump(out_summary,f,ensure_ascii=False,indent=2)

# data.js 已写入，由 GitHub Actions 负责 commit & push

print(f'=== {TARGET[0]}-{TARGET[1]:02d} DATA (mode={MONTH_MODE}) ===')
print('Total:',int(total),'/',600000,f'({rate}%)','orders',total_orders)
print('Regular:',int(regular),'Live:',int(live),'LiveOrders',live_orders,'Leads:',leads_total,'Avg:',avg)
for m in team:
    print(f"{m['name']}: {m['completed']} ({m['rate']}%) reg {m['regular']['completed']} live {m['live']['completed']} orders {m['orders']} leads {m['leads']}")
print('Daily days:',[d['date'] for d in daily_list])