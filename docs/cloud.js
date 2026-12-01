// The saved key is browser-local. All authenticated requests use a fixed GitHub origin.
const repoPath = 'qwekurasa/forma-agent-private';
const apiRoot = 'https://api.github.com/repos/' + repoPath;
const savedKey = 'forma.github-access';
let credential = '', config = null, version = '', working = false;
let triedSavedLogin = false;

async function github(path, method='GET', payload) {
    const headers = {Authorization: 'Bearer '+credential, Accept: 'application/vnd.github+json'};
    if (payload !== undefined) headers['Content-Type'] = 'application/json';
    let response;
    try {
        response = await fetch(apiRoot + path, {
            method, credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error',
            headers, signal: AbortSignal.timeout(15000),
            body: payload === undefined ? undefined : JSON.stringify(payload)
        });
    } catch (error) {
        const message = error.name === 'TimeoutError'
            ? 'GitHub не ответил за 15 секунд. Попробуй войти ещё раз.'
            : 'Браузер не смог связаться с api.github.com. Открой проверку связи под кнопкой входа и повтори вход, если она загрузится.';
        throw new Error(message);
    }
    if (!response.ok) {
        const error = new Error(response.status===409 ? 'Настройки изменились в другой вкладке. Открой кабинет снова.' :
            'GitHub вернул '+response.status+'. Проверь срок ключа и права на закрытый репозиторий.');
        error.status=response.status;
        throw error;
    }
    const raw = await response.text();
    return raw ? JSON.parse(raw) : null;
}
async function readFile(file, branch='main') {
    const result = await github('/contents/'+file+'?ref='+branch);
    const bytes=Uint8Array.from(atob(result.content.replace(/\s/g,'')), c=>c.charCodeAt(0));
    return {sha:result.sha, value:JSON.parse(new TextDecoder().decode(bytes))};
}
async function saveCloud(changes) {
    if(!config)throw Error('Сначала войди в кабинет');
    const next={...config,...changes};
    const bytes=new TextEncoder().encode(JSON.stringify(next,null,2));
    const content=btoa(Array.from(bytes,c=>String.fromCharCode(c)).join(''));
    const res=await github('/contents/config.json','PUT',{message:'Update agent settings',content,sha:version,branch:'main'});
    config=next;version=res.content.sha;renderStatus();
}
function renderStatus(){
    $('runState').textContent=config.running?'● Поиск включён':'○ На паузе';
    $('launch').textContent=config.running?'Остановить поиск':'Запустить поиск';
    $('autoSend').disabled=config.running;
}
async function readActivity(){
    let activity;
    try{activity=(await readFile('activity.json','agent-state')).value}
    catch(e){if(e.status!==404)throw e;activity={updated:0,jobs:[],logs:{}}}
    $('lastRun').textContent=activity.updated?'Последняя проверка · '+new Date(activity.updated*1000).toLocaleString('ru'):'Проверок пока нет';
    $('sourceLog').textContent=Object.entries(activity.logs).map(([k,v])=>k+' · '+v).join('\n');
    const feed=$('feed');feed.replaceChildren();
    if(!activity.jobs.length)feed.textContent='Подходящие вакансии появятся здесь после проверки.';
    for(const job of activity.jobs){
        const detail=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('pre');
        summary.textContent=[job.status,job.title,job.company,job.source].filter(Boolean).join(' · ');
        text.textContent=job.letter;detail.append(summary,text);
        if(/^https:\/\//.test(job.link)){
            const link=document.createElement('a');link.href=job.link;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Открыть вакансию ↗';detail.append(link)
        }
        feed.append(detail);
    }
}
async function login(value = $('access').value.trim()){
    if (!value) throw new Error('Введи ключ GitHub.');
    if (!/^github_pat_[A-Za-z0-9_]+$/.test(value)) {
        throw new Error('Нужен fine-grained ключ GitHub. Он начинается с github_pat_.');
    }
    credential = value;
    const repo=await github('');
    if(!repo.private||repo.permissions?.push===false)throw Error('Нужен доступ владельца к закрытому хранилищу.');
    const saved=await readFile('config.json');version=saved.sha;config=saved.value;
    $('access').value='';
    try {
        localStorage.setItem(savedKey, value);
    } catch {
        $('cloudMessage').textContent = 'Браузер запретил сохранить ключ. Вход действует до закрытия страницы.';
    }
    rows=config.profiles;show(rows[0]);$('cv').value=config.resume;$('requiredWords').value=config.include;$('blocked').value=config.exclude;
    $('autoSend').checked=config.auto;$('gate').hidden=true;$('workspace').hidden=false;$('editArea').hidden=false;
    renderStatus();
    await readActivity();
} 
async function useSavedLogin(){
    if (triedSavedLogin || config || working) return;
    triedSavedLogin = true;
    let value;
    try { value = localStorage.getItem(savedKey); } catch { return; }
    if (!value) return;
    working = true;
    $('enter').disabled = true;
    $('cloudMessage').textContent = 'Открываем кабинет…';
    try {
        await login(value);
        if ($('cloudMessage').textContent === 'Открываем кабинет…') $('cloudMessage').textContent = '';
    } catch (error) {
        $('cloudMessage').textContent = error.message;
        if (!config && error.status === 401) localStorage.removeItem(savedKey);
    } finally {
        working = false;
        $('enter').disabled = false;
        if (!config) credential = '';
    }
}

function forgetKey(){
    if (working) return;
    try { localStorage.removeItem(savedKey); } catch {}
    location.reload();
}
async function toggleRun(){
    if(config.running){
        await saveCloud({running:false,auto:false});$('autoSend').checked=false;
        await github('/actions/workflows/agent.yml/disable','PUT');
    }else{
        await github('/actions/workflows/agent.yml/enable','PUT');
        await saveCloud({running:true,auto:$('autoSend').checked,since:Math.floor(Date.now()/1000)});
        await github('/actions/workflows/agent.yml/dispatches','POST',{ref:'main'});
    }
}
function bind(id,action){
    $(id).onclick=async()=>{if(working)return;working=true;$(id).disabled=true;
        try{$('cloudMessage').textContent='';await action();}catch(e){$('cloudMessage').textContent=e.message}
        finally{working=false;$(id).disabled=false;if(id==='enter'&&!config)credential=''}
    }
}
function startCloud(){
    bind('enter',login);bind('launch',toggleRun);bind('reloadFeed',readActivity);
    bind('saveProfile',()=>saveCloud({resume:$('cv').value,include:$('requiredWords').value,exclude:$('blocked').value}));
    $('exit').onclick=forgetKey;
    $('forgetKey').onclick=forgetKey;
    window.addEventListener('storage',event=>{
        if(event.key === savedKey && event.newValue === null) location.reload();
    });
    setInterval(()=>{if(config&&!document.hidden)readActivity().catch(e=>{$('cloudMessage').textContent=e.message})},60000);
}
