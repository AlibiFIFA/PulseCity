"""Build native laboratory HTML from canonical JSON. No external packages."""
from pathlib import Path
import html
import json
import os
import re

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
DATA = json.loads((HERE / "native-project.json").read_text(encoding="utf-8"))
def esc(value): return html.escape(str(value), quote=True)
def text(value):
    value = str(value)
    output, previous = [], 0
    for match in re.finditer(r'https?://[^\s<>"«»]+|(?:native/|docs/|tests/|ai/|game/|assets/)[A-Za-zА-Яа-яЁё0-9_./-]+', value):
        output.append(esc(value[previous:match.start()]))
        path = match.group(0).rstrip(".,;)")
        target = PROJECT / path
        if path.startswith(('https://', 'http://')) or target.is_file():
            href = path if path.startswith(('https://', 'http://')) else os.path.relpath(target, HERE).replace("\\", "/")
            output.append(f'<a href="{esc(href)}">{esc(path)}</a>')
            output.append(esc(match.group(0)[len(path):]))
        else: output.append(esc(match.group(0)))
        previous = match.end()
    output.append(esc(value[previous:]))
    return "".join(output)
def table(headers, rows):
    assert all(len(row) == len(headers) for row in rows), "Unequal row width"
    return '<div class="table-wrap"><table><thead><tr>' + ''.join(f'<th scope="col">{esc(v)}</th>' for v in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{text(v)}</td>' for v in row) + '</tr>' for row in rows) + '</tbody></table></div>'
def sections(items):
    result = []
    for item in items:
        result.append('<section><h2>' + esc(item['heading']) + '</h2>')
        result.extend('<p>' + text(p) + '</p>' for p in item.get('paragraphs', []))
        if item.get('bullets'): result.append('<ul>' + ''.join('<li>' + text(p) + '</li>' for p in item['bullets']) + '</ul>')
        if item.get('table'): result.append(table(item['table']['headers'], item['table']['rows']))
        if item.get('image'):
            value = item['image']; path = value.get('path', '') if isinstance(value, dict) else value
            caption = value.get('caption', '') if isinstance(value, dict) else ''
            if (PROJECT / path).is_file():
                href = os.path.relpath(PROJECT / path, HERE).replace('\\', '/')
                result.append(f'<figure><img src="{esc(href)}" alt="{esc(caption)}"><figcaption>{esc(caption)}</figcaption></figure>')
        result.append('</section>')
    return ''.join(result)
def page(filename, title, intro, body, extra=''):
    lab_match = re.fullmatch(r'lab(\d{2})\.html', filename)
    word_link = f'<a href="../output/reports/lab{lab_match.group(1)}.docx">Скачать отчёт Word</a>' if lab_match else ''
    payload = f'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} · Pulse City</title><link rel="stylesheet" href="style.css"></head><body>
<nav aria-label="Документы"><a class="brand" href="index.html">PULSE CITY <small>Учебный проект</small></a><a href="index.html">Лабораторные</a><a href="board.html">Kanban</a><a href="defense.html">Защита</a><a href="presentation.html">Презентация</a></nav><main><header><p class="eyebrow">Тема 13 / Pulse City {esc(DATA['metadata']['version'])} / Godot 4.7.2 / 18.10.2026</p><h1>{esc(title)}</h1><p class="lead">{esc(intro)}</p><div class="meta"><span>Ернур и Алиби</span><span>Локальная Windows-игра</span><span>Лабораторные 8–15</span></div></header><div class="actions no-print"><button onclick="window.print()">Печать / PDF</button>{word_link}<a href="../native/README_NATIVE.txt">Запуск игры</a><a href="native-project.json">Исходный отчёт JSON</a></div><aside class="notice">У каждого результата указаны версия и доказательство. Автотесты не заменяют внешних пользователей, историю двух авторов или согласование изменений с преподавателем.</aside>{body}<footer>{esc(DATA['metadata']['honesty_note'])}</footer></main>{extra}</body></html>'''
    (HERE / filename).write_text(payload, encoding='utf-8')
def build_labs():
    assert sorted(lab['number'] for lab in DATA['labs']) == list(range(8, 16))
    for lab in DATA['labs']: page(f"lab{lab['number']:02}.html", f"Лабораторная {lab['number']}. {lab['title']}", lab['intro'], sections(lab['sections']))
def build_index():
    body = '<section><h2>Документы по работам</h2><div class="grid">' + ''.join(f'<a class="card" href="lab{lab["number"]:02}.html"><small>Лабораторная {lab["number"]}</small><h2>{esc(lab["title"])}</h2><p>{esc(lab["intro"])}</p></a>' for lab in DATA['labs']) + '</div></section>'
    body += '<section><h2>Что сдаётся</h2><p>Игра запускается через START_NATIVE.cmd или PulseCity.exe. Эти страницы — документация, а не браузерная игра. Word/PDF собираются из того же JSON.</p>'
    reports = [f'<li><a href="../output/reports/lab{lab["number"]:02}.docx">Лабораторная {lab["number"]} — единый отчёт Word</a></li>' for lab in DATA['labs']]
    body += '<ul>' + ''.join(reports) + '</ul>'
    pdf = PROJECT / 'output/pdf/Pulse-City-Labs-8-15.pdf'
    if pdf.is_file(): body += '<p><a href="../output/pdf/Pulse-City-Labs-8-15.pdf">Все лабораторные в одном PDF</a></p>'
    body += '<p><a href="archive/browser-docs-2026-10-18.zip">Архив браузерных документов</a> хранится отдельно. Исходная методичка не изменена.</p></section><section><h2>Матрица готовности</h2>' + table(['Требование','Статус','Доказательство','Осталось'], [[r[k] for k in ['requirement','status','evidence','remaining']] for r in DATA['requirements_status']]) + '</section><section><h2>Действия участников</h2><ol>' + ''.join('<li>' + text(v) + '</li>' for v in DATA['pending_actions']) + '</ol></section>'
    if (HERE / 'release-0.13.html').is_file():
        body = '<aside class="notice"><a href="release-0.13.html">Текущая игра 0.13: шесть доработок и новые проверки</a>. Отчёты ниже описывают проверенную 0.12.</aside>' + body
    page('index.html', 'Проект Pulse City', 'Лабораторные 8–15: нативная игра, архитектура, AI, доказательства и защита.', body)
def build_board():
    body = '<p>Плановые ответственные не подтверждают личный вклад. Недели относительные. Статусы отражают указанные доказательства, а не восстановленную историю.</p><div class="actions no-print"><button id="export-board">Экспорт среза</button><button class="secondary" id="reset-board">Исходный план</button></div><p id="board-status" role="status"></p><div class="kanban" id="board"></div>'
    tasks = json.dumps(DATA['wbs'], ensure_ascii=False).replace('</', '<\\/')
    script = '''<script>
const original=TASKS,key='pulse-city-native-v012-board',columns=['Backlog','To Do','In Progress','Testing','Done'];let tasks=structuredClone(original);
try{const stored=JSON.parse(localStorage.getItem(key)||'null');if(stored&&Array.isArray(stored.tasks))tasks=original.map(t=>({...t,status:columns.includes(stored.tasks.find(s=>s.id===t.id)?.status)?stored.tasks.find(s=>s.id===t.id).status:t.status}));}catch{}
const board=document.getElementById('board'),status=document.getElementById('board-status');
function save(){try{localStorage.setItem(key,JSON.stringify({version:'0.12',tasks}));status.textContent='Срез сохранён только в этом браузере.';}catch{status.textContent='Хранилище недоступно: экспортируйте срез.';}}
function render(){board.replaceChildren();for(const name of columns){const column=document.createElement('section');column.className='kanban-column';const title=document.createElement('h2');title.textContent=name+' · '+tasks.filter(t=>t.status===name).length;column.append(title);for(const t of tasks.filter(t=>t.status===name)){const card=document.createElement('article');card.className='kanban-card';const tag=document.createElement('small');tag.textContent=t.id+' / '+t.priority;const heading=document.createElement('h3');heading.textContent=t.title;const info=document.createElement('p');info.textContent=t.owner+' · '+t.week;const evidence=document.createElement('p');evidence.textContent=t.evidence;const label=document.createElement('label');label.textContent='Статус ';const select=document.createElement('select');select.setAttribute('aria-label',t.id+' статус');for(const value of columns){const opt=document.createElement('option');opt.value=value;opt.textContent=value;select.append(opt);}select.value=t.status;select.onchange=()=>{t.status=select.value;save();render();};label.append(select);card.append(tag,heading,info,evidence,label);column.append(card);}board.append(column);}}
document.getElementById('reset-board').onclick=()=>{tasks=structuredClone(original);save();render();};document.getElementById('export-board').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify({version:'0.12',exported_at:new Date().toISOString(),note:'Локальный срез, не история GitHub',tasks},null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='pulse-city-kanban-0.12.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};render();</script>'''.replace('TASKS',tasks)
    page('board.html','Kanban проекта','32 задачи, пять стадий и отделение технической готовности от внешних подтверждений.',body,script)
def build_presentation():
    body='<div class="slides">'+''.join(f'<section class="slide" data-slide="{i}"><p class="eyebrow">{i+1} / {len(DATA["presentation"])} · 20 секунд</p><h2>{esc(item["title"])}</h2><p>{esc(item["body"])}</p></section>' for i,item in enumerate(DATA['presentation']))+'</div><div class="slide-controls no-print"><button id="prev-slide">← Назад</button><span id="slide-number" aria-live="polite"></span><button id="next-slide">Далее →</button></div>'
    script='''<script>const slides=[...document.querySelectorAll('.slide')];let at=0;function show(){slides.forEach((s,i)=>s.hidden=i!==at);document.getElementById('slide-number').textContent=(at+1)+' / '+slides.length;document.getElementById('prev-slide').disabled=at===0;document.getElementById('next-slide').disabled=at===slides.length-1;}function move(d){at=Math.max(0,Math.min(slides.length-1,at+d));show();}document.getElementById('prev-slide').onclick=()=>move(-1);document.getElementById('next-slide').onclick=()=>move(1);document.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'){e.preventDefault();move(-1);}if(e.key==='ArrowRight'){e.preventDefault();move(1);}});show();</script>'''
    page('presentation.html','Презентация · 2 минуты','Problem → Idea → Game → Audience → Technologies → AI → Commercialization → Result.',body,script)
def build_defense():
    body='<section><h2>Перед занятием</h2><ul>'+''.join('<li>'+text(v)+'</li>' for v in DATA['pending_actions'])+'</ul></section><section><h2>Live Demo · 3–4 минуты</h2>'+table(['Время','Кто','Действие'],[[r[k] for k in ['time','owner','action']] for r in DATA['demo']])+'</section><section><h2>Вопросы участникам</h2>'+table(['Кому','Вопрос','Объяснение'],[[r[k] for k in ['owner','question','answer']] for r in DATA['qa']])+'</section><aside class="notice pending">'+esc(DATA['metadata']['scope_deviation'])+'</aside>'
    page('defense.html','Порядок защиты','Памятка для двух участников: показать продукт, объяснить AI и подтвердить собственный вклад.',body)
if __name__=='__main__':
    build_labs();build_index();build_board();build_presentation();build_defense()
    print('Built 12 native HTML documents from docs/native-project.json')
