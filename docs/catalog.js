const categoryNames = ['Все направления','Графический дизайн','UI/UX','Веб-дизайн','Продуктовый дизайн','Моушен','Коммуникационный дизайн','Дизайн','Стажировки'];
const catalog = document.querySelector('#catalog');
const filterForm = document.querySelector('#filters');
const get = id => document.getElementById(id);
const sources = ['hh.ru','Хабр Карьера','Design Hunters','DESIGN Careers',
    'Вакансии для Дизайнеров','Вакансии дизайнерам · jun_hi','Designer.ru · Telegram', 'Dprofile. Работа', 'Job for Designers', 'Многовакансий', 'Джун Дизайнер', 'Поступашки · Telegram', 'Поступашки · сайт'];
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
    const {q, experience, workFormat, employment, days, paid, currency, category, source} = Object.fromEntries(new FormData(filterForm));
    const input = q.toLocaleLowerCase('ru').trim();
    get('internshipsOnly').setAttribute('aria-pressed',String(employment==='probation'));
    const active = [experience, workFormat, employment, days, paid, currency, category, source].filter(Boolean).length;
    get('activeFilters').textContent = active ? ' · '+active : '';
    if (!catalogLoaded) return;
    const groups = vacancies.filter(job => (!source || job.source === source) && (!category || job.category === category));
    const unique = [...new Map(groups.map(job => [job.link, job])).values()];
    const filtered = unique.filter(job =>
        (!input || input.split(/\s+/).every(word => [job.title, job.company, job.location].join(' ').toLocaleLowerCase('ru').includes(word))) &&
        (!experience || job.experience?.id === experience) &&
        (!paid || job.salary) && (!currency || job.salary?.currency === currency) &&
        (!employment || job.employment?.id === employment) &&
        (!days || Date.parse(job.published) >= Date.now() - Number(days) * 86400000) &&
        (!workFormat || formats(job).includes(workFormat)));
    filtered.sort((a,b) => (Date.parse(b.published)||0)-(Date.parse(a.published)||0));
    get('resultsCount').textContent = String(filtered.length);
    get('cards').replaceChildren();
    for (const job of filtered.slice(0,limit)) {
        const card = node('article',null,'vacancy');
        const company = node('div',null,'employer');
        company.append(node('span',(job.company || '•').slice(0,1).toUpperCase(),'avatar'),node('span',job.company || job.source));
        const title = node('h2');
        const open = node('button',job.title,'vacancy-open');
        open.type = 'button';
        open.onclick = () => showJob(job);
        title.append(open);
        const remoteLabel = formatLabel(job);
        const meta = node('div',null,'chips');
        for (const value of [job.location,remoteLabel,job.experience?.name,job.employment?.name].filter(Boolean)) meta.append(node('span',value));
        const source = node('div',null,'job-actions');
        const details = node('small',job.source);
        source.append(node('small',job.published ? new Date(job.published).toLocaleDateString('ru',{month:'short',day:'numeric'}) : 'Справочник'),details);
        card.append(company,title,node('div',money(job.salary),'salary'),meta,source);
        get('cards').append(card);
    }
    if (!filtered.length) get('cards').append(node('p',vacancies.length ? 'По этим фильтрам вакансий нет.' : 'Лента пока пуста. Проверь обновление позже.','empty'));
    get('more').hidden=filtered.length<=limit;
}

function formatLabel(job) {
    return job.format?.map?.(format => format.name).join(' / ') || job.schedule?.name;
}

function formats(job) {
    const values = (Array.isArray(job.format) ? job.format : []).map(format => format.id.toLowerCase());
    if (job.schedule?.id === 'remote') values.push('remote');
    if (values.includes('on_site')) values.push('office');
    return values;
}

function showJob(job) {
    const panel = get('jobDetail');
    const title = node('h2',job.title);
    title.id = 'jobTitle';
    const meta = [job.company,job.source,job.location,formatLabel(job),job.experience?.name,job.employment?.name]
        .filter(Boolean).join(' · ');
    const apply = node('a',job.kind==='directory' ? 'Открыть каталог ↗' : 'Откликнуться ↗','apply-link');
    const url = new URL(job.link);
    if (url.protocol !== 'https:' || !['hh.ru','career.habr.com','t.me','old.postypashki.ru'].includes(url.hostname)) return;
    apply.href = url.href;
    apply.target = '_blank';
    apply.rel = 'noopener noreferrer';
    panel.replaceChildren(node('p',meta,'employer'), title, node('p',money(job.salary),'salary'),
        node('p',job.description || 'Условия и контакты для отклика доступны в оригинале вакансии.','job-description'),
        apply);
    get('vacancyDialog').showModal();
}

function selectView(settings) {
    catalog.hidden = settings;
    get('settingsView').hidden = !settings;
    get('cloud').hidden = !settings;
    get('browse').setAttribute('aria-current',settings ? 'false' : 'page');
    get('account').setAttribute('aria-current',settings ? 'page' : 'false');
    window.scrollTo(0,0);
    if (settings) useSavedLogin();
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
    get('internshipsOnly').onclick=()=>{
        const select = filterForm.elements.employment;
        select.value = select.value === 'probation' ? '' : 'probation';
        limit = 30;
        renderCatalog();
    };
    filterForm.onsubmit=event=>event.preventDefault();
    get('more').onclick=()=>{limit+=30;renderCatalog()};
    get('refreshCatalog').onclick=loadCatalog;
    get('account').onclick=()=>selectView(true);
    get('browse').onclick=()=>selectView(false);
    loadCatalog();
}
