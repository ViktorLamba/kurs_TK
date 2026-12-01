'use strict';

const $ = id => document.getElementById(id);
const page = document.body.dataset.page;
const controls = $('controls');
const result = $('result');
const families = {
  rm:'Рида — Маллера RM(1,m)', biorthogonal:'Биортогональный', rows:'Строки Адамара',
  simplex:'Симплекс', hamming:'Хэмминг (7,4)', extended:'Хэмминг (8,4)',
  repetition:'Повторный', uncoded:'Без кодирования'
};
const methods = {sylvester:'Сильвестр', walsh:'Уолш — Адамар', paley:'Пэли I', tensor:'Тензорное произведение', custom:'Пользовательская CSV'};
const algorithms = {correlation:'Корреляция', hamming:'Расстояние Хэмминга', fwht:'FWHT', soft:'Мягкая корреляция'};
const models = {bsc:'BSC', bec:'BEC', awgn:'AWGN / BPSK', manual:'Ручные позиции', fixed:'Случайные позиции', burst:'Пакет ошибок', gilbert:'Гилберт — Эллиотт'};
const states = {queued:'В очереди', running:'Выполняется', completed:'Завершён', cancelled:'Отменён', failed:'Ошибка', interrupted:'Прерван'};
const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const select = (name,label,options,initial) => `<label>${label}<select name="${name}">${Object.entries(options).map(([v,t]) => `<option value="${v}" ${v===initial?'selected':''}>${t}</option>`).join('')}</select></label>`;
const number = (name,label,value,step=1) => `<label>${label}<input required name="${name}" type="number" step="${step}" value="${value}"></label>`;
const textarea = (name,label,value='') => `<label>${label}<textarea name="${name}" spellcheck="false">${esc(value)}</textarea></label>`;
const button = (label, id) => `<button type="button" id="${id}">${label}</button>`;
const panel = (title, body) => `<section class="panel"><h2>${title}</h2>${body}</section>`;
const grid = content => `<div class="grid">${content}</div>`;
const table = (heads, rows) => `<div class="scroll"><table><thead><tr>${heads.map(x=>`<th>${esc(x)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(x=>`<td>${esc(x)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const fmt = value => value == null ? '—' : Number(value.toPrecision(5)).toString();
const metrics = items => `<div class="metrics">${items.map(([name,value])=>`<div class="metric"><small>${esc(name)}</small><strong>${esc(value)}</strong></div>`).join('')}</div>`;
const chartBox = id => `<section class="panel chart" id="${id}"></section>`;
let redraw = () => {};
$('theme').onclick = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
  localStorage.setItem('theme',root.dataset.theme);
  redraw();
};

function notify(message='', error=false) {
  $('notice').textContent = message;
  $('notice').className = error ? 'error' : '';
}
async function request(path,data,method=data===undefined?'GET':'POST') {
  const response = await fetch('/api'+path,{method,headers:data===undefined?{}:{'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data)});
  if (!response.ok) {
    const {detail} = await response.json().catch(()=>({detail:response.statusText}));
    throw new Error(Array.isArray(detail) ? detail.map(v=>v.loc.slice(1).join('.')+' · '+v.msg).join(' / ') : detail);
  }
  return response;
}
async function api(...args) {
  const response = await request(...args);
  return response.status===204?null:response.json();
}
async function download(path,data,name) {
  const blob = await (await request(path,data)).blob();
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
function action(fn) {
  return async event => {
    event?.preventDefault();
    notify('Выполняется…');
    try { await fn(event); notify(); }
    catch (error) { notify(error.message,true); }
  };
}
function form(element, title, fields, submit, handler) {
  element.innerHTML = panel(title,`<form><fieldset>${fields}</fieldset><button type="submit">${submit}</button></form>`);
  const node = element.querySelector('form');
  node.onsubmit = action(async () => {
    const data = new FormData(node);
    const field = node.querySelector('fieldset');
    field.disabled = node.querySelector('button').disabled = true;
    try { await handler(Object.fromEntries(data), data); }
    finally { field.disabled = node.querySelector('button').disabled = false; }
  });
  return node;
}
function matrixFields(withFamily=false) {
  return grid((withFamily?select('family','Семейство',families):'')+
     select('method','Конструкция',methods)+number('order','Порядок / длина повтора',8))+
    `<details><summary>Множители и пользовательская матрица</summary>${grid(
      select('method1','Первый множитель',baseMethods())+number('order1','Порядок первого',2)+
      select('method2','Второй множитель',baseMethods())+number('order2','Порядок второго',4))}${textarea('csv','CSV с элементами ±1 или 0/1')}<label>Загрузить CSV<input type="file" accept=".csv,text/csv" class="csv-file"></label></details>`;
}
function baseMethods() { return {sylvester:methods.sylvester,walsh:methods.walsh,paley:methods.paley}; }
function bindCSV(node) {
  node.querySelector('.csv-file').onchange = action(async e=>{
    const file = e.target.files[0];
    if (!file) return;
    if (file.size>300000) throw new Error('CSV превышает 300 КБ');
    node.elements.csv.value=await file.text();
    node.elements.method.value='custom';
    if (node.elements.family && ['rm','simplex'].includes(node.elements.family.value)) node.elements.family.value='biorthogonal';
  });
}
function spec(d) {
  const s = {family:d.family,method:d.method,order:+d.order,
    factors:[{method:d.method1,order:+d.order1},{method:d.method2,order:+d.order2}]};
  if (d.method==='custom' && !['rm','simplex'].includes(d.family)) {
    s.matrix=d.csv.trim().split(/\r?\n/).map(row=>row.split(',').map(x=>{
      if (!/^[+-]?[01]$/.test(x.trim())) throw new Error('Некорректный элемент CSV');
      return +x;
    }));
  }
  return s;
}
function channelFields() {
  return grid(select('model','Канал',models)+number('p','Вероятность p / p в хорошем состоянии',.05,'any')+
    number('ebn0','Eb/N0, дБ',3,'any')+number('count','Число ошибок',1)+
    number('seed','Seed',42)+textarea('positions','Позиции с нуля через пробел'))+
    `<details><summary>Гилберт — Эллиотт</summary>${grid(number('good_to_bad','Из хорошего в плохое',.03,'any')+
      number('bad_to_good','Из плохого в хорошее',.2,'any')+number('bad_error','Ошибка в плохом состоянии',.6,'any'))}</details>`;
}
function channel(d) {
  return {model:d.model,p:+d.p,ebn0:+d.ebn0,count:+d.count,seed:+d.seed,
    positions:d.positions.trim().split(/[ ,]+/).filter(Boolean).map(Number),
    good_to_bad:+d.good_to_bad,bad_to_good:+d.bad_to_good,bad_error:+d.bad_error};
}
function plot(id, traces, title, axes={}) {
  const node=$(id);
  if (!node) return;
  if (!traces.some(trace=>trace.y?.length && (trace.z || trace.y.some(value=>value!==null)))) {
    if (node.data) Plotly.purge(node);
    node.innerHTML=`<h2>${esc(title)}</h2><p>Нет точек для выбранного представления.</p>`;
    return;
  }
  const styles=getComputedStyle(document.documentElement);
  const c=n=>styles.getPropertyValue(n).trim();
  Plotly.react(node,traces,{title:{text:title,font:{size:15}},paper_bgcolor:c('--panel'),plot_bgcolor:c('--panel'),
    font:{color:c('--txt')},margin:{t:42,b:53,l:56,r:16},autosize:true,
    colorway:[c('--accent'),'#789eff','#f09d5b','#e283b2','#8ecb70','#c1a8ff'],
    legend:{orientation:'h'},xaxis:{gridcolor:c('--line'),...axes.x},yaxis:{gridcolor:c('--line'),...axes.y}},
    {responsive:true,displaylogo:false,toImageButtonOptions:{format:'png',filename:id}});
}
function codeMetrics(p) {
  return metrics([['Длина n',p.n],['Мощность M',p.M],['Размерность k',p.k],
    ['Бит/блок',p.information_bits],['Расстояние d',p.d],['Исправляет',p.t],
    ['Обнаруживает',p.detectable],['Скорость',fmt(p.rate)],['Избыточность',fmt(p.redundancy)],
    ['Линейный',p.linear?'Да':'Нет']]);
}
function dashboard() {
  result.innerHTML=`<section class="panel hero"><h2>Исследуйте, как коды исправляют ошибки</h2>
    <p>Постройте ортогональную матрицу, передайте сообщение через канал с помехами и измерьте точность восстановления.</p>
    <div class="actions"><a class="link-button primary" href="/lab/experiments">Новый эксперимент</a><a class="link-button" href="/lab/matrices">Построить матрицу</a><a class="link-button" href="/lab/pipeline">Передать сообщение</a></div></section><div id="dashboard-data"></div>`;
  return action(async ()=>{
    const data=await api('/dashboard');
    $('dashboard-data').innerHTML=panel('Возможности лаборатории',metrics([['Методы построения',Object.keys(methods).length],
      ['Алгоритмы декодирования',Object.keys(algorithms).length],['Завершённые эксперименты',data.completed]]))+
      panel('Последние результаты',data.recent.length?data.recent.map(r=>`<p><a href="/lab/experiments?id=${r.id}">#${r.id} · ${families[r.settings.code.family]} · ${models[r.settings.channel.model]}</a></p>`).join(''):'<p>Запустите эксперимент, чтобы увидеть его здесь.</p>');
  })();
}
function matrices() {
  bindCSV(form(controls,'Конструкция',matrixFields(),'Построить',async d=>{
    const s=spec(d), m=await api('/matrices/generate',s);
    result.innerHTML=panel('Свойства матрицы',metrics([['Порядок',m.order],['Квадратная','Да'],['Элементы','Допустимы'],['Ортогональна',m.orthogonal?'Да':'Нет'],['Ранг',m.rank],['Определитель',m.determinant]])+
      `<div class="actions">${select('view','Представление',{matrix:'Биполярное',binary:'Двоичное',normalized:'Нормализованное',transpose:'Транспонированное',gram:'Произведение H × Hᵀ'})}${button('CSV','matrix-export')}</div><div id="matrix-table"></div>`)+
      `<div class="charts">${chartBox('matrix-map')}${chartBox('gram-map')}</div>`;
    const view=result.querySelector('select');
    const heat=z=>[{x:z[0].map((_,i)=>i),y:z.map((_,i)=>i),z,type:'heatmap',colorscale:'Teal'}];
    redraw=()=>{
      plot('matrix-map',heat(m[view.value]),view.selectedOptions[0].text);
      plot('gram-map',heat(m.gram),'Произведение H × Hᵀ');
    };
    view.onchange=()=>{
      const rows=m[view.value];
      $('matrix-table').innerHTML=table(rows[0].map((_,i)=>i),rows);
      redraw();
    };
    $('matrix-export').onclick=action(()=>download('/matrices/export',s,'matrix.csv'));
    view.onchange();
  }));
}
function codes() {
  bindCSV(form(controls,'Кодовая книга',matrixFields(true),'Исследовать',async d=>{
    const s=spec(d), {parameters:p,words}=await api('/codes/analyze',s);
    const indices=Object.fromEntries(words.map((_,i)=>[i,i]));
    result.innerHTML=panel('Параметры',codeMetrics(p)+`<p>Теоретическое d = ${p.theory.d}. Расчёт по кодовой книге даёт d = ${p.d}. FWHT ${p.fwht?'доступно':'неприменимо'}.</p>`)+
      `<div class="charts">${chartBox('weights')}${chartBox('distances')}</div>`+
      panel('Сравнение слов',grid(select('left','Первое слово',indices,0)+select('right','Второе слово',indices,1))+'<p class="bits" id="word-pair"></p>')+
      panel('Кодовые слова',`<div class="actions">${button('CSV','code-csv')}${button('TXT','code-txt')}</div>`+table(['Индекс','Кодовое слово','Вес'],words.map((w,i)=>[i,w,[...w].filter(x=>x==='1').length])));
    for(const format of ['csv','txt']) $('code-'+format).onclick=action(()=>download('/codes/export',{...s,format},'codewords.'+format));
    const [left,right]=result.querySelectorAll('select');
    const show=()=>{
      const a=words[left.value], b=words[right.value], different=[...a].flatMap((x,i)=>x===b[i]?[]:[i]);
      $('word-pair').innerHTML=`${highlight(a,different)}<br>${highlight(b,different)}<br>d = ${different.length}`;
    };
    left.onchange=right.onchange=show;
    show();
    const histogram=o=>[{x:Object.keys(o).map(Number),y:Object.values(o),type:'bar'}];
    redraw=()=>{plot('weights',histogram(p.weights),'Весовой спектр');plot('distances',histogram(p.distances),'Попарные расстояния');};
    redraw();
  }));
}
function highlight(word, errors=[], changed=[]) {
  const e=new Set(errors), c=new Set(changed);
  return [...word].map((x,i)=>`<span class="${e.has(i)?'error-bit':c.has(i)?'changed':''}">${esc(x)}</span>`).join('');
}
function drawScores(block,id) {
  if (block) plot(id,[{x:block.scores.map((_,i)=>i),y:block.scores,type:'bar'}],'Оценки кодовых слов',{x:{title:{text:'Индекс'}}});
}
function pipeline() {
  const node=form(controls,'Передача сообщения',matrixFields(true)+
    grid(select('format','Формат',{text:'Текст UTF-8',bits:'Двоичный',hex:'HEX',random:'Случайный',indices:'Индексы'})+
      select('algorithm','Декодирование',algorithms)+number('length','Длина случайного сообщения',32))+
    textarea('message','Сообщение','Адамар')+channelFields(),'Передать',async d=>{
    const r=await api('/channels/simulate',{code:spec(d),format:d.format,message:d.message,length:+d.length,seed:+d.seed,algorithm:d.algorithm,channel:channel(d)});
    result.innerHTML=panel('Исходное и восстановленное сообщение',
      `<pre>${esc(r.encoded.bits ?? r.encoded.original)}</pre><p>Исходная длина ${r.encoded.original_length}, добавлено битов ${r.encoded.padding}.</p>
      <pre>${esc(r.restored)}</pre><p>${r.match?'Сообщение восстановлено.':'Восстановление содержит ошибки.'} ${r.ambiguous?'Обнаружены равнозначные решения.':''}</p>
      <details><summary>Полная закодированная последовательность</summary><pre>${esc(r.transmitted)}</pre></details>`)+
      panel('Этапы по блокам',`<div class="scroll"><table><thead><tr><th>Блок</th><th>Индекс</th><th>Кодер</th><th>Канал</th><th>Декодер</th><th>Неоднозначность</th></tr></thead><tbody>${r.decoded.map((b,i)=>`<tr><td>${esc(r.encoded.blocks[i].block)}</td><td>${r.encoded.blocks[i].index}</td><td class="bits">${b.transmitted}</td><td class="bits">${highlight(b.received,[...b.errors,...b.erasures])}</td><td class="bits">${highlight(b.word,[],b.changed)}</td><td>${b.ambiguous?b.ties.join(', '):'—'}</td></tr>`).join('')}</tbody></table></div>
        <p>Розовый обозначает ошибку или стирание, синий — позицию, изменённую декодером.</p>`)+
      panel('Разбор блока',select('block','Блок',Object.fromEntries(r.decoded.map((_,i)=>[i,i+1])))+
        '<pre id="stages"></pre>')+chartBox('scores');
    const block=result.querySelector('select');
    redraw=()=>{
      const b=r.decoded[block.value];
      $('stages').textContent=(d.model==='awgn'?'Отсчёты: '+b.signal.map(fmt).join(' ')+'\n':'')+
        b.stages.map((s,i)=>`Этап ${i+1}: ${s.map(fmt).join(' ')}`).join('\n');
      drawScores(b,'scores');
    };
    block.onchange=redraw;
    redraw();
  });
  bindCSV(node);
  const standalone=document.createElement('div');
  controls.append(standalone);
  form(standalone,'Декодирование принятого слова',grid(select('format','Представление',{hard:'0, 1 и ? (стирание)',soft:'Вещественные отсчёты'})+
    select('algorithm','Алгоритм',algorithms))+textarea('received','Принятое слово','00000000'),'Декодировать',async d=>{
    const config=Object.fromEntries(new FormData(node));
    const b=await api('/decode',{...d,code:spec(config)});
    result.innerHTML=panel('Декодированное слово',`<pre>${b.word}</pre><p>Информация: ${b.information}. Индекс: ${b.index}.</p>
      ${b.ambiguous?`<p>Равноценные кандидаты: ${b.ties.join(', ')}.</p>`:''}<pre>${b.stages.map((s,i)=>`Этап ${i+1}: ${s.map(fmt).join(' ')}`).join('\n')}</pre>`)+chartBox('scores');
    redraw=()=>drawScores(b,'scores');
    redraw();
  });
}
function runFields() {
  return grid(select('algorithm','Декодирование',algorithms)+number('start','Начало диапазона',0,'any')+
    number('stop','Конец диапазона',.25,'any')+number('points','Точек',6)+number('trials','Сообщений на точку',1000)+
    number('blocks_per_message','Блоков в сообщении',4))+channelFields()+
    '<p>BSC, BEC и Гилберт — Эллиотт: диапазон p. AWGN: Eb/N0 в дБ. Пакетные и случайные ошибки: количество позиций.</p>';
}
function runSpec(d) {
  return {code:spec(d),algorithm:d.algorithm,channel:channel(d),start:+d.start,stop:+d.stop,
    points:+d.points,trials:+d.trials,blocks_per_message:+d.blocks_per_message,seed:+d.seed};
}
const active = r => ['queued','running'].includes(r.status);
let monitorToken=0;
function monitor(ids, render) {
  const token=++monitorToken;
  async function poll() {
    try {
      const records=await Promise.all(ids.map(id=>api('/experiments/'+id)));
      if (token!==monitorToken) return;
      render(records);
      if (records.some(active)) setTimeout(poll,700);
    } catch (e) {
      if (token===monitorToken) notify(e.message,true);
    }
  }
  return poll();
}
const fields = {
  x:'Условие',trials:'Сообщений',blocks:'Блоков',ber_before:'BER канала',erasure_rate:'Стирания',
  ber_after:'BER декодера',fer:'FER / BLER',success:'Успех сообщения',ambiguous:'Неоднозначность',
  wrong:'Неверные без ничьей',encode_us:'Кодирование, мкс',decode_us:'Декодирование, мкс',
  throughput:'Бит/с',fer_ci:'95% ДИ FER',success_ci:'95% ДИ успеха',uncoded_ber:'BER без кода',uncoded_fer:'FER без кода'
};
function exportLinks(id) {
  return ['csv','json','pdf'].map(f=>`<a class="link-button" href="/api/export/${id}?format=${f}">${f.toUpperCase()}</a>`).join('');
}
function renderRuns(records, previousLog=true) {
  const savedLog=$('log-scale')?.checked ?? previousLog;
  const snapshot=JSON.stringify(records);
  if (result.dataset.snapshot===snapshot) return;
  result.dataset.snapshot=snapshot;
  result.innerHTML=records.map(r=>{
    const settings=r.settings, p=r.parameters;
    return panel(`#${r.id} · ${families[settings.code.family]} · ${algorithms[settings.algorithm]}`,
      `<p>${models[settings.channel.model]} · ${states[r.status]} · ${Math.round(r.progress*100)}%</p>
      <progress value="${r.progress}" max="1" aria-label="Прогресс"></progress>
      ${r.error?`<p class="error-bit">${esc(r.error)}</p>`:''}
      ${p?codeMetrics(p):''}<div class="actions">${active(r)?button('Отменить','cancel-'+r.id):button('Повторить','repeat-'+r.id)}${exportLinks(r.id)}</div>
      <details><summary>Настройки</summary><pre>${esc(JSON.stringify(settings,null,2))}</pre></details>`);
  }).join('')+`<label class="panel"><input type="checkbox" id="log-scale" ${savedLog?'checked':''}>Логарифмическая шкала. Нулевые оценки доступны в таблицах.</label>
    <div class="charts">${chartBox('ber')}${chartBox('fer')}${chartBox('timing')}</div>`+
    records.filter(r=>r.results.length).map(r=>panel('Результаты #'+r.id, table(Object.values(fields),
      r.results.map(row=>Object.keys(fields).map(k=>Array.isArray(row[k])?row[k].map(fmt).join(' – '):fmt(row[k])))))).join('');
  for(const r of records) {
    if(active(r)) $('cancel-'+r.id).onclick=action(async()=>{ await api('/experiments/'+r.id+'/cancel',{}); });
    else $('repeat-'+r.id).onclick=action(async()=>{
      const next=await api('/experiments/'+r.id+'/repeat',{});
      location.href='/lab/experiments?id='+next.id;
    });
  }
  redraw=()=>{
    const log=$('log-scale').checked;
    const berKeys=['ber_before','ber_after','uncoded_ber'], ferKeys=['fer','uncoded_fer'];
    const titles={bsc:'p',bec:'p стирания',awgn:'Eb/N0, дБ',manual:'Ручные позиции',fixed:'Количество ошибок',burst:'Длина пакета',gilbert:'p в хорошем состоянии'};
    const axis=new Set(records.map(r=>titles[r.settings.channel.model]));
    const lines=keys=>records.flatMap(r=>keys.flatMap(key=>{
      if(!r.results.some(row=>row[key]!=null)) return [];
      return [{x:r.results.map(row=>row.x),y:r.results.map(row=>log&&row[key]===0?null:row[key]),
        type:'scatter',mode:'lines+markers',name:`#${r.id} · ${fields[key]}`}];
    }));
    const axes={x:{title:{text:axis.size===1?[...axis][0]:'Параметр канала'}},y:{type:log?'log':'linear'}};
    plot('ber',lines(berKeys),'Битовые ошибки',axes);
    plot('fer',lines(ferKeys),'Блоковые ошибки',axes);
    const timing=records.filter(r=>r.parameters&&r.results.length).map(r=>{
      const total=r.results.reduce((sum,row)=>sum+row.blocks,0);
      return {id:r.id,n:r.parameters.n,algorithm:r.settings.algorithm,
        time:r.results.reduce((sum,row)=>sum+row.decode_us*row.blocks,0)/total};
    });
    plot('timing',Object.keys(algorithms).flatMap(alg=>{
      const points=timing.filter(x=>x.algorithm===alg).sort((a,b)=>a.n-b.n);
      return points.length?[{x:points.map(p=>p.n),y:points.map(p=>p.time),text:points.map(p=>'#'+p.id),
        name:algorithms[alg],type:'scatter',mode:'lines+markers'}]:[];
    }),'Время декодирования',{x:{title:{text:'Длина блока'}},y:{title:{text:'мкс / блок'}}});
  };
  $('log-scale').onchange=redraw;
  redraw();
}
function experiments() {
  const node=form(controls,'Настройки Монте-Карло',matrixFields(true)+runFields(),'Запустить',async d=>{
    const r=await api('/experiments',runSpec(d));
    window.history.replaceState(null,'','?id='+r.id);
    await monitor([r.id],renderRuns);
  });
  bindCSV(node);
  const id=new URLSearchParams(location.search).get('id');
  if (id) monitor([id],renderRuns);
}
function comparison() {
  const choices=(name, options, defaults)=>grid(Object.entries(options).map(([v,label])=>
    `<label><input type="checkbox" name="${name}" value="${v}" ${defaults.includes(v)?'checked':''}>${label}</label>`).join(''));
  const node=form(controls,'Серия экспериментов',
    '<p>Выберите семейства, алгоритмы и порядки.</p>'+
    choices('families',families,['rm','hamming','extended','repetition','simplex','uncoded'])+
    choices('algorithms',algorithms,['hamming'])+textarea('orders','Порядки через пробел','8')+
    '<p>FWHT запускается только для совместимых кодов Сильвестра. Для кодов Хэмминга и передачи без кода длина фиксирована.</p>'+
    runFields(),'Сравнить',async (d,data)=>{
    const chosen=data.getAll('families'), algs=data.getAll('algorithms');
    const orders=[...new Set(d.orders.trim().split(/\s+/).filter(Boolean).map(Number))];
    if (!orders.length || orders.some(x=>!Number.isInteger(x)||x<1||x>256)) throw new Error('Введите порядки от 1 до 256');
    const runs=chosen.flatMap(family=>algs.flatMap(algorithm=>{
      if (algorithm==='fwht'&&!['rm','simplex','rows','biorthogonal'].includes(family)) return [];
      const sizes=['hamming','extended','uncoded'].includes(family)?orders.slice(0,1):orders;
      return sizes.map(order=>({...runSpec(d),code:{family,order,method:'sylvester'},algorithm}));
    }));
    if (runs.length<2||runs.length>12) throw new Error('Нужно от 2 до 12 совместимых серий');
    const records=await api('/compare',{runs});
    await monitor(records.map(r=>r.id),renderRuns);
  });
  node.querySelector('[name=algorithm]').closest('label').hidden=true;
}
function historyPage() {
  const node=form(controls,'Фильтры',grid(select('status','Статус',{'':'Все',...states})+
    select('family','Семейство',{'':'Все',...families})),'Обновить',load);
  const list=document.createElement('div');
  controls.append(list);
  async function load(d=Object.fromEntries(new FormData(node))) {
    const records=await api('/experiments?'+new URLSearchParams(d));
    list.innerHTML=panel('Сохранённые эксперименты',records.length?
      `<div class="scroll"><table><thead><tr><th>Выбор</th><th>ID</th><th>Код</th><th>Статус</th><th>Дата и время (МСК)</th><th>Действия</th></tr></thead><tbody>${records.map(r=>
      `<tr><td><input aria-label="Выбрать эксперимент ${r.id}" type="checkbox" value="${r.id}"></td>
      <td><a href="/lab/experiments?id=${r.id}">#${r.id}</a></td><td>${families[r.settings.code.family]}</td>
      <td>${states[r.status]}</td><td>${esc(new Date(r.created+'Z').toLocaleString('ru-RU',{timeZone:'Europe/Moscow'}))}</td>
      <td><div class="actions">${exportLinks(r.id)}${active(r)?'':button('Удалить','delete-'+r.id)}</div></td></tr>`).join('')}</tbody></table></div>${button('Сравнить выбранные','history-compare')}`:'<p>Записей нет.</p>');
    for (const r of records.filter(r=>!active(r))) $('delete-'+r.id).onclick=action(async()=>{
      if (!confirm('Удалить эксперимент #'+r.id+'?')) return;
      await api('/experiments/'+r.id,undefined,'DELETE');
      monitorToken++;
      result.replaceChildren();
      delete result.dataset.snapshot;
      redraw=()=>{};
      await load();
    });
    if ($('history-compare')) $('history-compare').onclick=action(async()=>{
      const ids=[...list.querySelectorAll('input:checked')].map(e=>+e.value);
      if (ids.length<2||ids.length>12) throw new Error('Выберите от 2 до 12 экспериментов');
      if(new Set(records.filter(r=>ids.includes(r.id)).map(r=>r.settings.channel.model)).size>1) throw new Error('Выберите эксперименты с одинаковой моделью канала');
      await monitor(ids,renderRuns);
    });
  }
  action(()=>load())();
}
const pages={dashboard,matrices,codes,pipeline,experiments,compare:comparison,history:historyPage};
pages[page]?.();
