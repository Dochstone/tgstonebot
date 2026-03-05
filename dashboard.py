#!/usr/bin/env python3
"""
TG STONE — Админ-панель v2.0
Модели импортируются из models.py (нет дублирования).
"""

import os
import threading
import time
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, render_template_string, request, redirect, url_for, session, jsonify
from sqlalchemy.orm import sessionmaker
from sqlalchemy import func

from models import User, Order, Transaction, PromoCode, Partner, CartItem
from database import engine
from config import DASHBOARD_PORT, DASHBOARD_PASSWORD, SECRET_KEY, BOT_TOKEN

app = Flask(__name__)
app.secret_key = SECRET_KEY
Session = sessionmaker(bind=engine)

# ─────────────────────────────────────────────────────────────────────────────
# AUTH
# ─────────────────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

LOGIN_HTML = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="UTF-8"><title>TG STONE — Вход</title>
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Syne:wght@400;700;800&display=swap" rel="stylesheet">
<style>
*{margin:0;padding:0;box-sizing:border-box}
:root{--bg:#0a0a0f;--surface:#111118;--border:#1e1e2e;--accent:#7c3aed;--accent2:#a855f7;--text:#e2e2f0;--muted:#6b6b8a;}
body{background:var(--bg);color:var(--text);font-family:'Syne',sans-serif;min-height:100vh;display:flex;align-items:center;justify-content:center;background-image:radial-gradient(ellipse 80% 50% at 50% -20%,rgba(124,58,237,.15),transparent);}
.card{background:var(--surface);border:1px solid var(--border);border-radius:16px;padding:48px;width:380px;}
.logo{font-size:28px;font-weight:800;letter-spacing:-1px;margin-bottom:8px;background:linear-gradient(135deg,#7c3aed,#a855f7);-webkit-background-clip:text;-webkit-text-fill-color:transparent;}
.sub{color:var(--muted);font-size:13px;font-family:'Space Mono',monospace;margin-bottom:36px;}
label{display:block;font-size:12px;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:var(--muted);margin-bottom:8px;}
input{width:100%;background:#0d0d14;border:1px solid var(--border);border-radius:8px;padding:12px 16px;color:var(--text);font-family:'Space Mono',monospace;font-size:14px;outline:none;}
input:focus{border-color:var(--accent);}
.btn{width:100%;margin-top:24px;padding:14px;background:var(--accent);border:none;border-radius:8px;color:#fff;font-family:'Syne',sans-serif;font-size:15px;font-weight:700;cursor:pointer;}
.btn:hover{background:var(--accent2);}
.err{color:#f87171;font-size:13px;margin-top:12px;font-family:'Space Mono',monospace;}
.warn{background:rgba(234,179,8,.1);border:1px solid rgba(234,179,8,.3);color:#fbbf24;padding:10px 14px;border-radius:8px;font-size:12px;margin-bottom:16px;font-family:'Space Mono',monospace;}
</style></head><body>
<div class="card">
  <div class="logo">⛏ TG STONE</div>
  <div class="sub">// admin dashboard v2.0</div>
  {% if no_password %}<div class="warn">⚠️ DASHBOARD_PASSWORD не задан в переменных окружения!</div>{% endif %}
  <form method="POST">
    <label>Пароль</label>
    <input type="password" name="password" placeholder="••••••••" autofocus>
    {% if error %}<div class="err">✗ {{ error }}</div>{% endif %}
    <button class="btn" type="submit">Войти →</button>
  </form>
</div></body></html>"""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TG STONE — Dashboard</title>
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Syne:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>
*{margin:0;padding:0;box-sizing:border-box}
:root{--bg:#08080e;--surface:#0f0f18;--surface2:#13131e;--border:#1a1a28;--accent:#7c3aed;--accent2:#a855f7;--green:#22c55e;--red:#ef4444;--yellow:#eab308;--blue:#3b82f6;--text:#e2e2f0;--muted:#5a5a7a;--muted2:#8888aa;}
body{background:var(--bg);color:var(--text);font-family:'Syne',sans-serif;min-height:100vh;}
.sidebar{position:fixed;left:0;top:0;width:220px;height:100vh;background:var(--surface);border-right:1px solid var(--border);padding:24px 0;display:flex;flex-direction:column;z-index:10;}
.logo{padding:0 24px 28px;border-bottom:1px solid var(--border);}
.logo-text{font-size:20px;font-weight:800;background:linear-gradient(135deg,#7c3aed,#a855f7);-webkit-background-clip:text;-webkit-text-fill-color:transparent;}
.logo-sub{font-size:10px;color:var(--muted);font-family:'Space Mono',monospace;margin-top:2px;}
nav{padding:16px 0;flex:1;}
.nav-item{display:flex;align-items:center;gap:10px;padding:10px 24px;color:var(--muted2);font-size:13px;font-weight:600;cursor:pointer;transition:all .15s;border-left:2px solid transparent;text-decoration:none;}
.nav-item:hover{color:var(--text);background:rgba(124,58,237,.06);}
.nav-item.active{color:var(--accent2);border-left-color:var(--accent);background:rgba(124,58,237,.08);}
.nav-icon{font-size:16px;width:20px;text-align:center;}
.sidebar-bottom{padding:16px 24px;border-top:1px solid var(--border);}
.logout{color:var(--muted);font-size:12px;font-family:'Space Mono',monospace;text-decoration:none;}
.logout:hover{color:var(--red);}
.main{margin-left:220px;min-height:100vh;}
.topbar{padding:20px 32px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;background:rgba(8,8,14,.8);backdrop-filter:blur(8px);position:sticky;top:0;z-index:5;}
.page-title{font-size:18px;font-weight:700;}
.topbar-right{display:flex;align-items:center;gap:12px;}
.badge{background:rgba(124,58,237,.15);color:var(--accent2);border:1px solid rgba(124,58,237,.3);font-size:11px;padding:4px 10px;border-radius:20px;font-family:'Space Mono',monospace;}
.refresh-btn{background:var(--surface2);border:1px solid var(--border);color:var(--muted2);padding:8px 14px;border-radius:8px;cursor:pointer;font-size:12px;font-family:'Space Mono',monospace;}
.content{padding:28px 32px;}
.section{display:none;}.section.active{display:block;}
.stats-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:28px;}
.stat-card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:20px 22px;position:relative;overflow:hidden;}
.stat-card::before{content:'';position:absolute;top:0;left:0;right:0;height:2px;}
.stat-card.purple::before{background:linear-gradient(90deg,#7c3aed,#a855f7);}
.stat-card.green::before{background:linear-gradient(90deg,#16a34a,#22c55e);}
.stat-card.blue::before{background:linear-gradient(90deg,#1d4ed8,#3b82f6);}
.stat-card.yellow::before{background:linear-gradient(90deg,#ca8a04,#eab308);}
.stat-label{font-size:11px;text-transform:uppercase;letter-spacing:1px;color:var(--muted);font-weight:700;margin-bottom:10px;}
.stat-value{font-size:28px;font-weight:800;letter-spacing:-1px;line-height:1;}
.stat-sub{font-size:12px;color:var(--muted2);margin-top:6px;font-family:'Space Mono',monospace;}
.charts-row{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:28px;}
.chart-card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:22px;}
.chart-title{font-size:13px;font-weight:700;color:var(--muted2);margin-bottom:16px;text-transform:uppercase;letter-spacing:.8px;}
.bar-chart{display:flex;align-items:flex-end;gap:4px;height:80px;}
.bar{flex:1;background:rgba(124,58,237,.3);border-radius:3px 3px 0 0;min-width:8px;position:relative;}
.bar:hover{background:rgba(168,85,247,.6);}
.bar-label{position:absolute;bottom:-18px;left:50%;transform:translateX(-50%);font-size:9px;color:var(--muted);font-family:'Space Mono',monospace;white-space:nowrap;}
.status-list{display:flex;flex-direction:column;gap:10px;}
.status-row{display:flex;align-items:center;gap:10px;}
.status-dot{width:8px;height:8px;border-radius:50%;flex-shrink:0;}
.status-name{font-size:13px;flex:1;color:var(--muted2);}
.status-bar-wrap{flex:2;height:6px;background:var(--border);border-radius:3px;overflow:hidden;}
.status-bar-fill{height:100%;border-radius:3px;}
.status-count{font-size:12px;color:var(--muted);font-family:'Space Mono',monospace;min-width:30px;text-align:right;}
.table-card{background:var(--surface);border:1px solid var(--border);border-radius:12px;overflow:hidden;}
.table-header{padding:16px 22px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--border);}
.table-title{font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:.8px;color:var(--muted2);}
table{width:100%;border-collapse:collapse;}
th{padding:10px 16px;text-align:left;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:1px;color:var(--muted);border-bottom:1px solid var(--border);background:var(--surface2);}
td{padding:12px 16px;font-size:13px;border-bottom:1px solid rgba(26,26,40,.7);}
tr:last-child td{border-bottom:none;}
tr:hover td{background:rgba(124,58,237,.03);}
.mono{font-family:'Space Mono',monospace;font-size:12px;}
.status{display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:20px;font-size:11px;font-weight:700;font-family:'Space Mono',monospace;}
.status::before{content:'';width:5px;height:5px;border-radius:50%;}
.s-new{background:rgba(59,130,246,.12);color:#60a5fa;}.s-new::before{background:#3b82f6;}
.s-paid{background:rgba(234,179,8,.12);color:#fbbf24;}.s-paid::before{background:#eab308;}
.s-accepted{background:rgba(34,197,94,.12);color:#4ade80;}.s-accepted::before{background:#22c55e;}
.s-done{background:rgba(34,197,94,.2);color:#86efac;}.s-done::before{background:#16a34a;}
.s-rejected,.s-cancelled{background:rgba(239,68,68,.12);color:#f87171;}.s-rejected::before,.s-cancelled::before{background:#ef4444;}
.action-btn{padding:5px 11px;border-radius:6px;font-size:11px;font-weight:700;cursor:pointer;border:1px solid;font-family:'Space Mono',monospace;transition:all .15s;}
.btn-accept{background:rgba(34,197,94,.1);color:#4ade80;border-color:rgba(34,197,94,.3);}
.btn-reject{background:rgba(239,68,68,.1);color:#f87171;border-color:rgba(239,68,68,.3);}
.btn-refund{background:rgba(234,179,8,.1);color:#fbbf24;border-color:rgba(234,179,8,.3);}
.btn-sm{padding:6px 14px;border-radius:6px;font-size:12px;font-weight:700;cursor:pointer;border:1px solid var(--border);background:var(--surface2);color:var(--muted2);font-family:'Space Mono',monospace;text-decoration:none;display:inline-block;}
.form-group{display:flex;flex-direction:column;gap:6px;margin-bottom:12px;}
.form-label{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:1px;color:var(--muted);}
.form-input{background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:10px 14px;color:var(--text);font-family:'Space Mono',monospace;font-size:13px;outline:none;width:100%;}
.form-input:focus{border-color:var(--accent);}
.form-card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:24px;margin-bottom:16px;}
.form-card-title{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:1px;color:var(--muted2);margin-bottom:18px;}
.submit-btn{background:var(--accent);border:none;border-radius:8px;padding:11px 24px;color:#fff;font-family:'Syne',sans-serif;font-weight:700;font-size:14px;cursor:pointer;}
.submit-btn:hover{background:var(--accent2);}
.user-cell{display:flex;align-items:center;gap:10px;}
.user-avatar{width:32px;height:32px;border-radius:8px;background:linear-gradient(135deg,#7c3aed,#a855f7);display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:800;color:#fff;flex-shrink:0;}
.user-name{font-weight:600;}
.user-handle{font-size:11px;color:var(--muted);font-family:'Space Mono',monospace;}
.alert{padding:12px 16px;border-radius:8px;font-size:13px;margin-bottom:16px;font-family:'Space Mono',monospace;}
.alert-success{background:rgba(34,197,94,.1);color:#4ade80;border:1px solid rgba(34,197,94,.2);}
.alert-error{background:rgba(239,68,68,.1);color:#f87171;border:1px solid rgba(239,68,68,.2);}
.search-row{display:flex;gap:10px;margin-bottom:16px;}
.search-input{flex:1;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:9px 14px;color:var(--text);font-family:'Space Mono',monospace;font-size:13px;outline:none;}
.balance-form{display:flex;gap:8px;align-items:center;}
.balance-input{width:80px;background:var(--surface2);border:1px solid var(--border);border-radius:6px;padding:5px 10px;color:var(--text);font-family:'Space Mono',monospace;font-size:12px;outline:none;}
.tabs{display:flex;gap:4px;margin-bottom:20px;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:4px;width:fit-content;}
.tab{padding:7px 16px;border-radius:7px;font-size:12px;font-weight:700;cursor:pointer;color:var(--muted2);font-family:'Space Mono',monospace;}
.tab.active{background:var(--accent);color:#fff;}
.toast{position:fixed;bottom:24px;right:24px;background:#1a1a28;border:1px solid var(--border);border-radius:10px;padding:14px 18px;font-size:13px;font-family:'Space Mono',monospace;z-index:100;transform:translateY(80px);opacity:0;transition:all .3s;pointer-events:none;}
.toast.show{transform:translateY(0);opacity:1;}
.toast.success{border-color:rgba(34,197,94,.3);color:#4ade80;}
.toast.error{border-color:rgba(239,68,68,.3);color:#f87171;}
.bar-chart-30{gap:3px;}.bar-30{min-width:0;flex:1;}.bar-label-30{font-size:8px;}.bar-green{background:linear-gradient(to top,rgba(34,197,94,.2),rgba(34,197,94,.7))!important;}
.funnel{display:flex;flex-direction:column;gap:10px;}.funnel-step{position:relative;}.funnel-bar{height:32px;border-radius:6px;opacity:.7;min-width:4px;}.funnel-info{position:absolute;top:0;left:0;right:0;height:32px;display:flex;align-items:center;justify-content:space-between;padding:0 12px;font-size:12px;font-weight:600;}
.metrics-list{display:flex;flex-direction:column;gap:0;}.metric-row{display:flex;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--border);font-size:13px;}.metric-row:last-child{border-bottom:none;}.metric-label{color:var(--muted2);}.metric-val{font-weight:700;color:var(--text);}
::-webkit-scrollbar{width:4px;}::-webkit-scrollbar-thumb{background:var(--border);border-radius:2px;}
@media(max-width:768px){.sidebar{width:60px;}.main{margin-left:60px;}.stats-grid{grid-template-columns:repeat(2,1fr);}.charts-row{grid-template-columns:1fr;}}
</style></head><body>

<aside class="sidebar">
  <div class="logo"><div class="logo-text">⛏ STONE</div><div class="logo-sub">// admin v2.0</div></div>
  <nav>
    <a class="nav-item active" onclick="showSection('overview',this)"><span class="nav-icon">📊</span><span class="nav-text">Обзор</span></a>
    <a class="nav-item" onclick="showSection('analytics',this)"><span class="nav-icon">📈</span><span class="nav-text">Аналитика</span></a>
    <a class="nav-item" onclick="showSection('orders',this)"><span class="nav-icon">📋</span><span class="nav-text">Заказы</span></a>
    <a class="nav-item" onclick="showSection('users',this)"><span class="nav-icon">👥</span><span class="nav-text">Клиенты</span></a>
    <a class="nav-item" onclick="showSection('deposits',this)"><span class="nav-icon">💳</span><span class="nav-text">Депозиты</span></a>
    <a class="nav-item" onclick="showSection('promos',this)"><span class="nav-icon">🎁</span><span class="nav-text">Промокоды</span></a>
    <a class="nav-item" onclick="showSection('partners',this)"><span class="nav-icon">🤝</span><span class="nav-text">Партнёры</span></a>
    <a class="nav-item" onclick="showSection('broadcast',this)"><span class="nav-icon">📣</span><span class="nav-text">Рассылка</span></a>
  </nav>
  <div class="sidebar-bottom"><a class="logout" href="/logout">← Выйти</a></div>
</aside>

<main class="main">
  <div class="topbar">
    <div class="page-title" id="pageTitle">Обзор</div>
    <div class="topbar-right">
      <span class="badge">TG STONE v5.0</span>
      <button class="refresh-btn" onclick="location.reload()">⟳ Обновить</button>
    </div>
  </div>
  <div class="content">
    {% if flash_msg %}<div class="alert alert-{{ flash_type }}">{{ flash_msg }}</div>{% endif %}

    <!-- OVERVIEW -->
    <div class="section active" id="sec-overview">
      <div class="stats-grid">
        <div class="stat-card purple"><div class="stat-label">Клиентов</div><div class="stat-value">{{ stats.total_users }}</div><div class="stat-sub">+{{ stats.new_today }} сегодня</div></div>
        <div class="stat-card green"><div class="stat-label">Выручка</div><div class="stat-value">${{ "%.2f"|format(stats.total_revenue) }}</div><div class="stat-sub">${{ "%.2f"|format(stats.today_revenue) }} сегодня</div></div>
        <div class="stat-card blue"><div class="stat-label">Заказов</div><div class="stat-value">{{ stats.total_orders }}</div><div class="stat-sub">{{ stats.today_orders }} сегодня</div></div>
        <div class="stat-card yellow"><div class="stat-label">Балансы</div><div class="stat-value">${{ "%.2f"|format(stats.total_balances) }}</div><div class="stat-sub">у {{ stats.users_with_balance }} клиентов</div></div>
      </div>
      <div class="charts-row">
        <div class="chart-card">
          <div class="chart-title">Заказы за 7 дней</div>
          <div class="bar-chart">{% for day in stats.week_orders %}<div class="bar" style="height:{{ day.pct }}%" title="{{ day.count }} — {{ day.label }}"><span class="bar-label">{{ day.label }}</span></div>{% endfor %}</div>
        </div>
        <div class="chart-card">
          <div class="chart-title">Статусы заказов</div>
          <div class="status-list">{% for s in stats.status_counts %}<div class="status-row"><div class="status-dot" style="background:{{ s.color }}"></div><div class="status-name">{{ s.label }}</div><div class="status-bar-wrap"><div class="status-bar-fill" style="width:{{ s.pct }}%;background:{{ s.color }}"></div></div><div class="status-count">{{ s.count }}</div></div>{% endfor %}</div>
        </div>
      </div>
      <div class="table-card">
        <div class="table-header"><div class="table-title">Последние заказы</div></div>
        <table><thead><tr><th>ID</th><th>Клиент</th><th>Услуга</th><th>Сумма</th><th>Статус</th><th>Дата</th><th>Действия</th></tr></thead>
        <tbody>{% for o in recent_orders %}<tr>
          <td class="mono">#{{ o.id }}</td>
          <td><div class="user-cell"><div class="user-avatar">{{ (o.username or o.first_name or '?')[0].upper() }}</div><div><div class="user-name">{{ o.first_name or '—' }}</div><div class="user-handle">{% if o.username %}@{{ o.username }}{% else %}id:{{ o.telegram_id }}{% endif %}</div></div></div></td>
          <td>{{ o.service_name[:35] }}{% if o.service_name|length > 35 %}…{% endif %}</td>
          <td class="mono">${{ "%.2f"|format(o.price_usd or 0) }}</td>
          <td><span class="status s-{{ o.status }}">{{ o.status }}</span></td>
          <td class="mono">{{ o.created_at.strftime('%d.%m %H:%M') if o.created_at else '—' }}</td>
          <td>{% if o.status=='paid' %}<button class="action-btn btn-accept" onclick="orderAction('{{ o.id }}','accept')">✓</button><button class="action-btn btn-reject" onclick="orderAction('{{ o.id }}','reject')">✗</button>{% elif o.status=='accepted' %}<button class="action-btn btn-accept" onclick="orderAction('{{ o.id }}','done')">✔✔</button>{% elif o.status=='new' %}<button class="action-btn btn-reject" onclick="orderAction('{{ o.id }}','cancel')">✗</button>{% endif %}</td>
        </tr>{% endfor %}</tbody></table>
      </div>
    </div>

    <!-- ANALYTICS -->
    <div class="section" id="sec-analytics">
      <div class="stats-grid">
        <div class="stat-card purple"><div class="stat-label">Средний чек</div><div class="stat-value">${{ "%.2f"|format(analytics.avg_check) }}</div><div class="stat-sub">за всё время</div></div>
        <div class="stat-card green"><div class="stat-label">Конверсия</div><div class="stat-value">{{ "%.1f"|format(analytics.conversion_pct) }}%</div><div class="stat-sub">корзина → оплата</div></div>
        <div class="stat-card blue"><div class="stat-label">LTV</div><div class="stat-value">${{ "%.2f"|format(analytics.ltv) }}</div><div class="stat-sub">на клиента</div></div>
        <div class="stat-card yellow"><div class="stat-label">Повторных</div><div class="stat-value">{{ analytics.repeat_buyers }}</div><div class="stat-sub">{{ "%.0f"|format(analytics.repeat_pct) }}% от покупателей</div></div>
      </div>

      <div class="charts-row">
        <div class="chart-card" style="grid-column:span 2">
          <div class="chart-title">Заказы за 30 дней</div>
          <div class="bar-chart bar-chart-30">{% for day in analytics.month_orders %}<div class="bar bar-30" style="height:{{ day.pct }}%" title="{{ day.count }} — {{ day.label }}"><span class="bar-label bar-label-30">{{ day.short }}</span></div>{% endfor %}</div>
        </div>
      </div>

      <div class="charts-row">
        <div class="chart-card">
          <div class="chart-title">Выручка за 30 дней</div>
          <div class="bar-chart bar-chart-30">{% for day in analytics.month_revenue %}<div class="bar bar-30 bar-green" style="height:{{ day.pct }}%" title="${{ "%.2f"|format(day.amount) }} — {{ day.label }}"><span class="bar-label bar-label-30">{{ day.short }}</span></div>{% endfor %}</div>
        </div>
        <div class="chart-card">
          <div class="chart-title">Топ-5 услуг по выручке</div>
          <div class="status-list">{% for s in analytics.top_services %}<div class="status-row"><div class="status-dot" style="background:var(--accent)"></div><div class="status-name" style="flex:2">{{ s.name }}</div><div class="status-bar-wrap"><div class="status-bar-fill" style="width:{{ s.pct }}%;background:var(--accent)"></div></div><div class="status-count">${{ "%.0f"|format(s.revenue) }}</div></div>{% endfor %}</div>
        </div>
      </div>

      <div class="charts-row">
        <div class="chart-card">
          <div class="chart-title">Воронка конверсии</div>
          <div class="funnel">
            <div class="funnel-step"><div class="funnel-bar" style="width:100%;background:var(--blue)"></div><div class="funnel-info"><span>Все пользователи</span><span class="mono">{{ analytics.funnel_users }}</span></div></div>
            <div class="funnel-step"><div class="funnel-bar" style="width:{{ analytics.funnel_cart_pct }}%;background:var(--yellow)"></div><div class="funnel-info"><span>Добавили в корзину</span><span class="mono">{{ analytics.funnel_cart }} ({{ "%.1f"|format(analytics.funnel_cart_pct) }}%)</span></div></div>
            <div class="funnel-step"><div class="funnel-bar" style="width:{{ analytics.funnel_ordered_pct }}%;background:var(--accent)"></div><div class="funnel-info"><span>Оформили заказ</span><span class="mono">{{ analytics.funnel_ordered }} ({{ "%.1f"|format(analytics.funnel_ordered_pct) }}%)</span></div></div>
            <div class="funnel-step"><div class="funnel-bar" style="width:{{ analytics.funnel_paid_pct }}%;background:var(--green)"></div><div class="funnel-info"><span>Оплатили</span><span class="mono">{{ analytics.funnel_paid }} ({{ "%.1f"|format(analytics.funnel_paid_pct) }}%)</span></div></div>
          </div>
        </div>
        <div class="chart-card">
          <div class="chart-title">Ключевые метрики</div>
          <div class="metrics-list">
            <div class="metric-row"><span class="metric-label">Заказов сегодня</span><span class="metric-val mono">{{ analytics.today_orders }}</span></div>
            <div class="metric-row"><span class="metric-label">Заказов вчера</span><span class="metric-val mono">{{ analytics.yesterday_orders }}</span></div>
            <div class="metric-row"><span class="metric-label">Среднее в день (30д)</span><span class="metric-val mono">{{ "%.1f"|format(analytics.avg_daily_orders) }}</span></div>
            <div class="metric-row"><span class="metric-label">Выручка сегодня</span><span class="metric-val mono">${{ "%.2f"|format(analytics.today_rev) }}</span></div>
            <div class="metric-row"><span class="metric-label">Выручка за 7 дней</span><span class="metric-val mono">${{ "%.2f"|format(analytics.week_rev) }}</span></div>
            <div class="metric-row"><span class="metric-label">Выручка за 30 дней</span><span class="metric-val mono">${{ "%.2f"|format(analytics.month_rev) }}</span></div>
            <div class="metric-row"><span class="metric-label">Новых клиентов (7д)</span><span class="metric-val mono">{{ analytics.new_users_7d }}</span></div>
            <div class="metric-row"><span class="metric-label">Новых клиентов (30д)</span><span class="metric-val mono">{{ analytics.new_users_30d }}</span></div>
          </div>
        </div>
      </div>
    </div>

    <!-- ORDERS -->
    <div class="section" id="sec-orders">
      <div class="search-row">
        <input class="search-input" placeholder="🔍 Поиск..." oninput="filterTable('orderTable',this.value)">
        <div class="tabs">
          <div class="tab active" onclick="filterStatus('',this)">Все</div>
          <div class="tab" onclick="filterStatus('new',this)">Новые</div>
          <div class="tab" onclick="filterStatus('paid',this)">Оплачено</div>
          <div class="tab" onclick="filterStatus('accepted',this)">Принято</div>
          <div class="tab" onclick="filterStatus('done',this)">Готово</div>
        </div>
      </div>
      <div class="table-card"><table id="orderTable">
        <thead><tr><th>ID</th><th>Клиент</th><th>Услуга</th><th>Кол-во</th><th>Сумма</th><th>Ссылка</th><th>Статус</th><th>Дата</th><th>Действия</th></tr></thead>
        <tbody>{% for o in all_orders %}<tr data-status="{{ o.status }}">
          <td class="mono">#{{ o.id }}</td>
          <td><div class="user-cell"><div class="user-avatar" style="width:26px;height:26px;font-size:11px">{{ (o.username or o.first_name or '?')[0].upper() }}</div><div><div style="font-size:12px;font-weight:600">{{ o.first_name or '—' }}</div><div class="user-handle">{% if o.username %}@{{ o.username }}{% else %}id:{{ o.telegram_id }}{% endif %}</div></div></div></td>
          <td style="max-width:160px;font-size:12px">{{ o.service_name[:40] }}</td>
          <td class="mono">{{ o.quantity or 1 }}</td>
          <td class="mono">${{ "%.2f"|format(o.price_usd or 0) }}</td>
          <td><span class="mono" style="font-size:11px;color:var(--muted2)">{{ (o.link or '—')[:25] }}{% if o.link and o.link|length > 25 %}…{% endif %}</span></td>
          <td><span class="status s-{{ o.status }}">{{ o.status }}</span></td>
          <td class="mono" style="font-size:11px">{{ o.created_at.strftime('%d.%m.%y %H:%M') if o.created_at else '—' }}</td>
          <td style="white-space:nowrap">{% if o.status=='paid' %}<button class="action-btn btn-accept" onclick="orderAction('{{ o.id }}','accept')">✓ Принять</button> <button class="action-btn btn-reject" onclick="orderAction('{{ o.id }}','reject')">✗</button>{% elif o.status=='accepted' %}<button class="action-btn btn-accept" onclick="orderAction('{{ o.id }}','done')">✔ Готово</button> <button class="action-btn btn-refund" onclick="orderAction('{{ o.id }}','refund')">↩ Возврат</button>{% elif o.status=='new' %}<button class="action-btn btn-reject" onclick="orderAction('{{ o.id }}','cancel')">✗ Отмена</button>{% endif %}</td>
        </tr>{% endfor %}</tbody>
      </table></div>
    </div>

    <!-- USERS -->
    <div class="section" id="sec-users">
      <div class="search-row"><input class="search-input" placeholder="🔍 Поиск по имени, @username..." oninput="filterTable('usersTable',this.value)"></div>
      <div class="table-card"><table id="usersTable">
        <thead><tr><th>Клиент</th><th>Telegram ID</th><th>Баланс</th><th>Заказов</th><th>Реф. доход</th><th>Регистрация</th><th>Действия</th></tr></thead>
        <tbody>{% for u in all_users %}<tr>
          <td><div class="user-cell"><div class="user-avatar">{{ (u.username or u.first_name or '?')[0].upper() }}</div><div><div class="user-name">{{ u.first_name or '—' }}</div><div class="user-handle">{% if u.username %}@{{ u.username }}{% else %}нет username{% endif %}</div></div></div></td>
          <td class="mono">{{ u.telegram_id }}</td>
          <td><div class="balance-form"><span class="mono" style="color:var(--green)">${{ "%.2f"|format(u.balance) }}</span><input class="balance-input" id="bal_{{ u.id }}" type="number" step="0.01" placeholder="±сумма"><button class="action-btn btn-accept" onclick="adjustBalance({{ u.id }},'add')">+</button><button class="action-btn btn-reject" onclick="adjustBalance({{ u.id }},'sub')">−</button></div></td>
          <td class="mono">{{ u.orders_count }}</td>
          <td class="mono">${{ "%.2f"|format(u.referral_balance) }}</td>
          <td class="mono" style="font-size:11px">{{ u.joined_at.strftime('%d.%m.%Y') if u.joined_at else '—' }}</td>
          <td>{% if u.username %}<a href="https://t.me/{{ u.username }}" target="_blank" class="btn-sm" style="font-size:10px">✉ Написать</a>{% endif %}</td>
        </tr>{% endfor %}</tbody>
      </table></div>
    </div>

    <!-- DEPOSITS -->
    <div class="section" id="sec-deposits">
      <div class="table-card">
        <div class="table-header"><div class="table-title">Транзакции баланса</div></div>
        <table><thead><tr><th>Тип</th><th>Клиент</th><th>Сумма</th><th>Описание</th><th>Статус</th><th>Дата</th></tr></thead>
        <tbody>{% for t in transactions %}<tr>
          <td><span class="status {% if t.type=='deposit' %}s-accepted{% elif t.type=='payment' %}s-paid{% elif t.type=='refund' %}s-new{% else %}s-done{% endif %}">{{ t.type }}</span></td>
          <td><div class="user-cell"><div class="user-avatar" style="width:26px;height:26px;font-size:11px">{{ (t.username or '?')[0].upper() }}</div><div class="user-handle">{% if t.username %}@{{ t.username }}{% else %}id:{{ t.user_id }}{% endif %}</div></div></td>
          <td class="mono" style="color:{% if t.type in ['deposit','refund','referral'] %}var(--green){% else %}var(--red){% endif %}">{% if t.type in ['deposit','refund','referral'] %}+{% else %}−{% endif %}${{ "%.2f"|format(t.amount) }}</td>
          <td style="font-size:12px;color:var(--muted2)">{{ t.description or '—' }}</td>
          <td><span class="status {% if t.status=='completed' %}s-done{% else %}s-new{% endif %}">{{ t.status }}</span></td>
          <td class="mono" style="font-size:11px">{{ t.created_at.strftime('%d.%m.%y %H:%M') if t.created_at else '—' }}</td>
        </tr>{% endfor %}</tbody></table>
      </div>
    </div>

    <!-- PROMOS -->
    <div class="section" id="sec-promos">
      <div style="display:grid;grid-template-columns:1fr 360px;gap:20px">
        <div class="table-card">
          <div class="table-header"><div class="table-title">Промокоды</div></div>
          <table><thead><tr><th>Код</th><th>Скидка</th><th>Использовано</th><th>Лимит</th><th>Статус</th><th>Действие</th></tr></thead>
          <tbody>{% for p in promos %}<tr>
            <td class="mono" style="font-weight:700;color:var(--accent2)">{{ p.code }}</td>
            <td class="mono">{{ p.discount_percent }}%</td>
            <td class="mono">{{ p.used_count }}</td>
            <td class="mono">{{ p.max_uses if p.max_uses else '∞' }}</td>
            <td>{% set ex = p.max_uses > 0 and p.used_count >= p.max_uses %}<span class="status {% if p.is_active and not ex %}s-accepted{% else %}s-rejected{% endif %}">{% if ex %}исчерпан{% elif p.is_active %}активен{% else %}выкл{% endif %}</span></td>
            <td><button class="action-btn {% if p.is_active %}btn-reject{% else %}btn-accept{% endif %}" onclick="togglePromo({{ p.id }},{{ 'false' if p.is_active else 'true' }})">{{ '⊘ Откл' if p.is_active else '✓ Вкл' }}</button> <button class="action-btn btn-reject" onclick="deletePromo({{ p.id }})">✗</button></td>
          </tr>{% endfor %}{% if not promos %}<tr><td colspan="6" style="text-align:center;padding:32px;color:var(--muted)">Промокодов нет</td></tr>{% endif %}</tbody></table>
        </div>
        <div class="form-card">
          <div class="form-card-title">Новый промокод</div>
          <form method="POST" action="/promo/create">
            <div class="form-group"><label class="form-label">Код</label><input class="form-input" name="code" placeholder="STONE20" style="text-transform:uppercase" required></div>
            <div class="form-group"><label class="form-label">Скидка %</label><input class="form-input" name="discount" type="number" min="1" max="100" placeholder="20" required></div>
            <div class="form-group"><label class="form-label">Лимит (0=безлимит)</label><input class="form-input" name="max_uses" type="number" min="0" value="0"></div>
            <button class="submit-btn" type="submit" style="width:100%">Создать промокод</button>
          </form>
        </div>
      </div>
    </div>

    <!-- PARTNERS -->
    <div class="section" id="sec-partners">
      <div style="display:grid;grid-template-columns:1fr 380px;gap:20px">
        <div class="table-card">
          <div class="table-header"><div class="table-title">Партнёры и реклама</div></div>
          <table><thead><tr><th>#</th><th>Название</th><th>Тип</th><th>URL</th><th>Действие</th></tr></thead>
          <tbody>{% for num, p in partners %}<tr>
            <td class="mono">{{ num }}</td>
            <td style="font-weight:600">{{ p.name }}</td>
            <td><span class="status {% if p.is_ad %}s-paid{% else %}s-accepted{% endif %}">{{ 'Реклама' if p.is_ad else 'Партнёр' }}</span></td>
            <td><a href="{{ p.url }}" target="_blank" style="color:var(--accent2);font-size:12px;font-family:'Space Mono',monospace">{{ p.url[:35] }}{% if p.url|length > 35 %}…{% endif %}</a></td>
            <td><button class="action-btn btn-reject" onclick="deletePartner({{ p.id }})">✗ Удалить</button></td>
          </tr>{% endfor %}{% if not partners %}<tr><td colspan="5" style="text-align:center;padding:32px;color:var(--muted)">Партнёров нет</td></tr>{% endif %}</tbody></table>
        </div>
        <div class="form-card">
          <div class="form-card-title">Добавить партнёра</div>
          <form method="POST" action="/partner/create">
            <div class="form-group"><label class="form-label">Название</label><input class="form-input" name="name" placeholder="XAB-STORE" required></div>
            <div class="form-group"><label class="form-label">Описание</label><input class="form-input" name="description" placeholder="Краткое описание" required></div>
            <div class="form-group"><label class="form-label">URL</label><input class="form-input" name="url" placeholder="https://t.me/example" required></div>
            <div class="form-group"><label class="form-label">Тип</label><select class="form-input" name="is_ad"><option value="0">🤝 Партнёр</option><option value="1">📢 Реклама</option></select></div>
            <button class="submit-btn" type="submit" style="width:100%">Добавить</button>
          </form>
        </div>
      </div>
    </div>

    <!-- BROADCAST -->
    <div class="section" id="sec-broadcast">
      <div style="max-width:600px">
        <div class="form-card">
          <div class="form-card-title">📣 Рассылка всем пользователям</div>
          <form method="POST" action="/broadcast" onsubmit="return confirm('Отправить {{ stats.total_users }} пользователям?')">
            <div class="form-group" style="margin-bottom:16px"><label class="form-label">Текст (*жирный*, _курсив_)</label><textarea class="form-input" name="text" rows="6" placeholder="Текст рассылки..." style="resize:vertical" required></textarea></div>
            <button class="submit-btn" type="submit">📤 Отправить {{ stats.total_users }} клиентам</button>
          </form>
        </div>
      </div>
    </div>
  </div>
</main>

<div class="toast" id="toast"></div>
<script>
const PT={overview:'Обзор',analytics:'Аналитика',orders:'Заказы',users:'Клиенты',deposits:'Депозиты',promos:'Промокоды',partners:'Партнёры',broadcast:'Рассылка'};
function showSection(name,el){document.querySelectorAll('.section').forEach(s=>s.classList.remove('active'));document.querySelectorAll('.nav-item').forEach(n=>n.classList.remove('active'));document.getElementById('sec-'+name).classList.add('active');if(el)el.classList.add('active');document.getElementById('pageTitle').textContent=PT[name]||name;}
function showToast(msg,type='success'){const t=document.getElementById('toast');t.textContent=(type==='success'?'✓ ':'✗ ')+msg;t.className='toast show '+(type==='success'?'success':'error');setTimeout(()=>t.classList.remove('show'),3000);}
function filterTable(id,q){q=q.toLowerCase();document.querySelectorAll('#'+id+' tbody tr').forEach(tr=>{tr.style.display=tr.textContent.toLowerCase().includes(q)?'':'none';});}
function filterStatus(s,el){document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));el.classList.add('active');document.querySelectorAll('#orderTable tbody tr').forEach(tr=>{tr.style.display=(!s||tr.dataset.status===s)?'':'none';});}
async function orderAction(id,action){const labels={accept:'принять',reject:'отклонить',done:'завершить',cancel:'отменить',refund:'вернуть'};if(!confirm(labels[action]+' заказ #'+id+'?'))return;const r=await fetch('/order/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,action})});const d=await r.json();if(d.ok){showToast(d.msg||'Готово');setTimeout(()=>location.reload(),800);}else showToast(d.error||'Ошибка','error');}
async function adjustBalance(uid,op){const input=document.getElementById('bal_'+uid);const amount=parseFloat(input.value);if(!amount||amount<=0){showToast('Введите сумму','error');return;}const r=await fetch('/user/balance',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({uid,op,amount})});const d=await r.json();if(d.ok){showToast(d.msg||'Обновлено');setTimeout(()=>location.reload(),800);}else showToast(d.error||'Ошибка','error');}
async function togglePromo(id,active){const r=await fetch('/promo/toggle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,active})});const d=await r.json();if(d.ok){showToast('Обновлено');setTimeout(()=>location.reload(),600);}else showToast('Ошибка','error');}
async function deletePromo(id){if(!confirm('Удалить промокод?'))return;const r=await fetch('/promo/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});const d=await r.json();if(d.ok){showToast('Удалён');setTimeout(()=>location.reload(),600);}else showToast('Ошибка','error');}
async function deletePartner(id){if(!confirm('Удалить партнёра?'))return;const r=await fetch('/partner/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});const d=await r.json();if(d.ok){showToast('Удалён');setTimeout(()=>location.reload(),600);}else showToast('Ошибка','error');}
{% if active_section %}showSection('{{ active_section }}',document.querySelector('[onclick*={{ active_section }}]'));{% endif %}
</script></body></html>"""

# ─────────────────────────────────────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    no_password = not DASHBOARD_PASSWORD
    if request.method == "POST":
        pwd = request.form.get("password", "")
        if not DASHBOARD_PASSWORD or pwd == DASHBOARD_PASSWORD:
            session["logged_in"] = True
            return redirect(url_for("dashboard"))
        error = "Неверный пароль"
    return render_template_string(LOGIN_HTML, error=error, no_password=no_password)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    db = Session()
    try:
        flash_msg = session.pop("flash_msg", None)
        flash_type = session.pop("flash_type", "success")
        active_section = session.pop("active_section", None)
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

        total_users    = db.query(func.count(User.id)).scalar() or 0
        new_today      = db.query(func.count(User.id)).filter(User.joined_at >= today).scalar() or 0
        total_orders   = db.query(func.count(Order.id)).scalar() or 0
        today_orders   = db.query(func.count(Order.id)).filter(Order.created_at >= today).scalar() or 0
        total_revenue  = db.query(func.sum(Order.price_usd)).filter(Order.status.in_(["paid","accepted","done"])).scalar() or 0
        today_revenue  = db.query(func.sum(Order.price_usd)).filter(Order.created_at >= today, Order.status.in_(["paid","accepted","done"])).scalar() or 0
        total_balances = db.query(func.sum(User.balance)).scalar() or 0
        users_with_balance = db.query(func.count(User.id)).filter(User.balance > 0).scalar() or 0
        users_with_orders  = db.query(func.count(User.id.distinct())).join(Order, Order.user_id == User.id).scalar() or 0

        week_data, max_count = [], 1
        for i in range(6, -1, -1):
            day_start = today - timedelta(days=i)
            cnt = db.query(func.count(Order.id)).filter(Order.created_at >= day_start, Order.created_at < day_start + timedelta(days=1)).scalar() or 0
            week_data.append({"count": cnt, "label": day_start.strftime("%d.%m")})
            max_count = max(max_count, cnt)
        for d in week_data:
            d["pct"] = int(d["count"] / max_count * 100) if max_count else 0

        STATUS_META = {"new":{"label":"Новый","color":"#3b82f6"},"paid":{"label":"Оплачен","color":"#eab308"},"accepted":{"label":"Принят","color":"#22c55e"},"done":{"label":"Выполнен","color":"#86efac"},"rejected":{"label":"Отклонён","color":"#ef4444"},"cancelled":{"label":"Отменён","color":"#6b7280"}}
        status_rows = db.query(Order.status, func.count(Order.id)).group_by(Order.status).all()
        total_for_pct = max(sum(c for _, c in status_rows), 1)
        status_counts = [{**STATUS_META.get(s,{"label":s,"color":"#6b7280"}),"count":c,"pct":int(c/total_for_pct*100)} for s,c in status_rows]

        def order_dict(o, u):
            return {"id":o.id,"service_name":o.service_name or "—","price_usd":o.price_usd,"status":o.status,"created_at":o.created_at,"link":o.link,"quantity":o.quantity,"username":u.username if u else None,"first_name":u.first_name if u else None,"telegram_id":u.telegram_id if u else None}

        recent_raw = db.query(Order, User).outerjoin(User, User.id == Order.user_id).order_by(Order.created_at.desc()).limit(10).all()
        recent_orders = [order_dict(o, u) for o, u in recent_raw]

        all_raw = db.query(Order, User).outerjoin(User, User.id == Order.user_id).order_by(Order.created_at.desc()).limit(200).all()
        all_orders = [order_dict(o, u) for o, u in all_raw]

        all_users = []
        for u in db.query(User).order_by(User.joined_at.desc()).limit(200).all():
            cnt = db.query(func.count(Order.id)).filter(Order.user_id == u.id).scalar() or 0
            all_users.append({"id":u.id,"telegram_id":u.telegram_id,"username":u.username,"first_name":u.first_name,"balance":u.balance,"referral_balance":u.referral_balance,"joined_at":u.joined_at,"orders_count":cnt})

        tx_raw = db.query(Transaction, User).outerjoin(User, User.id == Transaction.user_id).filter(Transaction.status == "completed").order_by(Transaction.created_at.desc()).limit(100).all()
        transactions = [{"type":t.type,"amount":t.amount,"description":t.description,"status":t.status,"created_at":t.created_at,"user_id":t.user_id,"username":u.username if u else None} for t,u in tx_raw]

        promos = db.query(PromoCode).order_by(PromoCode.created_at.desc()).all()
        partners_raw = db.query(Partner).filter(Partner.is_active == True).order_by(Partner.created_at).all()
        partners = [(i+1, p) for i,p in enumerate(partners_raw)]

        # ── ANALYTICS ──────────────────────────────────────────────────
        paid_statuses = ["paid", "accepted", "done"]

        # Средний чек
        avg_check = db.query(func.avg(Order.price_usd)).filter(
            Order.status.in_(paid_statuses), Order.price_usd > 0
        ).scalar() or 0

        # Конверсия: пользователи с корзиной → пользователи с оплаченным заказом
        users_with_cart = db.query(func.count(CartItem.user_id.distinct())).scalar() or 0
        users_paid = db.query(func.count(Order.user_id.distinct())).filter(
            Order.status.in_(paid_statuses)
        ).scalar() or 0
        # Все кто хоть раз создал заказ + у кого была корзина = общая база воронки
        funnel_base = max(users_with_cart + users_with_orders, 1)
        conversion_pct = (users_paid / funnel_base * 100) if funnel_base > 0 else 0

        # LTV = общая выручка / количество уникальных платящих клиентов
        ltv = (total_revenue / users_paid) if users_paid > 0 else 0

        # Повторные покупатели (2+ оплаченных заказа)
        from sqlalchemy import literal_column
        repeat_sub = db.query(Order.user_id).filter(
            Order.status.in_(paid_statuses)
        ).group_by(Order.user_id).having(func.count(Order.id) >= 2).subquery()
        repeat_buyers = db.query(func.count()).select_from(repeat_sub).scalar() or 0
        repeat_pct = (repeat_buyers / users_paid * 100) if users_paid > 0 else 0

        # Заказы за 30 дней (по дням)
        month_orders_data, month_rev_data = [], []
        max_mo, max_mr = 1, 1
        for i in range(29, -1, -1):
            day_start = today - timedelta(days=i)
            day_end = day_start + timedelta(days=1)
            cnt = db.query(func.count(Order.id)).filter(
                Order.created_at >= day_start, Order.created_at < day_end
            ).scalar() or 0
            rev = db.query(func.sum(Order.price_usd)).filter(
                Order.created_at >= day_start, Order.created_at < day_end,
                Order.status.in_(paid_statuses)
            ).scalar() or 0
            lbl = day_start.strftime("%d.%m")
            short = day_start.strftime("%d") if i % 3 == 0 else ""
            month_orders_data.append({"count": cnt, "label": lbl, "short": short})
            month_rev_data.append({"amount": float(rev), "label": lbl, "short": short})
            max_mo = max(max_mo, cnt)
            max_mr = max(max_mr, float(rev))
        for d in month_orders_data:
            d["pct"] = int(d["count"] / max_mo * 100) if max_mo else 0
        for d in month_rev_data:
            d["pct"] = int(d["amount"] / max_mr * 100) if max_mr else 0

        # Топ-5 услуг по выручке
        top_svc_raw = db.query(
            Order.service_name, func.sum(Order.price_usd).label("rev")
        ).filter(
            Order.status.in_(paid_statuses), Order.price_usd > 0
        ).group_by(Order.service_name).order_by(func.sum(Order.price_usd).desc()).limit(5).all()
        max_svc_rev = max((float(r) for _, r in top_svc_raw), default=1)
        top_services = [{"name": n[:30], "revenue": float(r), "pct": int(float(r) / max_svc_rev * 100)} for n, r in top_svc_raw]

        # Воронка
        funnel_users = total_users
        funnel_cart = users_with_cart
        funnel_ordered = users_with_orders
        funnel_paid = users_paid
        safe_total = max(funnel_users, 1)
        funnel_cart_pct = funnel_cart / safe_total * 100
        funnel_ordered_pct = funnel_ordered / safe_total * 100
        funnel_paid_pct = funnel_paid / safe_total * 100

        # Дополнительные метрики
        yesterday = today - timedelta(days=1)
        yesterday_orders = db.query(func.count(Order.id)).filter(
            Order.created_at >= yesterday, Order.created_at < today
        ).scalar() or 0
        avg_daily_orders = sum(d["count"] for d in month_orders_data) / 30
        today_rev = float(today_revenue)
        week_start = today - timedelta(days=7)
        month_start = today - timedelta(days=30)
        week_rev = float(db.query(func.sum(Order.price_usd)).filter(
            Order.created_at >= week_start, Order.status.in_(paid_statuses)
        ).scalar() or 0)
        month_rev = float(db.query(func.sum(Order.price_usd)).filter(
            Order.created_at >= month_start, Order.status.in_(paid_statuses)
        ).scalar() or 0)
        new_users_7d = db.query(func.count(User.id)).filter(User.joined_at >= week_start).scalar() or 0
        new_users_30d = db.query(func.count(User.id)).filter(User.joined_at >= month_start).scalar() or 0

        analytics = {
            "avg_check": float(avg_check),
            "conversion_pct": conversion_pct,
            "ltv": ltv,
            "repeat_buyers": repeat_buyers,
            "repeat_pct": repeat_pct,
            "month_orders": month_orders_data,
            "month_revenue": month_rev_data,
            "top_services": top_services,
            "funnel_users": funnel_users,
            "funnel_cart": funnel_cart,
            "funnel_cart_pct": funnel_cart_pct,
            "funnel_ordered": funnel_ordered,
            "funnel_ordered_pct": funnel_ordered_pct,
            "funnel_paid": funnel_paid,
            "funnel_paid_pct": funnel_paid_pct,
            "today_orders": today_orders,
            "yesterday_orders": yesterday_orders,
            "avg_daily_orders": avg_daily_orders,
            "today_rev": today_rev,
            "week_rev": week_rev,
            "month_rev": month_rev,
            "new_users_7d": new_users_7d,
            "new_users_30d": new_users_30d,
        }

        stats = {"total_users":total_users,"new_today":new_today,"total_orders":total_orders,"today_orders":today_orders,"total_revenue":total_revenue,"today_revenue":today_revenue,"total_balances":total_balances,"users_with_balance":users_with_balance,"users_with_orders":users_with_orders,"week_orders":week_data,"status_counts":status_counts}
        return render_template_string(DASHBOARD_HTML, stats=stats, analytics=analytics, recent_orders=recent_orders, all_orders=all_orders, all_users=all_users, transactions=transactions, promos=promos, partners=partners, flash_msg=flash_msg, flash_type=flash_type, active_section=active_section)
    finally:
        db.close()


@app.route("/order/action", methods=["POST"])
@login_required
def order_action():
    data = request.get_json()
    order_id, action = data.get("id"), data.get("action")
    STATUS_MAP = {"accept":"accepted","reject":"rejected","done":"done","cancel":"cancelled","refund":"refunded"}
    if action not in STATUS_MAP:
        return jsonify(ok=False, error="Неизвестное действие")
    db = Session()
    try:
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            return jsonify(ok=False, error="Заказ не найден")
        order.status = STATUS_MAP[action]
        order.updated_at = datetime.utcnow()
        if action in ("reject","cancel","refund") and order.price_usd and order.user_id:
            user = db.query(User).filter(User.id == order.user_id).first()
            if user:
                user.balance += order.price_usd
                db.add(Transaction(user_id=user.id, type="refund", amount=order.price_usd, description=f"Возврат заказа #{order_id}", status="completed", completed_at=datetime.utcnow()))
        db.commit()
        return jsonify(ok=True, msg=f"Заказ #{order_id} → {STATUS_MAP[action]}")
    except Exception as e:
        db.rollback()
        return jsonify(ok=False, error=str(e))
    finally:
        db.close()


@app.route("/user/balance", methods=["POST"])
@login_required
def user_balance():
    data = request.get_json()
    uid, op, amount = data.get("uid"), data.get("op"), float(data.get("amount", 0))
    if amount <= 0:
        return jsonify(ok=False, error="Некорректная сумма")
    db = Session()
    try:
        user = db.query(User).filter(User.id == uid).first()
        if not user:
            return jsonify(ok=False, error="Пользователь не найден")
        if op == "sub" and user.balance < amount:
            return jsonify(ok=False, error="Недостаточно средств")
        user.balance += amount if op == "add" else -amount
        db.add(Transaction(user_id=uid, type="deposit" if op=="add" else "payment", amount=amount, description=f"{'Пополнение' if op=='add' else 'Списание'} из панели", status="completed", completed_at=datetime.utcnow()))
        db.commit()
        return jsonify(ok=True, msg=f"Баланс {'пополнен' if op=='add' else 'уменьшен'} на ${amount:.2f}")
    except Exception as e:
        db.rollback()
        return jsonify(ok=False, error=str(e))
    finally:
        db.close()


@app.route("/promo/create", methods=["POST"])
@login_required
def promo_create():
    code = request.form.get("code","").upper().strip()
    discount = float(request.form.get("discount", 0))
    max_uses = int(request.form.get("max_uses", 0))
    if not code or discount <= 0:
        session["flash_msg"], session["flash_type"], session["active_section"] = "Заполните все поля", "error", "promos"
        return redirect(url_for("dashboard"))
    db = Session()
    try:
        if db.query(PromoCode).filter(PromoCode.code == code).first():
            session["flash_msg"], session["flash_type"] = f"Промокод {code} уже существует", "error"
        else:
            db.add(PromoCode(code=code, discount_percent=discount, max_uses=max_uses))
            db.commit()
            session["flash_msg"], session["flash_type"] = f"Промокод {code} создан: -{discount}%", "success"
        session["active_section"] = "promos"
        return redirect(url_for("dashboard"))
    finally:
        db.close()


@app.route("/promo/toggle", methods=["POST"])
@login_required
def promo_toggle():
    data = request.get_json()
    db = Session()
    try:
        p = db.query(PromoCode).filter(PromoCode.id == data["id"]).first()
        if not p: return jsonify(ok=False, error="Не найден")
        p.is_active = bool(data["active"])
        db.commit()
        return jsonify(ok=True)
    finally:
        db.close()


@app.route("/promo/delete", methods=["POST"])
@login_required
def promo_delete():
    data = request.get_json()
    db = Session()
    try:
        p = db.query(PromoCode).filter(PromoCode.id == data["id"]).first()
        if not p: return jsonify(ok=False, error="Не найден")
        db.delete(p)
        db.commit()
        return jsonify(ok=True)
    finally:
        db.close()


@app.route("/partner/create", methods=["POST"])
@login_required
def partner_create():
    name = request.form.get("name","").strip()
    description = request.form.get("description","").strip()
    url = request.form.get("url","").strip()
    is_ad = request.form.get("is_ad","0") == "1"
    if not name or not url:
        session["flash_msg"], session["flash_type"], session["active_section"] = "Заполните все поля", "error", "partners"
        return redirect(url_for("dashboard"))
    db = Session()
    try:
        db.add(Partner(name=name, description=description, url=url, is_ad=is_ad))
        db.commit()
        session["flash_msg"], session["flash_type"], session["active_section"] = f"Партнёр {name} добавлен", "success", "partners"
        return redirect(url_for("dashboard"))
    finally:
        db.close()


@app.route("/partner/delete", methods=["POST"])
@login_required
def partner_delete():
    data = request.get_json()
    db = Session()
    try:
        p = db.query(Partner).filter(Partner.id == data["id"]).first()
        if not p: return jsonify(ok=False, error="Не найден")
        p.is_active = False
        db.commit()
        return jsonify(ok=True)
    finally:
        db.close()


@app.route("/broadcast", methods=["POST"])
@login_required
def broadcast():
    text = request.form.get("text","").strip()
    if not text:
        session["flash_msg"], session["flash_type"], session["active_section"] = "Введите текст", "error", "broadcast"
        return redirect(url_for("dashboard"))

    def do_broadcast():
        import requests as req
        db2 = Session()
        try:
            ids = [r[0] for r in db2.query(User.telegram_id).all()]
        finally:
            db2.close()
        for tg_id in ids:
            try:
                req.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                         json={"chat_id": tg_id, "text": f"📣 *Сообщение от TG STONE:*\n\n{text}", "parse_mode": "Markdown"}, timeout=5)
                time.sleep(0.05)
            except Exception:
                pass

    threading.Thread(target=do_broadcast, daemon=True).start()
    session["flash_msg"], session["flash_type"], session["active_section"] = "Рассылка запущена", "success", "broadcast"
    return redirect(url_for("dashboard"))


@app.route("/health")
def health():
    return "ok", 200


@app.route("/webhook/<bot_token>", methods=["POST"])
def telegram_webhook(bot_token):
    if bot_token != BOT_TOKEN:
        return "forbidden", 403
    try:
        import telebot
        json_data = request.get_data(as_text=True)
        try:
            import bot as bot_module
            tg_bot = bot_module.bot
        except Exception:
            tg_bot = telebot.TeleBot(BOT_TOKEN)
        tg_bot.process_new_updates([telebot.types.Update.de_json(json_data)])
        return "ok", 200
    except Exception:
        return "error", 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=DASHBOARD_PORT, debug=False)
