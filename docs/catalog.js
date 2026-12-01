const categoryNames = ['Все направления','Графический дизайн','UI/UX','Веб-дизайн','Продуктовый дизайн','Моушен','Коммуникационный дизайн','Дизайн'];
const catalog = document.querySelector('#catalog');
const filterForm = document.querySelector('#filters');
const get = id => document.getElementById(id);
const sources = ['hh.ru','Хабр Карьера','Design Hunters','DESIGN Careers',
    'Вакансии для Дизайнеров','Вакансии дизайнерам · jun_hi','Designer.ru · Telegram'];
let vacancies = [];
let catalogLoaded = false;
let limit = 30;

function node(tag, value, cls) {
    const element = document.createElement(tag);
    if (value) element.textContent = value;
    if (cls) element.className = cls;
    return element;
}

function money(salary) {
    if (!salary) return 'Зарплата не указана';
    const number = value => new Intl.NumberFormat('ru').format(value);
    const value = salary.from && salary.to ? number(salary.from)+'–'+number(salary.to)
        : salary.from ? 'от '+number(salary.from) : 'до '+number(salary.to);
    return value+' '+(salary.currency === 'RUR' ? '₽' : salary.currency);
}

function renderCatalog() {
    const {q, experience, remote, paid, currency, category, source} = Object.fromEntries(new FormData(filterForm));
    const input = q.toLocaleLowerCase('ru').trim();
    const active = [experience, remote, paid, currency, category, source].filter(Boolean).length;
    get('activeFilters').textContent = active ? ' · '+active : '';
    if (!catalogLoaded) return;
    const groups = vacancies.filter(job => (!source || job.source === source) && (!category || job.category === category));
    const unique = [...new Map(groups.map(job => [job.link, job])).values()];
    const filtered = unique.filter(job =>
        (!input || input.split(/\s+/).every(word => [job.title, job.company, job.location].join(' ').toLocaleLowerCase('ru').includes(word))) &&
        (!experience || job.experience?.id === experience) &&
        (!paid || job.salary) && (!currency || job.salary?.currency === currency) &&
        (!remote || job.schedule?.id === 'remote' || job.format?.some?.(f => f.id === 'REMOTE')));
    filtered.sort((a,b) => Date.parse(b.published)-Date.parse(a.published));
    get('resultsCount').textContent = String(filtered.length);
    get('cards').replaceChildren();
    for (const job of filtered.slice(0,limit)) {
        const card = node('article',null,'vacancy');
        const company = node('div',null,'employer');
        company.append(node('span',(job.company || '•').slice(0,1).toUpperCase(),'avatar'),node('span',job.company || job.source));
        const title = node('h2',job.title);
        const remoteLabel = job.format?.map?.(f=>f.name).join(' / ') || job.schedule?.name;
        const meta = node('div',null,'chips');
        for (const value of [job.location,remoteLabel,job.experience?.name,job.employment?.name].filter(Boolean)) meta.append(node('span',value));
        const source = node('div',null,'job-actions');
        const details = node('a',job.source+' ↗');
        details.href = job.link;details.target='_blank';details.rel='noopener noreferrer';
        source.append(node('small',new Date(job.published).toLocaleDateString('ru',{month:'short',day:'numeric'})),details);
        card.append(company,title,node('div',money(job.salary),'salary'),meta,source);
        get('cards').append(card);
    }
    if (!filtered.length) get('cards').append(node('p',vacancies.length ? 'По этим фильтрам вакансий нет.' : 'Лента пока пуста. Проверь обновление позже.','empty'));
    get('more').hidden=filtered.length<=limit;
}

function addOptions(select, values) {
    for (const value of values) {
        const option = node('option',value);
        option.value = value;
        select.append(option);
    }
}

async function loadCatalog() {
    get('catalogStatus').textContent='Загружаем свежие вакансии…';
    try {
        const response=await fetch('https://raw.githubusercontent.com/qwekurasa/qwekurasajob/catalog-data/feed.json',{cache:'no-store'});
        if(!response.ok) throw Error('Каталог обновляется');
        const feed=await response.json();
        vacancies=Object.values(feed.groups).flat();
        catalogLoaded=true;
        const updated=feed.updated ? new Date(feed.updated).toLocaleString('ru',{dateStyle:'short',timeStyle:'short',timeZone:'Europe/Moscow'}) : '';
        get('catalogStatus').textContent=(updated ? 'Обновлено '+updated : 'Обновление ожидается') +
            (feed.errors.length ? ' · недоступно источников или запросов: '+feed.errors.length : '');
        renderCatalog();
    } catch (error) {
        get('catalogStatus').textContent='Лента временно недоступна.';
        get('cards').replaceChildren(node('p','Нажми «Обновить», чтобы попробовать снова.','empty'));
    }
}

if (catalog && !local) {
    catalog.hidden=false;
    addOptions(get('categories'),categoryNames.slice(1));
    addOptions(get('sourceFilter'),sources);
    filterForm.oninput=()=>{limit=30;renderCatalog()};
    get('catalogQuery').oninput=filterForm.oninput;
    get('resetFilters').onclick=()=>{
        filterForm.reset();
        limit=30;
        renderCatalog();
    };
    filterForm.onsubmit=event=>event.preventDefault();
    get('more').onclick=()=>{limit+=30;renderCatalog()};
    get('refreshCatalog').onclick=loadCatalog;
    get('account').onclick=()=>{
        get('cloud').hidden=!get('cloud').hidden;
        get('account').setAttribute('aria-expanded',String(!get('cloud').hidden));
        if(!get('cloud').hidden)get('cloud').scrollIntoView({behavior:'smooth'});
    };
    loadCatalog();
}
