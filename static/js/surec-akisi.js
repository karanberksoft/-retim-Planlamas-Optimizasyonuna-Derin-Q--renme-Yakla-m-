(function () {
  const tocLinks = document.querySelectorAll('#toc-nav a');
  const tocSections = [];
  tocLinks.forEach((anchor) => {
    const id = anchor.getAttribute('href').slice(1);
    const element = document.getElementById(id);
    if (element) tocSections.push({ element, anchor });
  });

  if (tocSections.length) {
    const tocObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        tocLinks.forEach((link) => link.classList.remove('active'));
        const activeItem = tocSections.find((section) => section.element === entry.target);
        if (activeItem) activeItem.anchor.classList.add('active');
      });
    }, { rootMargin: '-20% 0px -60% 0px' });
    tocSections.forEach((section) => tocObserver.observe(section.element));
  }

  const detailType = document.getElementById('detail-type');
  const detailTitle = document.getElementById('detail-title');
  const detailCopy = document.getElementById('detail-copy');
  const detailUpstream = document.getElementById('detail-upstream');
  const detailDownstream = document.getElementById('detail-downstream');
  const detailList = document.getElementById('detail-list');
  const directionBadge = document.getElementById('flow-direction-badge');
  const searchInput = document.getElementById('flow-search');
  const flowPanel = document.getElementById('flow-panel');
  const container = document.getElementById('flow-canvas');

  if (!container || !window.cytoscape) {
    if (detailTitle) detailTitle.textContent = 'Kutuphane yuklenemedi';
    if (detailCopy) detailCopy.textContent = 'Cytoscape yuklenemedigi icin interaktif diyagram baslatilamadi.';
    return;
  }

  if (window.cytoscapeDagre) {
    window.cytoscape.use(window.cytoscapeDagre);
  }

  const hasDagre = Boolean(window.cytoscapeDagre);
  const directionCycle = ['TB', 'LR', 'BT', 'RL'];
  let directionIndex = 0;

  const categoryColors = {
    input: '#38bdf8',
    table: '#1d4ed8',
    runtime: '#6366f1',
    core: '#8b5cf6',
    improve: '#f59e0b',
    output: '#64748b',
    validate: '#fb7185',
    final: '#10b981'
  };

  const categoryBorders = {
    input: '#7dd3fc',
    table: '#93c5fd',
    runtime: '#a5b4fc',
    core: '#c4b5fd',
    improve: '#fbbf24',
    output: '#cbd5e1',
    validate: '#fda4af',
    final: '#6ee7b7'
  };

  const nodeDetails = {
    api: { type: 'Tetikleme', title: '/api/optimizasyon/baslat', copy: 'Kullanici run baslatir. app.py planner scriptini --min-days ile cagirir ve yeni optimizasyon akisi acilir.', notes: ['Job akisi ve log kuyrugu bu tetikleme ile baslar.', 'Planner temiz run mantigi ile ilerler.'] },
    cleanup: { type: 'Hazirlik', title: 'drop_all_planner_tables() ve vacuum', copy: 'Eski planner tablolarini siler, sonra SQLite vacuum ile toparlanir. Yeni Full_ORTools_Plan_* seti sifirdan yazilir.', notes: ['Eski prefixli tablolar temizlenir.', 'Onceki run kalintisi uzerine ekleme yapilmaz.'] },
    load_inputs: { type: 'Input', title: 'load_inputs()', copy: 'Talep, takvim, degisim limiti, rota ve teorik kapasiteyi tek bir runtime modele toplar.', notes: ['load_demands()', 'load_lines_and_calendar()', 'load_line_month_change_limits()', 'load_routes()', 'load_theoretical_capacity()'] },
    pd_talepler: { type: 'Tablo', title: 'PD_Talepler', copy: 'material_periods, material_initial_stock ve material_cumulative_net bu tablodan cikar.', notes: ['Talep_Stok ve KPI_Ozet tarafini besler.', 'Baslangic stok etkisi burada hesaba katilir.'] },
    playground: { type: 'Tablo', title: 'Playground_x', copy: 'Plannerin gorebildigi hat evrenidir. Burada olmayan hat aday olamaz.', notes: ['load_lines_and_calendar() bu tabloyu baz alir.', 'Hat bazli takvim matrisi burada baslar.'] },
    renk_plani: { type: 'Tablo', title: 'Renk_Plani_X', copy: 'HAT KAPALI CALISILMAZ etiketli tarihler ilgili firinin hatlarini base_open uzerinde kapatir.', notes: ['Kapali gun hem scheduling hem validation tarafinda korunur.', 'Kapali gunde plan yazimi kesilir.'] },
    line_limit: { type: 'Tablo', title: 'Hattaki_Aylik_Max_Malzeme_Sayis', copy: 'Aylik yeni is acma limiti verir; planner yeni blok baslatmadan once bu limiti kontrol eder.', notes: ['line_month_change_limits runtime haritasini doldurur.', 'Finalde LINE_MONTH_CHANGE_LIMIT ile tekrar dogrulanir.'] },
    routes: { type: 'Tablo', title: 'Malzeme_Fabrika_Firin_Hat_Tarih_Uyumu', copy: 'RouteOption nesneleri burada dogar. Bir malzemenin hangi hatta hangi tarihte hangi hizla kosacagi bu tablodan gelir.', notes: ['Rota yoksa aday blok yoktur.', 'Birinci ve sonraki gun uretim miktarlari burada gelir.'] },
    theory: { type: 'Tablo', title: 'Aylik_Teorik_Kapasite_X', copy: 'Teorik ton ve gun referansi verir. capacity_utilization_score ile Hat_Ay_KPI tarafini besler.', notes: ['Ton slack ile gun boslugu burada anlam kazanir.', 'Teorik kapasite plan yazmaya tek basina yetki vermez.'] },
    runtime_state: { type: 'Runtime', title: 'runtime state cebi', copy: 'material_periods, routes_by_material, base_open, occupancy ve jobs ana runtime omurgasidir.', notes: ['SQL yerine once bellek modeli mutate edilir.', 'Tum iyilestirme gecisleri bu state uzerinde calisir.'] },
    daily_lots: { type: 'Runtime', title: 'material_daily_units ve material_daily_lots', copy: 'Gunluk uretim ve lot dagilimi. write_allocations() finalde bu kaynagi kullanir.', notes: ['Kismi karsilama hangi isten geldi burada izlenir.', 'Is_Talep_Esleme ile dogrudan baglidir.'] },
    schedule_all: { type: 'Cekirdek', title: 'schedule_all()', copy: 'Her donem icin net acigi closure_priority() ile siralar. Uygun blok buldukca yazar; tam yetmezse shortage -= produced ile kismi karsilama da olur.', notes: ['Mumkunse tam karsilar.', 'Tam olmazsa kismi karsilanir.'] },
    candidate_build: { type: 'Cekirdek', title: 'build_candidates() / pick_single_line_candidate()', copy: 'Bos, kesintisiz ve deadline icinde kalan segmentleri toplar. Tekli blok uygun degilse paralel batch dener.', notes: ['Kapali gun ve degisim limiti burada filtrelenir.', 'NO_CANDIDATE bu tarafta ortaya cikar.'] },
    shortage_calc: { type: 'Cekirdek', title: 'compute_open_shortages()', copy: 'available = stok + donem uretimi, satisfied = min(available, demand) mantigi ile gercek acik talebi hesaplar.', notes: ['fully_met ve total_open gibi score bilesenleri burada uretilir.', 'Talep_Stok mantiginin runtime karsiligidir.'] },
    recovery: { type: 'Iyilestirme', title: 'schedule_recovery_passes() / schedule_backfill_passes()', copy: 'Ilk plan sonrasinda aciklari tekrar dolasir. Mevcut yapidan hizli closure cikarir.', notes: ['Ilerleme yoksa pas sonlanir.', 'Dusuk maliyetli iyilesme adimidir.'] },
    swaps: { type: 'Iyilestirme', title: 'schedule_swap_passes() / schedule_pair_swap_passes()', copy: 'Tekli ya da ikili is degisimi ile daha iyi talep kapanisi arar.', notes: ['Yanlis stok birikimini azaltmada etkilidir.', 'Kisitlar burada da korunur.'] },
    trims: { type: 'Iyilestirme', title: 'trim_excess_job_tails() / reclaim_excess_jobs()', copy: 'Fazla stoga giden kuyruklari ve gereksiz isleri geri alir.', notes: ['misplaced_stock azaltma aracidir.', 'Sonrasinda recovery ve backfill tekrar dener.'] },
    reopt: { type: 'Iyilestirme', title: 'run_destructive_reoptimizer() / run_targeted_closure_passes()', copy: 'Snapshot alir, pencereyi bozar, yeni closure dener; skor gelismezse restore eder.', notes: ['plan_score kabul kapisidir.', 'Kritik malzemeye odakli closure arar.'] },
    rebuild: { type: 'Iyilestirme', title: 'run_line_rebuild_passes() / run_sacrifice_cluster_passes()', copy: 'Hat akislarini ve cluster setlerini kontrollu sekilde yeniden dener.', notes: ['Lokal taviz ile global skor arar.', 'Iyilesme yoksa rollback eder.'] },
    gap_fill: { type: 'Iyilestirme', title: 'run_internal_gap_close_passes()', copy: 'Iki aktif is arasindaki ic bosluklari komsu uzatma ya da yuksek talep ile kapatir.', notes: ['Hat kuyrugundaki tamamen bos son parcayi hedeflemez.', 'OPEN_GAP riskini azaltir.'] },
    residual: { type: 'Iyilestirme', title: 'run_residual_capacity_fill_passes()', copy: 'Kalan acik segmentleri tarar; toplam talebi yuksek adaylar arasindan secim yapar ve residual-fill:total-demand notlu isler yaratir.', notes: ['Gelecek donem ihtiyaci icin stok da uretebilir.', 'Bos_Gun doldurabilir ama ton upgrade adimi degildir.'] },
    refresh_ex: { type: 'Final Hazirlik', title: 'refresh_final_exceptions()', copy: 'UNMET_DEMAND ve gerekiyorsa NO_CANDIDATE setini final runtime state uzerinden yeniden kurar.', notes: ['Istisnalar tablosunun son hali burada netlesir.', 'Acik kalan talep resmi hale gelir.'] },
    persist: { type: 'Output', title: 'persist_outputs()', copy: 'ensure_output_tables(), clear_output_tables() ve write_* fonksiyon zinciri ile Full_ORTools_Plan_* setini SQL tarafina yazar.', notes: ['Asil raporlanabilir urun tablo paketidir.', 'Runtime jobs listesi tek basina son urun degildir.'] },
    write_jobs: { type: 'Output', title: 'write_jobs() + write_allocations()', copy: 'Full_ORTools_Plan_Uretim_Isleri ile Full_ORTools_Plan_Is_Talep_Esleme burada dogar.', notes: ['Uretim planinin ana listesi burada yazilir.', 'Lot bazli talep atamalari Is_Talep_Esleme tablosunda gorunur.'] },
    write_balance: { type: 'Output', title: 'write_demand_stock() + write_kpis()', copy: 'Talep_Stok ve KPI_Ozet tablolarini yazar. Karsilanan_Talep_Miktari ile Kalan_Acik_Talep burada resmilesir.', notes: ['Tamamen_Karsilanan_Malzeme_Sayisi burada KPI tarafina girer.', 'Donemsel stok ve karsilanma bu katmanda sabitlenir.'] },
    write_capacity: { type: 'Output', title: 'write_line_month_kpis() + write_bottleneck_analysis() + write_exceptions()', copy: 'Hat_Ay_KPI, Darbogaz_Analizi ve Istisnalar tablolarini uretir.', notes: ['Bos_Gun ile Bos_Kalan_Ton ayrimi Hat_Ay_KPI tarafinda gorulur.', 'Darbogaz notlari serbest blok ve kapasiteyi listeler.'] },
    validate: { type: 'Validasyon', title: 'validate_output_jobs_or_raise()', copy: 'Uretim_Isleri tablosu yeniden okunur ve fiziksel olarak yurumez plan varsa run hata ile kesilir.', notes: ['Sessizce bozuk plan yayinlanmaz.', 'Sample issue satirlariyla hata kodlari listelenir.'] },
    rules: { type: 'Validasyon', title: 'Validation kurallari', copy: 'LINE_OVERLAP, MIN_DAYS, CLOSED_DAY_PRODUCTION, MATERIAL_PARALLEL_LIMIT, LINE_MONTH_CHANGE_LIMIT ve OPEN_GAP gibi kodlar burada yakalanir.', notes: ['Kisitlar scheduling tarafinda da korunur.', 'Finalde output kayitlari uzerinden tekrar dogrulanir.'] },
    final_output: { type: 'Sonuc', title: 'Resmi Full_ORTools_Plan_* seti', copy: 'Validation temizse commit olur ve uygulama resmi plan olarak bu tablo setini kullanir.', notes: ['Full_ORTools_Plan_Uretim_Isleri', 'Full_ORTools_Plan_Talep_Stok', 'Full_ORTools_Plan_Is_Talep_Esleme', 'Full_ORTools_Plan_KPI_Ozet', 'Full_ORTools_Plan_Hat_Ay_KPI', 'Full_ORTools_Plan_Darbogaz_Analizi', 'Full_ORTools_Plan_Istisnalar'] }
  };

  const elements = [
    { data: { id: 'api', label: '/api/optimizasyon\nbaslat', category: 'input' } },
    { data: { id: 'cleanup', label: 'cleanup\ndrop tables + vacuum', category: 'input' } },
    { data: { id: 'load_inputs', label: 'load_inputs()', category: 'input' } },
    { data: { id: 'pd_talepler', label: 'PD_Talepler', category: 'table' } },
    { data: { id: 'playground', label: 'Playground_x', category: 'table' } },
    { data: { id: 'renk_plani', label: 'Renk_Plani_X', category: 'table' } },
    { data: { id: 'line_limit', label: 'Hattaki_Aylik_Max\nMalzeme_Sayis', category: 'table' } },
    { data: { id: 'routes', label: 'Malzeme_Fabrika_Firin_Hat\nTarih_Uyumu', category: 'table' } },
    { data: { id: 'theory', label: 'Aylik_Teorik\nKapasite_X', category: 'table' } },
    { data: { id: 'runtime_state', label: 'runtime state\nmaterial_periods, routes, jobs', category: 'runtime' } },
    { data: { id: 'daily_lots', label: 'material_daily_units\nmaterial_daily_lots', category: 'runtime' } },
    { data: { id: 'schedule_all', label: 'schedule_all()', category: 'core' } },
    { data: { id: 'candidate_build', label: 'build_candidates()\npick_single_line_candidate()', category: 'core' } },
    { data: { id: 'shortage_calc', label: 'compute_open_shortages()', category: 'core' } },
    { data: { id: 'recovery', label: 'recovery + backfill', category: 'improve' } },
    { data: { id: 'swaps', label: 'swap + pair swap', category: 'improve' } },
    { data: { id: 'trims', label: 'trim + reclaim', category: 'improve' } },
    { data: { id: 'reopt', label: 'destructive reopt +\ntargeted closure', category: 'improve' } },
    { data: { id: 'rebuild', label: 'line rebuild +\nsacrifice cluster', category: 'improve' } },
    { data: { id: 'gap_fill', label: 'internal gap close', category: 'improve' } },
    { data: { id: 'residual', label: 'run_residual_capacity_fill_passes()', category: 'improve' } },
    { data: { id: 'refresh_ex', label: 'refresh_final_exceptions()', category: 'output' } },
    { data: { id: 'persist', label: 'persist_outputs()', category: 'output' } },
    { data: { id: 'write_jobs', label: 'write_jobs() +\nwrite_allocations()', category: 'output' } },
    { data: { id: 'write_balance', label: 'write_demand_stock() +\nwrite_kpis()', category: 'output' } },
    { data: { id: 'write_capacity', label: 'write_line_month_kpis() +\nwrite_bottleneck_analysis() +\nwrite_exceptions()', category: 'output' } },
    { data: { id: 'validate', label: 'validate_output_jobs_or_raise()', category: 'validate' } },
    { data: { id: 'rules', label: 'LINE_OVERLAP\nMIN_DAYS\nCLOSED_DAY_PRODUCTION', category: 'validate' } },
    { data: { id: 'final_output', label: 'resmi\nFull_ORTools_Plan_*', category: 'final' } },
    { data: { id: 'e1', source: 'api', target: 'cleanup' } },
    { data: { id: 'e2', source: 'cleanup', target: 'load_inputs' } },
    { data: { id: 'e3', source: 'pd_talepler', target: 'load_inputs' } },
    { data: { id: 'e4', source: 'playground', target: 'load_inputs' } },
    { data: { id: 'e5', source: 'renk_plani', target: 'load_inputs' } },
    { data: { id: 'e6', source: 'line_limit', target: 'load_inputs' } },
    { data: { id: 'e7', source: 'routes', target: 'load_inputs' } },
    { data: { id: 'e8', source: 'theory', target: 'load_inputs' } },
    { data: { id: 'e9', source: 'load_inputs', target: 'runtime_state' } },
    { data: { id: 'e10', source: 'runtime_state', target: 'daily_lots' } },
    { data: { id: 'e11', source: 'runtime_state', target: 'schedule_all' } },
    { data: { id: 'e12', source: 'schedule_all', target: 'candidate_build' } },
    { data: { id: 'e13', source: 'candidate_build', target: 'shortage_calc' } },
    { data: { id: 'e14', source: 'shortage_calc', target: 'recovery' } },
    { data: { id: 'e15', source: 'recovery', target: 'swaps' } },
    { data: { id: 'e16', source: 'swaps', target: 'trims' } },
    { data: { id: 'e17', source: 'trims', target: 'reopt' } },
    { data: { id: 'e18', source: 'reopt', target: 'rebuild' } },
    { data: { id: 'e19', source: 'rebuild', target: 'gap_fill' } },
    { data: { id: 'e20', source: 'gap_fill', target: 'residual' } },
    { data: { id: 'e21', source: 'residual', target: 'refresh_ex' } },
    { data: { id: 'e22', source: 'refresh_ex', target: 'persist' } },
    { data: { id: 'e23', source: 'persist', target: 'write_jobs' } },
    { data: { id: 'e24', source: 'persist', target: 'write_balance' } },
    { data: { id: 'e25', source: 'persist', target: 'write_capacity' } },
    { data: { id: 'e26', source: 'write_jobs', target: 'validate' } },
    { data: { id: 'e27', source: 'write_balance', target: 'validate' } },
    { data: { id: 'e28', source: 'write_capacity', target: 'validate' } },
    { data: { id: 'e29', source: 'validate', target: 'rules' } },
    { data: { id: 'e30', source: 'validate', target: 'final_output' } },
    { data: { id: 'e31', source: 'daily_lots', target: 'write_jobs' } },
    { data: { id: 'e32', source: 'shortage_calc', target: 'write_balance' } }
  ];

  const cy = window.cytoscape({
    container: container,
    elements: elements,
    minZoom: 0.35,
    maxZoom: 2.6,
    wheelSensitivity: 0.18,
    boxSelectionEnabled: false,
    selectionType: 'single',
    style: [
      {
        selector: 'node',
        style: {
          shape: 'round-rectangle',
          label: 'data(label)',
          'text-wrap': 'wrap',
          'text-max-width': 176,
          'text-valign': 'center',
          'text-halign': 'center',
          'font-family': 'Sora, Manrope, sans-serif',
          'font-size': 13,
          'font-weight': 800,
          padding: '18px',
          width: 'label',
          height: 'label',
          'background-color': (ele) => categoryColors[ele.data('category')] || '#334155',
          'border-width': 1.5,
          'border-color': (ele) => categoryBorders[ele.data('category')] || '#cbd5e1',
          color: '#f8fafc',
          'text-outline-width': 0,
          'shadow-color': 'rgba(2,6,23,.36)',
          'shadow-opacity': 0.34,
          'shadow-blur': 24,
          'shadow-offset-y': 10
        }
      },
      {
        selector: 'edge',
        style: {
          'curve-style': 'bezier',
          width: 2.1,
          'line-color': '#64748b',
          'target-arrow-color': '#94a3b8',
          'target-arrow-shape': 'triangle',
          'arrow-scale': 0.95,
          opacity: 0.92
        }
      },
      {
        selector: '.dim',
        style: {
          opacity: 0.16
        }
      },
      {
        selector: '.search-hit',
        style: {
          'border-width': 3,
          'border-color': '#fde047',
          'shadow-color': 'rgba(250,204,21,.9)',
          'shadow-opacity': 0.42,
          'shadow-blur': 34
        }
      },
      {
        selector: ':selected',
        style: {
          'border-width': 3,
          'border-color': '#67e8f9',
          'shadow-color': 'rgba(34,211,238,.95)',
          'shadow-opacity': 0.42,
          'shadow-blur': 34
        }
      }
    ]
  });

  function updateDirectionBadge() {
    directionBadge.innerHTML = '<i class="fa-solid fa-compass"></i>YON: ' + directionCycle[directionIndex];
  }

  function layoutOptions(animate) {
    if (hasDagre) {
      return {
        name: 'dagre',
        rankDir: directionCycle[directionIndex],
        rankSep: 140,
        nodeSep: 84,
        edgeSep: 36,
        padding: 52,
        animate: animate,
        animationDuration: 420,
        fit: true
      };
    }
    return {
      name: 'breadthfirst',
      directed: true,
      roots: '#api',
      spacingFactor: 1.55,
      padding: 52,
      animate: animate,
      animationDuration: 420
    };
  }

  function runLayout(animate) {
    cy.layout(layoutOptions(animate)).run();
  }

  function listTitles(collection) {
    const titles = [];
    collection.toArray().forEach((ele) => {
      if (!ele.isNode()) return;
      const value = (nodeDetails[ele.id()] && nodeDetails[ele.id()].title) || ele.data('label') || ele.id();
      if (!titles.includes(value)) titles.push(value);
    });
    return titles.length ? titles.join(' / ') : 'Yok';
  }

  function renderNotes(notes) {
    detailList.innerHTML = '';
    notes.forEach((note) => {
      const item = document.createElement('li');
      item.textContent = note;
      detailList.appendChild(item);
    });
  }

  function renderDetail(nodeId) {
    const info = nodeDetails[nodeId];
    const node = cy.getElementById(nodeId);
    if (!info || !node.length) return;
    detailType.textContent = info.type;
    detailTitle.textContent = info.title;
    detailCopy.textContent = info.copy;
    detailUpstream.textContent = listTitles(node.incomers('node'));
    detailDownstream.textContent = listTitles(node.outgoers('node'));
    renderNotes(info.notes);
  }

  function resetView(showAll) {
    cy.elements().removeClass('dim search-hit');
    cy.$(':selected').unselect();
    if (showAll) {
      cy.animate({ fit: { eles: cy.elements(), padding: 56 }, duration: 320 });
    }
  }

  function focusNode(node, fitToNeighborhood) {
    if (!node || !node.length) return;
    resetView(false);
    node.select();
    renderDetail(node.id());
    const neighborhood = node.closedNeighborhood();
    cy.elements().not(neighborhood).addClass('dim');
    if (fitToNeighborhood) {
      cy.animate({ fit: { eles: neighborhood, padding: 98 }, duration: 420 });
    } else {
      cy.animate({ center: { eles: node }, duration: 260 });
    }
  }

  function showSearchEmpty(term) {
    detailType.textContent = 'Arama';
    detailTitle.textContent = 'Sonuc yok';
    detailCopy.textContent = '"' + term + '" icin diyagramda eslesen bir dugum bulunamadi.';
    detailUpstream.textContent = '-';
    detailDownstream.textContent = '-';
    renderNotes(['Farkli bir tablo, fonksiyon ya da validation kodu deneyebilirsin.']);
  }

  function applySearch(rawTerm) {
    const term = rawTerm.trim().toLowerCase();
    resetView(false);
    if (!term) {
      focusNode(cy.getElementById('api'), true);
      return;
    }

    const matches = cy.nodes().filter((node) => {
      const info = nodeDetails[node.id()] || {};
      const haystack = [
        node.data('label'),
        info.title,
        info.copy,
        (info.notes || []).join(' ')
      ].join(' ').toLowerCase();
      return haystack.includes(term);
    });

    if (!matches.length) {
      cy.elements().addClass('dim');
      showSearchEmpty(rawTerm);
      return;
    }

    cy.elements().addClass('dim');
    matches.removeClass('dim').addClass('search-hit');
    matches.connectedEdges().removeClass('dim');
    matches.closedNeighborhood().removeClass('dim');
    matches[0].select();
    renderDetail(matches[0].id());
    cy.animate({ fit: { eles: matches.closedNeighborhood(), padding: 90 }, duration: 420 });
  }

  cy.on('tap', 'node', (evt) => {
    focusNode(evt.target, true);
  });

  cy.on('tap', (evt) => {
    if (evt.target === cy) {
      searchInput.value = '';
      resetView(true);
      renderDetail('api');
    }
  });

  document.getElementById('flow-zoom-in').addEventListener('click', () => {
    cy.zoom({
      level: Math.min(cy.zoom() * 1.18, cy.maxZoom()),
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 }
    });
  });

  document.getElementById('flow-zoom-out').addEventListener('click', () => {
    cy.zoom({
      level: Math.max(cy.zoom() / 1.18, cy.minZoom()),
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 }
    });
  });

  document.getElementById('flow-fit').addEventListener('click', () => {
    searchInput.value = '';
    resetView(true);
    renderDetail('api');
  });

  document.getElementById('flow-center').addEventListener('click', () => {
    const target = cy.$(':selected').length ? cy.$(':selected') : cy.getElementById('api');
    cy.animate({ center: { eles: target }, duration: 260 });
  });

  document.getElementById('flow-rotate').addEventListener('click', () => {
    directionIndex = (directionIndex + 1) % directionCycle.length;
    updateDirectionBadge();
    runLayout(true);
  });

  document.getElementById('flow-fullscreen').addEventListener('click', () => {
    if (!document.fullscreenElement) {
      if (flowPanel.requestFullscreen) flowPanel.requestFullscreen();
      return;
    }
    if (document.exitFullscreen) document.exitFullscreen();
  });

  searchInput.addEventListener('input', (evt) => {
    applySearch(evt.target.value);
  });

  searchInput.addEventListener('keydown', (evt) => {
    if (evt.key === 'Escape') {
      evt.preventDefault();
      searchInput.value = '';
      resetView(true);
      renderDetail('api');
    }
  });

  document.addEventListener('fullscreenchange', () => {
    window.setTimeout(() => {
      cy.resize();
      cy.fit(cy.elements(), 56);
    }, 120);
  });

  window.addEventListener('resize', () => {
    cy.resize();
  });

  updateDirectionBadge();
  runLayout(false);
  window.setTimeout(() => {
    focusNode(cy.getElementById('api'), true);
  }, 50);
}());
