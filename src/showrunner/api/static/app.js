// AI Drama Studio — vanilla JS SPA, hash-routed, Tailwind-styled per the
// "Cinematic Noir" design system (stitch_ai_drama_studio export). No build step.
(() => {
  const content = document.getElementById('content');
  const breadcrumb = document.getElementById('breadcrumb');
  const modeBadge = document.getElementById('modeBadge');
  const globalSpend = document.getElementById('globalSpend');
  const globalSpendVal = document.getElementById('globalSpendVal');

  const API = {
    config: () => j('/api/config'),
    listSeries: () => j('/api/series'),
    getSeries: (sid) => j(`/api/series/${sid}`),
    createSeries: (body) => j('/api/series', { method: 'POST', body: JSON.stringify(body) }),
    generateEpisode: (sid, eid) => j(`/api/series/${sid}/episodes/${eid}/generate`, { method: 'POST' }),
    approveEpisode: (sid, eid, approved) => j(`/api/series/${sid}/episodes/${eid}/approve`, {
      method: 'POST', body: JSON.stringify({ approved }),
    }),
    genres: () => j('/trends/genres'),
    trends: (genre) => j(`/trends/${encodeURIComponent(genre)}`),
  };

  async function j(url, opts = {}) {
    const res = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts });
    if (!res.ok) {
      const text = await res.text().catch(() => res.statusText);
      throw new Error(`${res.status}: ${text}`);
    }
    return res.json();
  }

  function mediaUrl(path) {
    if (!path) return '';
    const rel = path.replace(/^.*?out\//, '');
    return `/api/media?path=${encodeURIComponent(rel)}`;
  }

  function esc(s) {
    return (s ?? '').toString().replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function toast(msg, isError = false) {
    const box = document.querySelector('.toast-container');
    const el = document.createElement('div');
    el.className = `glass-panel rounded-lg px-4 py-3 text-body-sm shadow-2xl border ${
      isError ? 'border-error/40 text-error' : 'border-white/10 text-on-surface'
    }`;
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 4500);
  }

  // ---------------------------------------------------------------------
  // Status → chip styling (icon, label, tailwind classes)
  // ---------------------------------------------------------------------
  const STATUS = {
    planned: { label: 'Planned', icon: 'edit_document', cls: 'bg-surface-variant text-on-surface-variant border border-white/10' },
    generating: { label: 'Generating…', icon: 'sync', cls: 'bg-secondary-container/20 text-secondary border border-secondary-container/50 animate-pulse' },
    awaiting_approval: { label: 'Needs Approval', icon: 'visibility', cls: 'bg-primary/10 text-primary border border-primary/20' },
    done: { label: 'Ready', icon: 'check_circle', cls: 'bg-primary/10 text-primary border border-primary/20' },
    halted: { label: 'Halted', icon: 'error', cls: 'bg-error-container/30 text-error border border-error/30' },
  };
  const statusChip = (status) => {
    const s = STATUS[status] || STATUS.planned;
    return `<span class="${s.cls} px-2 py-0.5 rounded text-[10px] font-label-caps tracking-widest flex items-center gap-1 shrink-0">
      <span class="material-symbols-outlined text-[12px]">${s.icon}</span> ${s.label}
    </span>`;
  };

  // ---------------------------------------------------------------------
  // Router
  // ---------------------------------------------------------------------
  const routes = [];
  function route(pattern, handler) { routes.push({ pattern, handler }); }
  function matchRoute(hash) {
    for (const r of routes) {
      const m = hash.match(r.pattern);
      if (m) return { handler: r.handler, params: m.groups || {} };
    }
    return null;
  }

  async function render() {
    const hash = location.hash.replace(/^#/, '') || '/';
    const matched = matchRoute(hash);
    if (!matched) { content.innerHTML = emptyState('Not found', 'This screen does not exist.'); return; }
    try {
      await matched.handler(matched.params);
    } catch (e) {
      content.innerHTML = `<div class="content-inner p-margin-mobile md:p-margin-desktop"><div class="bg-error-container/10 border border-error/30 text-error rounded-xl p-6">Error: ${esc(e.message)}</div></div>`;
      toast(e.message, true);
    }
  }
  window.addEventListener('hashchange', render);
  document.querySelectorAll('.rail-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const view = btn.dataset.view;
      location.hash = view === 'dashboard' ? '/' : `/${view}`;
    });
  });
  function setActiveRail(view) {
    document.querySelectorAll('.rail-btn').forEach((b) => {
      const active = b.dataset.view === view;
      b.classList.toggle('text-primary', active);
      b.classList.toggle('opacity-60', !active);
      b.classList.toggle('border-r-2', active);
      b.classList.toggle('border-primary', active);
      b.classList.toggle('bg-surface-container-high', active);
    });
  }
  function setBreadcrumb(parts) {
    // parts: [{label, href?}]
    breadcrumb.innerHTML = parts.map((p, i) => {
      const sep = i > 0 ? '<span class="material-symbols-outlined text-[14px] mx-1">chevron_right</span>' : '';
      const text = p.href
        ? `<a href="${p.href}" class="hover:text-primary transition-colors truncate">${esc(p.label)}</a>`
        : `<span class="text-on-surface font-bold truncate">${esc(p.label)}</span>`;
      return sep + text;
    }).join('');
  }

  function emptyState(title, body, icon = 'movie_edit') {
    return `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
      <div class="w-full min-h-[500px] flex flex-col items-center justify-center rounded-2xl border border-white/5 film-grain relative overflow-hidden bg-surface-container-lowest">
        <div class="absolute inset-0 bg-gradient-to-b from-transparent to-black/80 pointer-events-none"></div>
        <div class="relative z-10 flex flex-col items-center text-center max-w-md p-6">
          <div class="w-24 h-24 mb-6 rounded-full bg-surface-container flex items-center justify-center border border-white/10 opacity-80">
            <span class="material-symbols-outlined text-[48px] text-on-surface-variant">${icon}</span>
          </div>
          <h2 class="font-display-md text-display-md text-on-surface mb-4">${esc(title)}</h2>
          <p class="font-body-lg text-body-lg text-on-surface-variant mb-8">${esc(body)}</p>
        </div>
      </div>
    </div>`;
  }

  function loading(msg) {
    return `<div class="content-inner max-w-[1440px] mx-auto p-margin-desktop flex items-center justify-center gap-3 text-on-surface-variant py-24">
      <span class="material-symbols-outlined animate-spin">progress_activity</span> ${esc(msg)}
    </div>`;
  }

  // ---------------------------------------------------------------------
  // View: Dashboard — dashboard_my_series pattern
  // ---------------------------------------------------------------------
  route(/^\/$/, async () => {
    setActiveRail('dashboard');
    setBreadcrumb([{ label: 'Dashboard' }]);
    content.innerHTML = loading('Loading series…');

    const { series } = await API.listSeries();

    if (!series.length) {
      content.innerHTML = emptyState(
        'Turn a story into a series',
        'Paste a novel excerpt or a one-line idea — Drama Studio plans a multi-episode short-drama series with a constant AI cast.'
      ) + `<div class="content-inner max-w-[1440px] mx-auto px-margin-mobile md:px-margin-desktop -mt-16 flex justify-center relative z-10">
        <button id="emptyNewBtn" class="bg-primary text-on-primary font-bold px-8 py-4 rounded-full font-label-caps text-[14px] uppercase tracking-wider hover:bg-primary-container transition-colors shadow-[0_0_30px_rgba(255,201,129,0.3)]">Create First Series</button>
      </div>`;
      document.getElementById('emptyNewBtn').onclick = () => (location.hash = '/new');
      return;
    }

    const cards = series.map((s) => {
      const posters = fannedPosters(s);
      const doneCount = s.episodes.filter((e) => e.status === 'done').length;
      return `
      <div class="bg-surface rounded-xl p-4 cinematic-rim-light flex flex-col gap-4 border border-white/5 card-hover group cursor-pointer relative overflow-hidden" data-sid="${s.id}">
        <div class="absolute -top-20 -right-20 w-40 h-40 bg-secondary/10 rounded-full blur-[50px] pointer-events-none"></div>
        <div class="relative w-full aspect-[3/4] mb-4 flex items-center justify-center">${posters}</div>
        <div class="flex flex-col gap-2 relative z-10">
          <div class="flex justify-between items-start">
            <h2 class="font-display-md-mobile text-display-md-mobile text-on-surface line-clamp-1 group-hover:text-primary transition-colors">${esc(s.title)}</h2>
          </div>
          <div class="flex flex-wrap gap-2 items-center">
            <span class="bg-surface-container-highest px-2 py-1 rounded text-on-surface-variant font-label-caps text-[10px] tracking-wider uppercase border border-white/5">${esc(s.genre || 'drama')}</span>
            <span class="text-on-surface-variant font-body-sm text-[12px]">• ${s.episodes.length} Episodes</span>
          </div>
          <div class="mt-2 flex justify-between items-center border-t border-white/5 pt-3">
            <span class="text-outline-variant font-body-sm text-[11px]">${doneCount}/${s.episodes.length} ready</span>
            <div class="bg-[#1C1C25] text-primary px-2 py-0.5 rounded flex items-center gap-1 border border-primary/20">
              <span class="font-tabular-nums text-[11px] tracking-wider">$${totalSpend(s).toFixed(2)}</span>
            </div>
          </div>
        </div>
      </div>`;
    }).join('');

    content.innerHTML = `
      <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
        <div class="flex justify-between items-end mb-8">
          <div>
            <h1 class="font-display-md md:font-display-lg text-display-md md:text-display-lg text-on-surface mb-2">My Series</h1>
            <p class="font-body-sm text-body-sm text-on-surface-variant">Manage and produce your ongoing narrative projects.</p>
          </div>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
          <button id="newCard" class="group flex flex-col items-center justify-center aspect-[3/4] bg-surface-container hover:bg-surface-container-high transition-colors rounded-xl cinematic-rim-light film-grain overflow-hidden border border-white/5 border-dashed relative">
            <div class="absolute inset-0 bg-gradient-to-t from-black/60 to-transparent"></div>
            <div class="relative z-10 flex flex-col items-center gap-4">
              <div class="w-16 h-16 rounded-full bg-surface-container-low flex items-center justify-center border border-white/10 group-hover:scale-110 transition-transform group-hover:border-primary/50 shadow-[0_0_20px_rgba(255,201,129,0.1)]">
                <span class="material-symbols-outlined text-[32px] text-primary">add</span>
              </div>
              <span class="font-display-md-mobile text-display-md-mobile text-on-surface">New Series</span>
            </div>
          </button>
          ${cards}
        </div>
      </div>`;

    document.getElementById('newCard').onclick = () => (location.hash = '/new');
    content.querySelectorAll('[data-sid]').forEach((el) => {
      el.addEventListener('click', () => (location.hash = `/series/${el.dataset.sid}`));
    });
  });

  function totalSpend(s) {
    return s.episodes.reduce((sum, e) => sum + (e.spent_usd || 0), 0);
  }

  function fannedPosters(s) {
    const imgs = s.episodes
      .filter((e) => e.keyframes && e.keyframes.length)
      .flatMap((e) => e.keyframes.filter((k) => k.keyframe).map((k) => k.keyframe));
    const [a, b, c] = [imgs[2], imgs[1], imgs[0]];
    const tile = (src, cls, epLabel) => `
      <div class="absolute ${cls} bg-surface-container-high rounded-lg overflow-hidden border border-white/10 fanned-transition shadow-lg">
        ${src ? `<img class="w-full h-full object-cover" src="${mediaUrl(src)}" />` : `<div class="w-full h-full flex items-center justify-center"><span class="material-symbols-outlined text-surface-variant text-3xl">theaters</span></div>`}
        ${epLabel ? `<div class="absolute inset-0 bg-black/40"></div>` : ''}
      </div>`;
    return (
      tile(a, 'w-[65%] aspect-[9/16] fanned-stack-1', false) +
      tile(b, 'w-[65%] aspect-[9/16] fanned-stack-2', false) +
      `<div class="absolute w-[75%] aspect-[9/16] bg-surface-container-low rounded-lg overflow-hidden border border-white/20 fanned-stack-3 fanned-transition z-10 shadow-xl">
        ${c ? `<img class="w-full h-full object-cover" src="${mediaUrl(c)}" />` : `<div class="w-full h-full flex items-center justify-center"><span class="material-symbols-outlined text-surface-variant text-4xl">theaters</span></div>`}
        <div class="absolute bottom-0 left-0 right-0 h-1/2 bg-gradient-to-t from-black via-black/80 to-transparent"></div>
      </div>`
    );
  }

  // ---------------------------------------------------------------------
  // View: New Series — new_series_create pattern
  // ---------------------------------------------------------------------
  route(/^\/new$/, async () => {
    setActiveRail('new');
    setBreadcrumb([{ label: 'Dashboard', href: '#/' }, { label: 'New Series' }]);
    content.innerHTML = `
    <div class="content-inner max-w-[1200px] mx-auto p-margin-mobile md:p-margin-desktop">
      <div class="flex flex-col lg:flex-row gap-6 md:gap-8">
        <div class="flex-1 flex flex-col gap-6 w-full max-w-[720px] mx-auto lg:mx-0">
          <div class="mb-2">
            <h1 class="font-display-md text-display-md text-on-surface mb-2">New Series</h1>
            <p class="font-body-lg text-body-lg text-on-surface-variant">Define the core concept to generate a pilot outline.</p>
          </div>
          <div class="surface-noir rounded-xl border border-white/5 p-6 flex flex-col gap-6">
            <div class="flex p-1 bg-[#0B0B0F] rounded-lg w-full max-w-md mx-auto" id="kindToggle">
              <button data-kind="idea" class="kind-btn flex-1 py-2 px-4 rounded-md bg-[#15151C] border border-white/10 text-on-surface font-label-caps text-label-caps transition-all text-center">Idea</button>
              <button data-kind="novel" class="kind-btn flex-1 py-2 px-4 rounded-md text-on-surface-variant hover:text-on-surface font-label-caps text-label-caps transition-all text-center">Paste Novel</button>
              <button data-kind="trends" class="kind-btn flex-1 py-2 px-4 rounded-md text-on-surface-variant hover:text-on-surface font-label-caps text-label-caps transition-all text-center flex items-center justify-center gap-1">
                <span class="material-symbols-outlined text-[16px]">trending_up</span> Trends
              </button>
            </div>
            <div class="flex flex-col gap-2">
              <label class="font-label-caps text-label-caps text-on-surface-variant ml-1">Core Concept</label>
              <textarea id="sourceInput" class="w-full bg-[#0B0B0F] border border-white/10 rounded-lg p-4 text-on-surface font-body-sm focus:ring-1 focus:ring-primary focus:border-primary transition-all resize-none placeholder-on-surface-variant/50" rows="6" placeholder="e.g. A disowned heir returns to reclaim the family empire that erased her."></textarea>
              <div class="text-right text-[11px] text-on-surface-variant"><span id="charCount">0</span> characters</div>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div class="bg-[#0B0B0F] border border-white/5 rounded-lg p-4 flex items-center justify-between">
                <div class="flex flex-col">
                  <span class="font-label-caps text-label-caps text-on-surface-variant">Episodes</span>
                  <span class="font-title-lg text-title-lg text-on-surface tabular-nums" id="stepVal">3</span>
                </div>
                <div class="flex gap-1 bg-[#15151C] rounded-lg p-1 border border-white/10">
                  <button id="stepDown" class="p-1 text-on-surface-variant hover:text-on-surface"><span class="material-symbols-outlined">remove</span></button>
                  <button id="stepUp" class="p-1 text-on-surface-variant hover:text-on-surface"><span class="material-symbols-outlined">add</span></button>
                </div>
              </div>
              <div class="bg-[#0B0B0F] border border-white/5 rounded-lg p-4 flex flex-col justify-center">
                <span class="font-label-caps text-label-caps text-on-surface-variant mb-1">Mode</span>
                <div class="flex items-center justify-between">
                  <span id="modeHint" class="font-body-lg text-body-lg text-on-surface">…</span>
                </div>
              </div>
            </div>
          </div>
          <div class="mt-4 flex justify-end">
            <button id="planBtn" class="w-full sm:w-auto px-8 py-4 bg-primary text-on-primary font-title-lg text-title-lg rounded-xl hover:bg-primary-fixed hover:-translate-y-0.5 active:translate-y-0 transition-all flex items-center justify-center gap-2 violet-glow shadow-lg">
              <span class="material-symbols-outlined">auto_awesome</span>
              Plan Series
            </button>
          </div>
        </div>
        <div class="flex-1 w-full lg:w-[400px] shrink-0 mt-8 lg:mt-0">
          <div class="sticky top-8 flex flex-col gap-4">
            <div class="flex items-center gap-2 px-2">
              <span class="material-symbols-outlined text-primary text-[20px]">visibility</span>
              <h2 class="font-label-caps text-label-caps text-on-surface-variant tracking-widest uppercase">Output Preview</h2>
            </div>
            <div class="elevated-card rounded-xl p-6 relative overflow-hidden group border border-white/10">
              <div class="absolute -top-24 -right-24 w-48 h-48 bg-primary-container/5 rounded-full blur-3xl group-hover:bg-primary-container/10 transition-colors pointer-events-none"></div>
              <div class="flex flex-col gap-8 relative z-10" id="previewPanel">
                <div>
                  <h3 class="font-label-caps text-label-caps text-on-surface mb-4 flex items-center justify-between">
                    Generated Cast <span class="text-[10px] text-on-surface-variant/50 bg-white/5 px-2 py-0.5 rounded-sm">AI PROPOSED</span>
                  </h3>
                  <div class="flex gap-3 overflow-x-auto pb-2 -mx-2 px-2 snap-x">
                    ${[1, 2].map(() => `
                    <div class="w-[80px] shrink-0 snap-start">
                      <div class="aspect-[9/16] bg-[#0B0B0F] border border-white/5 rounded-lg overflow-hidden relative mb-2 flex items-center justify-center">
                        <span class="material-symbols-outlined text-surface-variant text-4xl">person</span>
                      </div>
                    </div>`).join('')}
                  </div>
                </div>
                <div>
                  <h3 class="font-label-caps text-label-caps text-on-surface mb-3">Episode Outline Structure</h3>
                  <div class="flex flex-col gap-2" id="episodeChips">
                    <div class="flex items-center gap-3 p-3 bg-[#0B0B0F] border border-white/5 border-dashed rounded-lg opacity-50">
                      <span class="text-xs text-on-surface-variant font-body-sm italic">Plan a series to see episodes here…</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div class="flex items-center justify-center gap-2 text-on-surface-variant/50 mt-2">
              <span class="material-symbols-outlined text-[16px]">info</span>
              <span class="text-xs font-body-sm">Preview updates once the series is planned</span>
            </div>
          </div>
        </div>
      </div>
    </div>`;

    API.config().then((cfg) => {
      document.getElementById('modeHint').textContent = cfg.mock ? 'Mock (no spend)' : 'Live (real API calls)';
    });

    const input = document.getElementById('sourceInput');
    const count = document.getElementById('charCount');
    input.addEventListener('input', () => (count.textContent = input.value.length));

    const pre = sessionStorage.getItem('prefillSource');
    if (pre) { input.value = pre; count.textContent = pre.length; sessionStorage.removeItem('prefillSource'); }

    let kind = 'idea';
    document.querySelectorAll('.kind-btn').forEach((b) => {
      b.onclick = () => {
        if (b.dataset.kind === 'trends') { location.hash = '/trends'; return; }
        document.querySelectorAll('.kind-btn').forEach((x) => x.classList.remove('bg-[#15151C]', 'border', 'border-white/10', 'text-on-surface'));
        document.querySelectorAll('.kind-btn').forEach((x) => x.classList.add('text-on-surface-variant'));
        b.classList.add('bg-[#15151C]', 'border', 'border-white/10', 'text-on-surface');
        b.classList.remove('text-on-surface-variant');
        kind = b.dataset.kind;
        input.placeholder = kind === 'novel'
          ? 'Paste a chapter or excerpt from your novel…'
          : 'e.g. A disowned heir returns to reclaim the family empire that erased her.';
      };
    });

    let nEpisodes = 3;
    const stepVal = document.getElementById('stepVal');
    document.getElementById('stepDown').onclick = () => { nEpisodes = Math.max(1, nEpisodes - 1); stepVal.textContent = nEpisodes; };
    document.getElementById('stepUp').onclick = () => { nEpisodes = Math.min(8, nEpisodes + 1); stepVal.textContent = nEpisodes; };

    document.getElementById('planBtn').onclick = async (e) => {
      const btn = e.currentTarget;
      const source = input.value.trim();
      if (!source) { toast('Enter an idea or paste a novel excerpt first.', true); return; }
      btn.disabled = true;
      btn.innerHTML = `<span class="material-symbols-outlined animate-spin">progress_activity</span> Planning series…`;
      try {
        const series = await API.createSeries({ source, source_kind: kind, n_episodes: nEpisodes });
        location.hash = `/series/${series.id}`;
      } catch (err) {
        toast(err.message, true);
        btn.disabled = false;
        btn.innerHTML = `<span class="material-symbols-outlined">auto_awesome</span> Plan Series`;
      }
    };
  });

  // ---------------------------------------------------------------------
  // View: Series Overview — series_overview_neon_shadows pattern
  // ---------------------------------------------------------------------
  route(/^\/series\/(?<sid>[^/]+)$/, async ({ sid }) => {
    setActiveRail('dashboard');
    content.innerHTML = loading('Loading series…');
    const s = await API.getSeries(sid);
    setBreadcrumb([{ label: 'Dashboard', href: '#/' }, { label: s.title }]);

    const backdrop = s.episodes.flatMap((e) => (e.keyframes || []).filter((k) => k.keyframe)).find(Boolean);

    const cast = s.characters.map((c) => `
      <div class="cast-card snap-start shrink-0 w-[180px] h-[320px] rounded-[14px] elevated-card relative overflow-hidden group cursor-pointer" data-cid="${c.id}">
        ${c.ref_image
          ? `<div class="absolute inset-0 bg-cover bg-center transition-transform duration-700 group-hover:scale-105" style="background-image:url('${mediaUrl(c.ref_image)}')"></div>`
          : `<div class="absolute inset-0 flex items-center justify-center bg-surface-container-high"><span class="material-symbols-outlined text-[48px] text-surface-variant">person</span></div>`}
        <div class="absolute inset-0 bg-gradient-to-t from-black via-black/40 to-transparent"></div>
        ${c.ref_image ? `
        <div class="absolute top-2 right-2 bg-black/40 backdrop-blur-md border border-white/20 rounded-full px-2 py-1 flex items-center gap-1 shadow-lg">
          <span class="material-symbols-outlined text-primary text-[14px]" style="font-variation-settings: 'FILL' 1;">lock</span>
          <span class="font-label-caps text-label-caps text-primary text-[10px]">Locked</span>
        </div>` : ''}
        <div class="absolute bottom-0 left-0 w-full p-4 flex flex-col gap-1">
          <span class="${c.role === 'antagonist' ? 'bg-error-container/80 text-on-error-container border-error-container/50' : 'bg-surface/80 text-on-surface-variant border-white/10'} font-label-caps text-label-caps text-[10px] px-2 py-0.5 rounded w-max border backdrop-blur-sm">${esc(c.role || 'cast')}</span>
          <h3 class="font-title-lg text-title-lg text-white">${esc(c.name)}</h3>
        </div>
      </div>`).join('');

    const episodes = s.episodes.map((ep) => {
      const thumb = ep.keyframes && ep.keyframes[0] && ep.keyframes[0].keyframe
        ? `<div class="absolute inset-0 bg-cover bg-center" style="background-image:url('${mediaUrl(ep.keyframes[0].keyframe)}')"></div>`
        : `<div class="w-full h-full flex items-center justify-center border-dashed border border-white/10"><span class="material-symbols-outlined text-on-surface-variant">movie</span></div>`;
      let actionBtn;
      if (ep.status === 'awaiting_approval') {
        actionBtn = `<button data-eid="${ep.id}" class="ep-action bg-surface border border-primary text-primary hover:bg-primary hover:text-on-primary px-4 py-2 rounded-lg font-title-lg text-[14px] font-semibold transition-all flex items-center gap-2"><span class="material-symbols-outlined text-[18px]">visibility</span> Review</button>`;
      } else if (ep.status === 'done') {
        actionBtn = `<button data-eid="${ep.id}" class="ep-action bg-surface border border-primary text-primary hover:bg-primary hover:text-on-primary px-4 py-2 rounded-lg font-title-lg text-[14px] font-semibold transition-all flex items-center gap-2"><span class="material-symbols-outlined text-[18px]" style="font-variation-settings:'FILL' 1;">play_arrow</span> Play</button>`;
      } else if (ep.status === 'generating') {
        actionBtn = `<button disabled class="bg-secondary-container/40 text-on-secondary-container px-4 py-2 rounded-lg font-title-lg text-[14px] font-semibold flex items-center gap-2 opacity-70"><span class="material-symbols-outlined text-[18px] animate-spin">sync</span> Working…</button>`;
      } else {
        actionBtn = `<button data-eid="${ep.id}" class="ep-action bg-gradient-to-r from-secondary-container to-[#7a22ff] text-white px-4 py-2 rounded-lg font-title-lg text-[14px] font-semibold flex items-center gap-2 shadow-[0_0_15px_rgba(87,27,193,0.3)]"><span class="material-symbols-outlined text-[18px]">auto_awesome</span> Generate</button>`;
      }
      const spend = ep.spent_usd ? `<div class="flex flex-col items-end"><span class="font-label-caps text-label-caps text-on-surface-variant">Cost</span><div class="font-tabular-nums text-tabular-nums text-crimson">$${ep.spent_usd.toFixed(2)}</div></div>` : '';
      return `
      <div class="elevated-card rounded-xl p-4 flex flex-col md:flex-row items-start md:items-center gap-6 group hover:bg-surface-container-high transition-colors relative overflow-hidden">
        <div class="w-16 h-[114px] shrink-0 rounded-lg overflow-hidden relative border border-white/10">${thumb}</div>
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-3 mb-1">
            <span class="font-tabular-nums text-tabular-nums text-on-surface-variant bg-surface-container-highest px-2 py-0.5 rounded border border-white/5">E${String(ep.index + 1).padStart(2, '0')}</span>
            ${statusChip(ep.status)}
          </div>
          <h3 class="font-title-lg text-title-lg text-white truncate">${esc(ep.title)}</h3>
          <p class="font-body-sm text-body-sm text-on-surface-variant truncate mt-1">${esc(ep.synopsis || ep.brief)}</p>
        </div>
        <div class="flex items-center gap-6 w-full md:w-auto justify-between md:justify-end border-t border-white/5 pt-4 md:border-0 md:pt-0 mt-4 md:mt-0">
          ${spend}
          ${actionBtn}
        </div>
      </div>`;
    }).join('');

    content.innerHTML = `
    <header class="relative w-full h-[320px] md:h-[420px] min-h-[280px] bg-surface-layer overflow-hidden border-b border-white/10 flex items-end">
      ${backdrop ? `<div class="absolute inset-0 bg-cover bg-center w-full h-full opacity-40 mix-blend-luminosity blur-[2px] scale-105" style="background-image:url('${mediaUrl(backdrop.keyframe)}')"></div>` : ''}
      <div class="absolute inset-0 bg-gradient-to-t from-base-layer via-base-layer/60 to-transparent"></div>
      <div class="film-grain absolute inset-0"></div>
      <div class="relative z-10 w-full max-w-[1440px] mx-auto px-margin-mobile md:px-margin-desktop pb-margin-desktop flex flex-col md:flex-row md:items-end justify-between gap-6">
        <div class="flex-1 max-w-3xl">
          <div class="flex items-center gap-3 mb-4">
            <span class="bg-surface-container-highest text-on-surface px-3 py-1 rounded font-label-caps text-label-caps border border-white/5 flex items-center gap-1">
              <span class="material-symbols-outlined text-[14px]">movie_edit</span> ${esc(s.genre || 'drama')}
            </span>
            <span class="bg-surface-container-highest text-on-surface px-3 py-1 rounded font-label-caps text-label-caps border border-white/5 flex items-center gap-1">
              <span class="material-symbols-outlined text-[14px]">format_list_numbered</span> ${s.episodes.length} Episodes
            </span>
          </div>
          <h1 class="font-display-lg text-display-md-mobile md:text-display-lg text-white mb-2 drop-shadow-lg">${esc(s.title)}</h1>
          <p class="font-title-lg text-title-lg text-on-surface-variant max-w-2xl drop-shadow-md border-l-2 border-primary pl-4">${esc(s.logline)}</p>
        </div>
      </div>
    </header>
    <div class="content-inner w-full max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop space-y-12 pb-24">
      <section class="space-y-4">
        <div>
          <h2 class="font-display-md text-display-md-mobile md:text-display-md text-white flex items-center gap-2">
            <span class="material-symbols-outlined text-primary">groups</span> Cast &amp; Characters
          </h2>
          <p class="font-body-sm text-body-sm text-on-surface-variant">Reused across every episode for absolute consistency.</p>
        </div>
        <div class="flex gap-4 overflow-x-auto hide-scrollbar pb-4 snap-x">${cast}</div>
      </section>
      <section class="space-y-6">
        <div class="flex items-center justify-between border-b border-hairline pb-4">
          <h2 class="font-display-md text-display-md-mobile md:text-display-md text-white flex items-center gap-2">
            <span class="material-symbols-outlined text-primary">view_timeline</span> Episode Pipeline
          </h2>
        </div>
        <div class="flex flex-col gap-4">${episodes}</div>
      </section>
    </div>`;

    content.querySelectorAll('.cast-card').forEach((el) => {
      el.addEventListener('click', () => (location.hash = `/series/${sid}/character/${el.dataset.cid}`));
    });
    content.querySelectorAll('.ep-action').forEach((el) => {
      el.addEventListener('click', () => (location.hash = `/series/${sid}/episode/${el.dataset.eid}`));
    });
  });

  // ---------------------------------------------------------------------
  // View: Episode (routes to storyboard/progress/player by status)
  // ---------------------------------------------------------------------
  route(/^\/series\/(?<sid>[^/]+)\/episode\/(?<eid>[^/]+)$/, async ({ sid, eid }) => {
    setActiveRail('dashboard');
    content.innerHTML = loading('Loading episode…');
    const s = await API.getSeries(sid);
    const ep = s.episodes.find((e) => e.id === eid);
    if (!ep) { content.innerHTML = emptyState('Episode not found', ''); return; }
    setBreadcrumb([{ label: 'Dashboard', href: '#/' }, { label: s.title, href: `#/series/${sid}` }, { label: ep.title }]);

    if (ep.status === 'planned' || (ep.status === 'halted' && !ep.keyframes.length)) renderPlannedEpisode(s, ep);
    else if (ep.status === 'generating' && !ep.keyframes.length) renderPlanningInProgress(s, ep);
    else if (ep.status === 'awaiting_approval') renderStoryboard(s, ep);
    else if (ep.status === 'generating' && ep.keyframes.length) renderVideoProgress(s, ep);
    else if (ep.status === 'done') renderPlayer(s, ep);
    else if (ep.status === 'halted') renderHalted(s, ep);
  });

  function backLink(sid) {
    return `<div class="mb-4"><a href="#/series/${sid}" class="text-on-surface-variant hover:text-primary text-body-sm flex items-center gap-1 w-max transition-colors"><span class="material-symbols-outlined text-[18px]">arrow_back</span> Back to series</a></div>`;
  }

  function renderPlannedEpisode(s, ep) {
    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
      ${backLink(s.id)}
      <h1 class="font-display-lg text-display-md-mobile md:text-display-lg text-on-surface mb-2">${esc(ep.title)}</h1>
      <p class="font-body-lg text-body-lg text-on-surface-variant max-w-2xl mb-8">${esc(ep.synopsis || ep.brief)}</p>
      <div class="elevated-card rounded-xl p-8 max-w-[520px]">
        <h2 class="font-title-lg text-title-lg text-on-surface mb-2 flex items-center gap-2"><span class="material-symbols-outlined text-primary">auto_stories</span> Ready to storyboard</h2>
        <p class="text-body-sm text-on-surface-variant mb-6">Generates the script, shot list, and 8 AI keyframes for review — no video spend yet.</p>
        <button id="genBtn" class="bg-gradient-to-r from-secondary-container to-[#7a22ff] text-white px-6 py-3 rounded-lg font-title-lg text-title-lg font-semibold flex items-center gap-2 shadow-[0_0_15px_rgba(87,27,193,0.3)] hover:brightness-110 transition-all">
          <span class="material-symbols-outlined">auto_awesome</span> Generate Storyboard
        </button>
      </div>
    </div>`;
    document.getElementById('genBtn').onclick = async (e) => {
      e.target.disabled = true;
      e.target.innerHTML = `<span class="material-symbols-outlined animate-spin">progress_activity</span> Starting…`;
      try {
        await API.generateEpisode(s.id, ep.id);
        renderPlanningInProgress(s, ep);
        pollUntilChanged(s.id, ep.id, 'generating');
      } catch (err) { toast(err.message, true); e.target.disabled = false; }
    };
  }

  function renderPlanningInProgress(s, ep) {
    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
      ${backLink(s.id)}
      <h1 class="font-display-lg text-display-md-mobile md:text-display-lg text-on-surface mb-6">${esc(ep.title)}</h1>
      <div class="glass-panel rounded-xl p-12 flex flex-col items-center justify-center gap-4 text-center">
        <span class="material-symbols-outlined text-secondary text-5xl animate-pulse">auto_awesome</span>
        <p class="font-title-lg text-title-lg text-on-surface">Writing script, designing shots &amp; keyframes…</p>
        <p class="text-body-sm text-on-surface-variant">This runs entirely in cheap text/image space — no video spend yet.</p>
      </div>
    </div>`;
  }

  function renderStoryboard(s, ep) {
    const totalCost = 6.5;
    const shots = ep.keyframes.map((k) => {
      const score = k.vl_score || 0;
      const pct = Math.round((score / 10) * 100);
      const low = score > 0 && score < 6;
      return `
      <div class="surface-noir rounded-xl overflow-hidden border ${low ? 'border-error-container' : 'border-hairline'} flex flex-col h-full group hover:border-outline/50 transition-colors relative">
        <div class="relative w-full aspect-[9/16] bg-black film-grain overflow-hidden">
          ${k.keyframe
            ? `<img class="w-full h-full object-cover opacity-90 group-hover:scale-105 transition-transform duration-700" src="${mediaUrl(k.keyframe)}" />`
            : `<div class="w-full h-full shimmer-bg"></div>`}
          <div class="absolute inset-0 bg-gradient-to-t from-[#0B0B0F] via-transparent to-transparent opacity-80"></div>
          <div class="absolute top-0 left-0 w-full p-3 flex justify-between items-start">
            <div class="bg-black/60 backdrop-blur-sm px-2 py-1 rounded text-xs font-label-caps text-label-caps text-inverse-surface border border-white/10">Shot #${k.shot + 1}</div>
            <div class="bg-black/60 backdrop-blur-sm px-2 py-1 rounded text-xs font-label-caps text-label-caps text-primary border border-primary/30">${esc(k.shot_type)}</div>
          </div>
        </div>
        <div class="p-4 flex-grow flex flex-col bg-surface-noir z-10 relative">
          <div class="flex items-center gap-2 mb-2 text-on-surface-variant font-body-sm text-body-sm">
            <span class="material-symbols-outlined text-[16px]">videocam</span><span>${esc(k.camera)}</span>
          </div>
          <p class="font-body-sm text-body-sm text-inverse-surface italic border-l-2 border-primary/50 pl-3">"${esc(k.narration)}"</p>
        </div>
        <div class="h-1.5 w-full bg-surface-container-lowest mt-auto relative overflow-hidden group-hover:h-2 transition-all">
          <div class="absolute top-0 left-0 h-full ${low ? 'bg-error' : 'bg-primary'}" style="width:${pct}%"></div>
        </div>
        <div class="px-4 py-1.5 bg-surface-container-lowest flex justify-between items-center border-t border-hairline ${low ? 'bg-error-container/10' : ''}">
          <span class="text-[10px] font-label-caps text-label-caps ${low ? 'text-error' : 'text-on-surface-variant'} uppercase flex items-center gap-1">${low ? '<span class="material-symbols-outlined text-[12px]">warning</span> Identity Low' : 'VL Identity'}</span>
          <span class="text-[10px] font-tabular-nums text-tabular-nums ${low ? 'text-error' : 'text-primary'}">${pct}%</span>
        </div>
      </div>`;
    }).join('');

    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop pb-40">
      ${backLink(s.id)}
      <div class="mb-8 flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-hairline pb-6">
        <div>
          <p class="font-label-caps text-label-caps text-on-surface-variant uppercase tracking-widest mb-2">Storyboard Review</p>
          <h2 class="font-display-lg text-display-md-mobile md:text-display-lg text-inverse-surface mb-2">${esc(s.title)} — ${esc(ep.title)}</h2>
          <p class="font-body-lg text-body-lg text-on-surface-variant max-w-2xl">Review generated keyframes for consistency and pacing before committing to video generation.</p>
        </div>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">${shots}</div>
    </div>
    <div class="fixed bottom-0 right-0 w-full md:w-[calc(100%-64px)] elevated-card backdrop-blur-xl p-4 md:px-margin-desktop z-40 pb-20 md:pb-4 flex flex-col md:flex-row items-center justify-between gap-4">
      <div class="flex items-center gap-4 text-on-surface-variant w-full md:w-auto">
        <div class="flex flex-col">
          <span class="font-label-caps text-label-caps uppercase text-[10px] mb-1">Estimated Cost</span>
          <div class="flex items-center gap-2 bg-error-container/10 px-3 py-1.5 rounded text-error border border-error-container/30">
            <span class="material-symbols-outlined text-sm">monetization_on</span>
            <span class="font-tabular-nums text-tabular-nums font-bold">-$${totalCost.toFixed(2)}</span>
          </div>
        </div>
        <p class="text-xs max-w-[220px] leading-tight text-on-surface-variant/70 border-l border-white/10 pl-4 hidden sm:block">Video is the paid step — review keyframes carefully first.</p>
      </div>
      <div class="flex gap-3 w-full md:w-auto justify-end">
        <button id="rejectBtn" class="px-6 py-2.5 rounded-lg font-title-lg text-title-lg text-[14px] bg-surface-container hover:bg-surface-container-high text-on-surface border border-outline/30 transition-colors flex items-center gap-2">
          <span class="material-symbols-outlined text-sm">close</span> Reject
        </button>
        <button id="approveBtn" class="px-6 py-2.5 rounded-lg font-title-lg text-title-lg text-[14px] bg-primary text-on-primary hover:bg-primary-container transition-all flex items-center gap-2 violet-glow">
          <span class="material-symbols-outlined text-sm">auto_awesome</span> Approve &amp; Generate Video
        </button>
      </div>
    </div>`;

    document.getElementById('approveBtn').onclick = async (e) => {
      e.target.disabled = true;
      e.target.innerHTML = `<span class="material-symbols-outlined animate-spin text-sm">progress_activity</span> Starting video generation…`;
      try {
        await API.approveEpisode(s.id, ep.id, true);
        renderVideoProgress(s, ep);
        pollUntilChanged(s.id, ep.id, 'generating');
      } catch (err) { toast(err.message, true); e.target.disabled = false; }
    };
    document.getElementById('rejectBtn').onclick = async () => {
      try { await API.approveEpisode(s.id, ep.id, false); location.hash = `/series/${s.id}`; }
      catch (err) { toast(err.message, true); }
    };
  }

  function renderVideoProgress(s, ep) {
    const doneCount = ep.keyframes.filter((k) => k.clip).length;
    const pct = ep.keyframes.length ? Math.round((doneCount / ep.keyframes.length) * 100) : 0;
    const rows = ep.keyframes.map((k) => {
      const done = !!k.clip;
      return `
      <div class="glass-panel rounded-xl p-4 flex flex-col md:flex-row items-center gap-6 border border-transparent ${done ? '' : 'border-l-4 border-l-secondary'} transition-colors">
        <div class="relative w-[72px] h-[128px] rounded-md overflow-hidden bg-surface-container flex-shrink-0 shadow-lg border border-white/10">
          ${k.keyframe ? `<img class="w-full h-full object-cover ${done ? '' : 'blur-[1px]'}" src="${mediaUrl(k.keyframe)}" />` : ''}
          ${!done ? `<div class="absolute inset-0 bg-black/40 flex items-center justify-center"><span class="material-symbols-outlined text-secondary animate-spin text-[28px]">sync</span></div>` : ''}
        </div>
        <div class="flex-1 w-full space-y-2">
          <div class="flex justify-between items-start gap-3">
            <h3 class="font-title-lg text-title-lg text-on-surface">Shot #${k.shot + 1}: ${esc(k.shot_type)}</h3>
            ${done
              ? `<div class="px-3 py-1 bg-primary/10 text-primary rounded text-xs font-bold border border-primary/20 flex items-center gap-1 shrink-0"><span class="material-symbols-outlined text-[14px]">check_circle</span> Done</div>`
              : `<div class="px-3 py-1 bg-secondary/20 text-secondary rounded text-xs font-bold border border-secondary/30 flex items-center gap-1 animate-pulse shrink-0"><span class="material-symbols-outlined text-[14px]">movie</span> Animating</div>`}
          </div>
          <p class="font-body-sm text-body-sm text-on-surface-variant">${esc(k.camera)} · "${esc(k.narration)}"</p>
        </div>
      </div>`;
    }).join('');

    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
      ${backLink(s.id)}
      <div class="mb-8 glass-panel p-6 rounded-xl">
        <h1 class="font-display-lg text-display-md-mobile md:text-display-lg text-on-surface mb-2">Generating: '${esc(s.title)}' — ${esc(ep.title)}</h1>
        <p class="font-body-lg text-body-lg text-on-surface-variant flex items-center gap-2 mb-6">
          <span class="material-symbols-outlined text-secondary text-[18px]">movie_edit</span> Rendering ${ep.keyframes.length} shots — you can leave and come back
        </p>
        <div class="space-y-2">
          <div class="flex justify-between text-sm font-medium"><span class="text-secondary">Overall Progress</span><span class="text-secondary font-tabular-nums">${pct}%</span></div>
          <div class="h-3 bg-surface-container-lowest rounded-full overflow-hidden border border-white/5 relative shadow-inner">
            <div class="h-full bg-secondary shadow-[0_0_10px_rgba(208,188,255,0.5)] rounded-full transition-all duration-500" style="width:${pct}%"></div>
          </div>
        </div>
      </div>
      <div class="space-y-4">${rows}</div>
    </div>`;
  }

  function renderPlayer(s, ep) {
    const filmstrip = ep.keyframes.map((k) => k.keyframe
      ? `<div class="min-w-[120px] snap-start group cursor-pointer"><div class="aspect-[9/16] rounded-lg overflow-hidden border border-white/10 relative"><img class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110" src="${mediaUrl(k.keyframe)}" /></div></div>`
      : '').join('');
    const castRow = s.characters.map((c) => `
      <div class="group relative">
        <div class="w-16 h-16 rounded-full border-2 border-primary/40 p-0.5 overflow-hidden bg-surface-container flex items-center justify-center">
          ${c.ref_image ? `<img class="w-full h-full object-cover rounded-full" src="${mediaUrl(c.ref_image)}" />` : `<span class="material-symbols-outlined text-surface-variant">person</span>`}
        </div>
        <span class="absolute -bottom-2 left-1/2 -translate-x-1/2 bg-surface px-2 py-0.5 rounded text-[10px] text-primary opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap">${esc(c.name)}</span>
      </div>`).join('');

    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
      ${backLink(s.id)}
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        <section class="lg:col-span-7 xl:col-span-8 flex justify-center">
          <div class="relative aspect-[9/16] w-full max-w-[420px] bg-surface-container-lowest rounded-xl overflow-hidden shadow-2xl film-grain border border-white/5">
            <video class="w-full h-full object-contain bg-black" src="${mediaUrl(ep.final_video)}" controls poster="${ep.keyframes[0] ? mediaUrl(ep.keyframes[0].keyframe) : ''}"></video>
          </div>
        </section>
        <aside class="lg:col-span-5 xl:col-span-4 flex flex-col gap-8 h-full">
          <div class="glass-panel p-8 rounded-2xl flex flex-col gap-6">
            <div>
              <h2 class="font-display-md text-display-md text-on-surface mb-1 leading-tight">${esc(s.title)}</h2>
              <h3 class="font-display-md text-primary/80 mb-4 text-2xl">${esc(ep.title)}</h3>
              <p class="font-body-lg text-body-lg text-on-surface-variant leading-relaxed">${esc(ep.synopsis || ep.brief)}</p>
            </div>
            <div class="flex flex-col gap-3">
              <span class="font-label-caps text-label-caps text-on-surface-variant uppercase tracking-widest">Cast Used</span>
              <div class="flex gap-4">${castRow}</div>
            </div>
            <hr class="border-white/10" />
            <div class="flex flex-col gap-4">
              <div class="flex justify-between items-center">
                <span class="font-label-caps text-label-caps text-on-surface-variant uppercase tracking-widest">Spend</span>
                <div class="bg-crimson px-3 py-1 rounded-full text-white font-tabular-nums text-sm font-bold shadow-lg shadow-crimson/20">Total: $${ep.spent_usd.toFixed(2)}</div>
              </div>
              <div class="space-y-2">
                <div class="flex justify-between font-body-sm text-body-sm text-on-surface-variant"><span>Shots</span><span class="font-tabular-nums">${ep.keyframes.length}</span></div>
              </div>
            </div>
            ${ep.cliffhanger ? `
            <hr class="border-white/10" />
            <div>
              <span class="font-label-caps text-label-caps text-primary uppercase tracking-widest mb-2 block">Next Up</span>
              <p class="font-body-sm text-body-sm italic text-on-surface-variant">"${esc(ep.cliffhanger)}"</p>
            </div>` : ''}
            <div class="flex flex-col gap-3 mt-2">
              <div class="grid grid-cols-2 gap-3">
                <a href="${mediaUrl(ep.final_video)}" download class="bg-surface-container-highest text-on-surface py-3 px-4 rounded-xl font-body-lg text-sm flex items-center justify-center gap-2 hover:bg-surface-bright transition-colors border border-white/10">
                  <span class="material-symbols-outlined text-xl">download</span> MP4
                </a>
                <button class="bg-surface-container-highest text-on-surface py-3 px-4 rounded-xl font-body-lg text-sm flex items-center justify-center gap-2 hover:bg-surface-bright transition-colors border border-white/10" disabled>
                  <span class="material-symbols-outlined text-xl">content_copy</span> Subs
                </button>
              </div>
              <button id="nextEpBtn" class="w-full py-4 rounded-xl bg-gradient-to-r from-secondary-container to-[#7a22ff] text-white font-bold text-lg flex items-center justify-center gap-3 hover:brightness-110 shadow-lg shadow-secondary/20 transition-all active:scale-[0.98]">
                <span class="material-symbols-outlined">auto_awesome</span> Generate Next Episode
              </button>
            </div>
          </div>
        </aside>
      </div>
      <section class="mt-8">
        <h3 class="font-title-lg text-title-lg flex items-center gap-3 mb-6"><span class="material-symbols-outlined text-primary">analytics</span> Production Keyframes</h3>
        <div class="flex gap-4 overflow-x-auto pb-6 -mx-4 px-4 snap-x">${filmstrip}</div>
      </section>
    </div>`;

    document.getElementById('nextEpBtn').onclick = () => {
      const next = s.episodes.find((e) => e.index === ep.index + 1);
      if (next) location.hash = `/series/${s.id}/episode/${next.id}`;
      else { toast('This is the last planned episode in the series.'); location.hash = `/series/${s.id}`; }
    };
  }

  function renderHalted(s, ep) {
    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
      ${backLink(s.id)}
      <h1 class="font-display-lg text-display-md-mobile md:text-display-lg text-on-surface mb-6">${esc(ep.title)}</h1>
      <div class="bg-error-container/10 border border-error/30 text-error rounded-xl p-6 mb-6 flex items-start gap-3">
        <span class="material-symbols-outlined">error</span>
        <div><b>Halted:</b> ${esc(ep.halt_reason || 'Unknown error')}</div>
      </div>
      <button id="retryBtn" class="bg-primary text-on-primary font-title-lg text-title-lg px-6 py-3 rounded-lg flex items-center gap-2 hover:bg-primary-container transition-all">
        <span class="material-symbols-outlined">refresh</span> Try Again
      </button>
    </div>`;
    document.getElementById('retryBtn').onclick = async () => {
      try {
        if (ep.keyframes.length) await API.approveEpisode(s.id, ep.id, true);
        else await API.generateEpisode(s.id, ep.id);
        render();
        pollUntilChanged(s.id, ep.id, 'generating');
      } catch (err) { toast(err.message, true); }
    };
  }

  async function pollUntilChanged(sid, eid, fromStatus) {
    for (let i = 0; i < 240; i++) {
      await new Promise((r) => setTimeout(r, 1500));
      try {
        const s = await API.getSeries(sid);
        const ep = s.episodes.find((e) => e.id === eid);
        if (!ep) return;
        if (ep.status !== fromStatus || (fromStatus === 'generating' && ep.keyframes.some((k) => k.clip))) {
          if (location.hash.includes(`/series/${sid}/episode/${eid}`)) render();
          if (ep.status !== 'generating') return;
        }
      } catch { /* transient */ }
    }
  }

  // ---------------------------------------------------------------------
  // View: Character Detail — character_detail pattern (secondary)
  // ---------------------------------------------------------------------
  route(/^\/series\/(?<sid>[^/]+)\/character\/(?<cid>[^/]+)$/, async ({ sid, cid }) => {
    setActiveRail('dashboard');
    content.innerHTML = loading('Loading character…');
    const s = await API.getSeries(sid);
    const c = s.characters.find((x) => x.id === cid);
    if (!c) { content.innerHTML = emptyState('Character not found', ''); return; }
    setBreadcrumb([{ label: 'Dashboard', href: '#/' }, { label: s.title, href: `#/series/${sid}` }, { label: c.name }]);

    const appearances = s.episodes.filter((e) => e.status === 'done' || e.keyframes.length);
    const history = appearances.map((ep) => `
      <div class="bg-surface-container p-4 rounded-xl rim-light flex items-center gap-6 group hover:bg-surface-container-high transition-colors cursor-pointer" onclick="location.hash='#/series/${s.id}/episode/${ep.id}'">
        <div class="w-16 text-center shrink-0">
          <span class="font-label-caps block text-on-primary-fixed-variant">E${String(ep.index + 1).padStart(2, '0')}</span>
        </div>
        <div class="w-24 aspect-video rounded-lg overflow-hidden flex-shrink-0 bg-surface-container-high">
          ${ep.keyframes[0] && ep.keyframes[0].keyframe ? `<img class="w-full h-full object-cover" src="${mediaUrl(ep.keyframes[0].keyframe)}" />` : ''}
        </div>
        <div class="flex-1 min-w-0">
          <h4 class="font-bold text-on-surface truncate">${esc(ep.title)}</h4>
          <p class="text-body-sm text-on-surface-variant truncate">${esc(ep.synopsis || ep.brief)}</p>
        </div>
        <span class="material-symbols-outlined text-on-surface-variant group-hover:text-primary transition-colors">arrow_forward_ios</span>
      </div>`).join('') || `<p class="text-body-sm text-on-surface-variant italic">No episodes generated with this character yet.</p>`;

    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-desktop flex flex-col gap-10">
      ${backLink(s.id)}
      <section class="grid grid-cols-1 lg:grid-cols-12 gap-10 items-end">
        <div class="lg:col-span-5 relative aspect-[9/16] max-h-[700px] overflow-hidden rounded-xl shadow-2xl rim-light group bg-surface-container-high">
          ${c.ref_image
            ? `<img class="w-full h-full object-cover transition-transform duration-700 group-hover:scale-105" src="${mediaUrl(c.ref_image)}" />`
            : `<div class="w-full h-full flex items-center justify-center"><span class="material-symbols-outlined text-[64px] text-surface-variant">person</span></div>`}
          <div class="absolute inset-0 bg-gradient-to-t from-[#0B0B0F] via-transparent to-transparent"></div>
          <div class="absolute inset-x-0 bottom-0 p-8 flex flex-col gap-4">
            <div class="flex flex-wrap gap-2">
              <span class="bg-primary text-on-primary px-3 py-1 rounded-full text-label-caps uppercase tracking-widest flex items-center gap-1.5">
                <span class="material-symbols-outlined text-[14px]" style="font-variation-settings: 'FILL' 1;">star</span> ${esc(c.role || 'cast')}
              </span>
              ${c.ref_image ? `<span class="bg-surface-container-high/80 backdrop-blur-md text-primary px-3 py-1 rounded-full text-label-caps border border-primary/30 flex items-center gap-1.5">
                <span class="material-symbols-outlined text-[14px]" style="font-variation-settings: 'FILL' 1;">verified</span> Visual Identity Locked
              </span>` : ''}
            </div>
            <h1 class="font-display-lg text-display-lg text-white leading-tight">${esc(c.name)}</h1>
          </div>
        </div>
        <div class="lg:col-span-7 flex flex-col gap-10">
          <div class="bg-surface-container p-8 rounded-xl rim-light film-grain relative">
            <div class="flex items-center gap-3 mb-6">
              <div class="w-10 h-10 rounded-full bg-secondary-container flex items-center justify-center text-on-secondary-container">
                <span class="material-symbols-outlined">record_voice_over</span>
              </div>
              <div>
                <h3 class="font-title-lg text-title-lg">Voice &amp; Persona</h3>
                <p class="text-body-sm text-on-surface-variant">${esc(c.voice_style)}</p>
              </div>
            </div>
            <div class="mt-2 flex flex-col gap-4">
              <h4 class="font-label-caps text-on-primary-fixed-variant uppercase">Description</h4>
              <p class="text-body-lg text-on-surface/80">${esc(c.description) || 'No description generated yet.'}</p>
            </div>
          </div>
          <div class="grid grid-cols-2 gap-4">
            <div class="bg-surface-container-low p-6 rounded-xl border border-white/5 flex flex-col gap-2">
              <span class="font-label-caps text-primary uppercase tracking-wider">Episodes</span>
              <div class="flex items-center gap-2 text-title-lg font-bold"><span class="material-symbols-outlined text-primary">movie</span><span>${appearances.length}</span></div>
            </div>
            <div class="bg-surface-container-low p-6 rounded-xl border border-white/5 flex flex-col gap-2">
              <span class="font-label-caps text-secondary-fixed-dim uppercase tracking-wider">Identity</span>
              <div class="flex items-center gap-2 text-title-lg font-bold"><span class="material-symbols-outlined text-secondary">${c.ref_image ? 'verified' : 'hourglass_empty'}</span><span>${c.ref_image ? 'Locked' : 'Pending'}</span></div>
            </div>
          </div>
        </div>
      </section>
      <section class="flex flex-col gap-6">
        <h2 class="font-title-lg text-title-lg">Production History</h2>
        <div class="flex flex-col gap-4">${history}</div>
      </section>
    </div>`;
  });

  // ---------------------------------------------------------------------
  // View: Trends — trend_scout_picker pattern
  // ---------------------------------------------------------------------
  route(/^\/trends$/, async () => {
    setActiveRail('trends');
    setBreadcrumb([{ label: 'Dashboard', href: '#/' }, { label: 'Trend Scout' }]);
    content.innerHTML = loading('Loading genres…');
    const { genres } = await API.genres();

    content.innerHTML = `
    <div class="content-inner max-w-[1440px] mx-auto p-margin-mobile md:p-margin-desktop">
      <header class="mb-8">
        <h1 class="font-display-md text-display-md text-primary mb-1">Trend Scout</h1>
        <p class="font-body-lg text-on-surface-variant">See what's actually trending, then start a new series from it.</p>
      </header>
      <div class="flex flex-wrap gap-2 mb-10" id="genreMenu">
        ${genres.map((g) => `<button data-g="${esc(g)}" class="genre-btn px-4 py-2 rounded-full text-[12px] bg-surface-container-high text-on-surface-variant border border-white/10 hover:border-primary/40 transition-all font-label-caps">${esc(g)}</button>`).join('')}
      </div>
      <div id="trendResults" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-gutter"></div>
    </div>`;

    content.querySelectorAll('.genre-btn').forEach((btn) => {
      btn.onclick = async () => {
        content.querySelectorAll('.genre-btn').forEach((b) => b.classList.remove('bg-secondary-container', 'text-on-secondary-container', 'border-secondary/20'));
        btn.classList.add('bg-secondary-container', 'text-on-secondary-container', 'border-secondary/20');
        const results = document.getElementById('trendResults');
        results.innerHTML = `<div class="col-span-full">${loading('Fetching trends…')}</div>`;
        try {
          const data = await API.trends(btn.dataset.g);
          results.innerHTML = data.ideas.map((idea) => `
          <div class="trend-card group relative aspect-[9/16] rounded-xl overflow-hidden bg-surface-container-low film-grain transition-all duration-500 hover:-translate-y-2 hover:shadow-2xl cursor-pointer" data-brief="${esc(idea.brief)}">
            <div class="absolute inset-0 z-0 flex items-center justify-center bg-gradient-to-br from-surface-container-high to-surface-container-lowest">
              <span class="material-symbols-outlined text-[48px] text-surface-variant opacity-50">theaters</span>
            </div>
            <div class="absolute inset-0 bg-gradient-to-t from-base-layer via-base-layer/40 to-transparent z-10"></div>
            <div class="absolute top-4 right-4 z-20">
              <div class="bg-black/60 backdrop-blur-md px-2 py-1 rounded-md flex items-center gap-1.5 border border-white/10">
                <span class="material-symbols-outlined text-[14px] text-primary">${idea.source === 'youtube' ? 'smart_display' : 'auto_awesome'}</span>
                <span class="text-tabular-nums text-xs text-on-surface">${esc(idea.source)}</span>
              </div>
            </div>
            <div class="absolute inset-x-0 bottom-0 p-5 z-20">
              <h3 class="font-display-md text-lg text-white mb-1 line-clamp-2">${esc(idea.title)}</h3>
              <p class="text-xs text-on-surface-variant mb-4 line-clamp-2">${idea.view_count ? `${Number(idea.view_count).toLocaleString()} views · ` : ''}${esc(idea.description || '')}</p>
              <button class="w-full bg-primary text-on-primary py-2 rounded-lg text-xs font-bold transition-all hover:brightness-110 active:scale-95">Use This Idea</button>
            </div>
          </div>`).join('') || `<p class="col-span-full text-on-surface-variant italic">No trends found for this genre.</p>`;

          results.querySelectorAll('.trend-card').forEach((card) => {
            card.onclick = () => {
              sessionStorage.setItem('prefillSource', card.dataset.brief);
              location.hash = '/new';
            };
          });
        } catch (err) { results.innerHTML = `<div class="col-span-full bg-error-container/10 border border-error/30 text-error rounded-xl p-6">${esc(err.message)}</div>`; }
      };
    });
  });

  // ---------------------------------------------------------------------
  // Boot
  // ---------------------------------------------------------------------
  async function boot() {
    try {
      const cfg = await API.config();
      modeBadge.textContent = cfg.mock ? 'MOCK' : 'LIVE';
      modeBadge.classList.toggle('text-crimson', !cfg.mock);
      modeBadge.classList.toggle('border-crimson/30', !cfg.mock);
    } catch { modeBadge.textContent = '—'; }
    render();
  }

  boot();
})();
