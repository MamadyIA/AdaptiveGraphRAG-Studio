'use strict';

(() => {
  const $ = id => document.getElementById(`ov-${id}`);
  const section = document.getElementById('resultats');
  const tabs = [...section.querySelectorAll('[data-result-tab]')];
  const d2 = {vector: 'Vector RAG', rerank: 'Reranking', graph: 'GraphRAG',
    budget_only: 'Budget seul', router_only: 'Routage seul', adaptive_d2: 'Adaptive D2'};
  const v2 = {V: 'V · Vectoriel', E: 'E · ET25', P: 'P · PPR',
    W: 'W · Recherche élargie', G: 'G · Exploration locale', 'G-noHub': 'G-noHub · Sans pénalité des hubs'};
  const d3 = {vector: 'Vector RAG', rerank: 'Reranking', graph: 'GraphRAG G1', d2: 'D2 G1', d3: 'D3 G1',
    unprotected_g1: 'Fusion D2 G1', unprotected_g5: 'Fusion D2 G5', d3_g5: 'D3 G5'};
  const mainD3 = Object.keys(d3).slice(0, 5);
  const integer = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 0});
  const decimal = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 3});
  const precise = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4, signDisplay: 'exceptZero'});
  const percent = new Intl.NumberFormat('fr-FR', {style: 'percent', maximumFractionDigits: 2});
  const validationPercent = new Intl.NumberFormat('fr-FR', {
    style: 'percent', minimumFractionDigits: 4, maximumFractionDigits: 4,
  });
  const inferenceMs = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 6});
  const average = nums => nums.reduce((a, b) => a + b, 0) / nums.length;
  const total = nums => nums.reduce((a, b) => a + b, 0);
  const median = nums => {
    const values = [...nums].sort((a, b) => a - b);
    const middle = Math.floor(values.length / 2);
    return values.length % 2 ? values[middle] : (values[middle - 1] + values[middle]) / 2;
  };
  const allScope = ({domain, label}) => domain === 'all' && label === 'all';
  const available = value => typeof value === 'number' && Number.isFinite(value);
  const html = (tag, text) => {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    return element;
  };

  function math(tag, ...contents) {
    const node = document.createElementNS('http://www.w3.org/1998/Math/MathML', tag);
    node.append(...contents);
    return node;
  }
  const symbol = name => math('mi', name);
  const number = value => math('mn', String(value));
  const op = value => math('mo', value);
  const expression = (...parts) => math('mrow', ...parts);
  const indexed = (name, index) => math('msub', symbol(name), typeof index === 'string' ? symbol(index) : number(index));
  const fraction = (top, bottom) => math('mfrac', top, bottom);
  const sum = (index = 'i', count = symbol('n')) =>
    math('munderover', op('∑'), expression(symbol(index), op('='), number(1)), count);
  const averageFormula = (result, observation, index = 'i', count = () => symbol('n')) =>
    expression(result, op('='), fraction(number(1), count()), sum(index, count()), observation);
  const meanOf = (result, observation, index = 'i') => averageFormula(symbol(result), indexed(observation, index), index);
  const totalOf = (result, observation) => expression(symbol(result), op('='), sum(), indexed(observation, 'i'));
  const termsOf = term => expression(symbol('T'), op('('), term, op(')'));
  const cardinality = term => expression(op('|'), term, op('|'));
  const tokensOf = kind => indexed('t', kind);
  const indicator = condition => expression(symbol('𝟙'), op('['), condition, op(']'));
  const f1ByClass = () => math('msub', symbol('F₁'), symbol('c'));
  const delta = () => expression(symbol('Δ'), op('='), fraction(number(1), symbol('n')), sum(),
    op('('), indexed('a', 'i'), op('−'), indexed('b', 'i'), op(')'));
  const ciQuantile = probability => expression(math('msub', symbol('Q'), number(probability)), op('('),
    math('msup', symbol('Δ'), op('∗')), op(')'));

  const formulas = {
    overlap: () => [
      expression(indexed('s', 'qj'), op('='),
        math('munder', op('max'), expression(symbol('p'), op('∈'), indexed('C', 'q'))),
        fraction(cardinality(expression(termsOf(indexed('e', 'qj')), op('∩'), termsOf(symbol('p')))),
          cardinality(termsOf(indexed('e', 'qj'))))),
      averageFormula(indexed('ETO', 'q'), indexed('s', 'qj'), 'j', () => indexed('m', 'q')),
      meanOf('ETO', 'ETO', 'q'),
    ],
    hit: () => [meanOf('SHR', 'H')],
    mrr: () => [expression(indexed('RR', 'i'), op('='), fraction(number(1), indexed('r', 'i'))), meanOf('MRR', 'RR')],
    rouge: () => [
      expression(indexed('L', 'i'), op('='), fraction(
        expression(number(2), op('×'), indexed('LCS', 'i')),
        expression(cardinality(indexed('a', 'i')), op('+'), cardinality(indexed('r', 'i'))))),
      meanOf('ROUGE-L', 'L'),
    ],
    citation: () => [meanOf('C', 'c')],
    invalid: () => [meanOf('I', 'v')],
    input: () => [averageFormula(math('mover', tokensOf('entrée'), op('¯')), tokensOf('entrée,i'))],
    output: () => [averageFormula(math('mover', tokensOf('sortie'), op('¯')), tokensOf('sortie,i'))],
    total: () => [averageFormula(math('mover', tokensOf('total'), op('¯')),
      expression(op('('), tokensOf('entrée,i'), op('+'), tokensOf('sortie,i'), op(')')))],
    latency: () => [expression(symbol('L'), op('='), math('mtext', 'médiane'), op('('),
      indexed('t', 1), op(','), op('…'), op(','), indexed('t', 'n'), op(')'))],
    llm: () => [totalOf('A', 'a')],
    classifier: () => [totalOf('A', 'a')],
    embedding: () => [totalOf('A', 'a')],
    reranker: () => [totalOf('A', 'a')],
    scorer: () => [totalOf('A', 'a')],
    accuracy: () => [averageFormula(symbol('Accuracy'),
      indicator(expression(indexed('ŷ', 'i'), op('='), indexed('y', 'i'))))],
    f1: () => [
      expression(f1ByClass(), op('='), fraction(expression(number(2), op('×'), indexed('P', 'c'), op('×'), indexed('R', 'c')),
        expression(indexed('P', 'c'), op('+'), indexed('R', 'c')))),
      averageFormula(symbol('Macro-F1'), f1ByClass(), 'c', () => symbol('K')),
    ],
    inference: () => [averageFormula(math('mover', symbol('t'), op('¯')), indexed('t', 'i'))],
    tradeoff: () => [meanOf('x', 't'), meanOf('y', 'ETO')],
  };

  function displayFormula(lines, legend) {
    const block = html('dd');
    block.className = 'ov-formula';
    for (const line of lines) {
      const display = math('math', line);
      display.setAttribute('display', 'block');
      const scroll = html('div');
      scroll.className = 'ov-formula-line';
      scroll.append(display);
      block.append(scroll);
    }
    block.append(html('p', legend));
    return block;
  }

  // x is an observation; n always counts finite values for the selected metric.
  const metrics = {
    overlap: ['Evidence Term Overlap', '%', 'Couverture lexicale des preuves de référence dans le contexte rendu.',
      'Pour la question q, C désigne le contexte rendu et m le nombre de preuves utilisables. T extrait les termes distincts. Le score s retient le meilleur passage pour chaque preuve e. Le résultat global est la moyenne des n questions évaluées.',
      'Un score élevé indique davantage de mots de référence retrouvés, sans établir la qualité de la réponse.'],
    hit: ['Source Hit Rate', '%', 'Part des questions dont le document attendu figure dans les passages rendus.',
      'H vaut 1 si le document attendu est présent dans le contexte de la question i, et 0 sinon. n compte les questions évaluées.',
      'Une mention du document suffit pour compter un succès.'],
    mrr: ['MRR documentaire', '%', 'Rang réciproque moyen du premier passage provenant du document attendu.',
      'r est le rang du premier passage issu du document attendu. Le rang réciproque vaut 0 si ce document est absent. n compte les questions évaluées.',
      'Un document trouvé plus tôt dans le contexte augmente le score.'],
    rouge: ['ROUGE-L', '%', 'Similarité lexicale entre la réponse générée et la réponse de référence, après retrait des citations.',
      'Pour chaque question i, a est la réponse générée et r la réponse de référence. Les longueurs et la sous-séquence commune sont mesurées en mots normalisés. n compte les réponses évaluées.',
      'LCS est la longueur de la plus longue sous-séquence commune de mots. Le score décrit une similarité textuelle.'],
    citation: ['Réponses avec citations', '%', 'Part des réponses comportant au moins un identifiant de citation reconnu.',
      'c vaut 1 si la réponse i contient au moins une citation, et 0 sinon. n compte les réponses évaluées.',
      'Une citation peut être présente avec un identifiant invalide.'],
    invalid: ['Réponses avec citations invalides', '%', 'Part des réponses citant au moins un identifiant absent du contexte rendu.',
      'v vaut 1 si la réponse i cite au moins un identifiant absent du contexte, et 0 sinon. n compte les réponses évaluées.',
      'La validité porte sur l’identifiant de source.'],
    input: ['Tokens d’entrée', 'tokens', 'Taille moyenne du prompt rendu dans la campagne sélectionnée.',
      'Pour chaque observation i, t est le nombre de tokens du prompt rendu. n compte les prompts mesurés.',
      'Un écart reflète la quantité de texte envoyée, selon le tokenizer de la campagne.'],
    output: ['Tokens de sortie', 'tokens', 'Longueur moyenne de la réponse générée, mesurée en tokens.',
      'Pour chaque observation i, t est le nombre de tokens générés. n compte les réponses mesurées.',
      'La longueur de sortie dépend notamment du plafond et de l’arrêt du modèle.'],
    total: ['Tokens totaux', 'tokens', 'Taille moyenne du prompt et de la réponse générée.',
      'On additionne les tokens du prompt et ceux de la réponse pour chacune des n observations, puis on fait la moyenne.',
      'Le total décrit le volume traité par le modèle de génération.'],
    latency: ['Latence médiane', 's', 'Durée médiane du traitement mesuré pour la campagne et l’étape sélectionnées.',
      'Chaque t représente une durée mesurée. n compte les durées disponibles.',
      'Les durées dépendent de l’étape mesurée et des conditions d’exécution.'],
    llm: ['Appels au modèle de génération', 'appels', 'Somme des appels LLM enregistrés pour le périmètre sélectionné.',
      'a est le nombre d’appels LLM enregistrés pour l’observation i. n compte les observations documentées.',
      'Le compteur distingue l’activité du modèle du nombre de réponses évaluées.'],
    classifier: ['Appels au classificateur', 'appels', 'Appels au classificateur attribués à un bras D3.',
      'a est le nombre d’appels au classificateur attribués à l’observation i. n compte les observations documentées.',
      'La mesure indique combien de fois le classificateur a été sollicité.'],
    embedding: ['Appels au modèle d’embedding', 'appels', 'Encodages attribués à un bras D3.',
      'a est le nombre d’appels d’encodage attribués à l’observation i. n compte les observations documentées.',
      'Le protocole peut réutiliser un encodage partagé entre bras.'],
    reranker: ['Appels au reclassement', 'appels', 'Appels de reclassement attribués à un bras D3.',
      'a est le nombre d’appels de reclassement attribués à l’observation i. n compte les observations documentées.',
      'Les contextes de reranking rejoués comptent dans cette attribution.'],
    scorer: ['Appels au scoreur V2', 'appels', 'Appels au scoreur de pertinence enregistrés lors de la sélection adaptative.',
      'a est le nombre d’appels démarrés pour l’observation i. n compte les lignes qui consignent ce compteur.',
      'Le scoreur V2 évalue la pertinence des passages candidats.'],
    accuracy: ['Accuracy', '%', 'Part des questions de validation classées dans la bonne catégorie.',
      'On compte 1 lorsque la classe prédite correspond à la classe de référence, et 0 sinon. n compte les questions de validation.',
      'La baseline majoritaire prédit la classe majoritaire pour toutes les questions.'],
    f1: ['Macro-F1', '%', 'Moyenne des F1 calculés séparément pour les quatre catégories.',
      'P et R sont la précision et le rappel de la classe c. K désigne les quatre catégories de questions.',
      'Chaque catégorie pèse autant dans ce score, quelle que soit sa fréquence.'],
    inference: ['Temps d’inférence par question', 'ms', 'Durée moyenne d’inférence du classificateur pendant la validation historique.',
      't est le temps d’inférence pour une question, en millisecondes. La moyenne porte sur les n questions de validation.',
      'La mesure porte sur le classificateur et dépend des conditions de mesure historiques.'],
    tradeoff: ['Recouvrement et tokens d’entrée', '', 'Position de chaque configuration selon son recouvrement moyen et ses tokens d’entrée moyens.',
      'x résume les tokens d’entrée. y résume le recouvrement. Chaque axe utilise le nombre de valeurs disponibles pour sa mesure.',
      'Une position vers le haut et la gauche combine davantage de recouvrement et moins de tokens.'],
  };
  const ablationMetrics = {
    d2: {overlap: 'evidence_term_overlap', hit: 'source_hit', mrr: 'source_rr', rouge: 'rouge_l_local',
      input: 'input_tokens', total: 'total_tokens'},
    v2: {overlap: 'lexical_rendered'},
    d3: {overlap: 'lexical_delta', input: 'mean_input_token_delta'},
  };
  const d2Fields = {overlap: 'evidence_term_overlap', hit: 'source_hit', mrr: 'source_rr',
    rouge: 'rouge_l_local', citation: 'has_citation', invalid: 'has_invalid_citation',
    input: 'input_tokens', output: 'output_tokens', total: 'total_tokens'};
  const cache = new Map();
  let tab = 'retrieval';
  let experimentMetric;
  let validationMetric = 'accuracy';
  let active = null;
  let request = 0;

  function read(path) {
    if (!cache.has(path)) {
      cache.set(path, fetch(path).then(async response => {
        if (!response.ok) throw new Error(path);
        return response.json();
      }).catch(error => { cache.delete(path); throw error; }));
    }
    return cache.get(path);
  }
  function settings() {
    if (tab === 'classification') return {tab};
    const campaign = $('campaign').value;
    const stage = tab === 'generation' || (campaign === 'd3' && tab === 'efficiency' && $('result-stage').value === 'generation')
      ? 'generation' : 'retrieval';
    return {campaign, domain: $('domain').value, label: $('category').value, stage, tab};
  }
  function metricList(s) {
    if (s.tab === 'retrieval') return ['overlap', 'hit', 'mrr', 'tradeoff'];
    if (s.tab === 'generation') return ['rouge', 'citation', 'invalid'];
    if (s.tab === 'classification') return ['accuracy', 'f1', 'inference'];
    if (s.tab === 'statistics') return Object.keys(ablationMetrics[s.campaign]);
    const base = ['input', 'output', 'total', 'latency', 'llm'];
    if (s.campaign === 'v2') return [...base, 'scorer'];
    return s.campaign === 'd3' && s.stage === 'retrieval' ? [...base, 'classifier', 'embedding', 'reranker'] : base;
  }
  function filtered(rows, s) {
    return rows.filter(row => (s.domain === 'all' || row.domain === s.domain)
      && (s.label === 'all' || (row.category ?? row.label) === s.label));
  }
  function query(s) {
    const params = new URLSearchParams();
    if (s.domain !== 'all') params.set('domain', s.domain);
    if (s.label !== 'all') params.set('label', s.label);
    return params.toString() ? `?${params}` : '';
  }
  function empty(name) { return {name, n: 0, value: null}; }
  function value(name, measure, n) { return available(measure) && n ? {name, value: measure, n} : empty(name); }
  function fromRows(name, rows, field, aggregate = average) {
    if (field == null) return empty(name);
    const get = typeof field === 'function' ? field : row => row[field];
    const values = rows.map(get).filter(available);
    return values.length ? value(name, aggregate(values), values.length) : empty(name);
  }
  function format(value, unit) {
    if (!available(value)) return 'N/A';
    if (unit === '%') return percent.format(value);
    if (unit === 'pts') return `${precise.format(value)} pts`;
    return `${decimal.format(value)}${unit ? ` ${unit}` : ''}`;
  }
  const size = (n, unit) => `${integer.format(n)} ${unit}`;
  const fullD3 = () => $('result-view').value === 'all';

  async function getData(s) {
    if (s.tab === 'classification') return {validation: (await read('/api/overview/method')).classification};
    if (s.campaign === 'd2') return {d2: await read(`/api/dashboard/scope${query(s)}`)};
    if (s.campaign === 'v2') {
      const archive = await read('/api/v2/archive');
      return {v2: archive, rows: filtered(archive.rows, s)};
    }
    const rows = read('/api/d3/observations');
    const summary = read('/api/d3/results');
    const extra = s.tab === 'statistics' ? read(`/api/d3/contrasts${query(s)}`)
      : s.stage === 'generation' ? read('/api/d3/generation-results') : Promise.resolve(null);
    const [observations, aggregates, measured] = await Promise.allSettled([rows, summary, extra]);
    const result = {rows: observations.status === 'fulfilled' ? filtered(observations.value, s) : null,
      summary: aggregates.value, missing: measured.status === 'rejected'};
    if (s.tab === 'statistics') result.contrasts = measured.value;
    else if (s.stage === 'generation') result.generations = filtered(measured.value ?? [], s);
    return result;
  }

  function measures(s, data, key) {
    if (s.campaign === 'd2') {
      const field = d2Fields[key];
      const rows = Object.entries(d2).map(([id, name]) => {
        const arm = data.d2?.systems.find(row => row.system === id);
        const measure = arm?.[field];
        return value(name, available(measure) && metrics[key][1] === '%' ? measure / 100 : measure, arm?.questions);
      });
      const jobs = data.d2?.generation_jobs;
      if (key === 'latency') rows.push(value('Tâches distinctes · tous bras D2', jobs?.latency_median_s, jobs?.latency_n));
      if (key === 'llm') rows.push(value('Tâches distinctes · tous bras D2', jobs?.n, jobs?.n));
      return rows;
    }
    if (s.campaign === 'v2') {
      const fields = {overlap: 'lexical_rendered', input: 'tokens', latency: 'ms', scorer: 'scorer_calls'};
      return Object.entries(v2).map(([arm, name]) =>
        fromRows(name, (data.rows ?? []).filter(row => row.arm === arm), fields[key],
          key === 'latency' ? median : key === 'scorer' ? total : average));
    }
    if (s.stage === 'generation') {
      const fields = {rouge: 'rouge_l', input: 'input_tokens', output: 'output_tokens', total: 'total_tokens',
        latency: 'generation_s', llm: 'llm_calls',
        citation: row => Number(row.has_citation), invalid: row => Number(row.has_invalid_citation)};
      return mainD3.map(arm => fromRows(d3[arm], (data.generations ?? []).filter(row => row.arm === arm),
        fields[key], key === 'latency' ? median : key === 'llm' ? total : average));
    }
    const fields = {overlap: 'evidence_term_overlap', hit: 'source_hit', mrr: 'source_rr',
      input: 'prompt_tokens', latency: 'latency_s'};
    const armIds = fullD3() ? Object.keys(d3) : mainD3;
    return armIds.map(arm => {
      if (data.rows) {
        const field = fields[key] ?? (['llm', 'embedding', 'classifier', 'reranker'].includes(key)
          ? row => row.model_calls?.[key] : null);
        const sum = typeof field === 'function';
        return fromRows(d3[arm], data.rows.filter(row => row.arm === arm), field,
          key === 'latency' ? median : sum ? total : average);
      }
      const entry = allScope(s) ? data.summary?.arms[arm] : null;
      if (!entry) return empty(d3[arm]);
      if (key === 'latency') return value(d3[arm], entry.latency_median_s, entry.latency_n);
      return value(d3[arm], fields[key] ? entry[fields[key]] : entry.model_calls[key], entry.n);
    });
  }

  function contrasts(s, data, key) {
    if (s.campaign === 'd2') {
      return (data.d2?.paired ?? []).filter(row => row.metric === ablationMetrics.d2[key]).map(row => ({
        ...value(`Adaptive D2 − ${d2[row.baseline]}`, row.delta, row.n), low: row.ci_low, high: row.ci_high,
        extra: `${row.higher} / ${row.equal} / ${row.lower}`,
      }));
    }
    if (s.campaign === 'd3') {
      return (data.contrasts ?? []).map(row => ({
        ...value(`${d3[row.experiment]} − ${d3[row.reference]}`, row[ablationMetrics.d3[key]],
          key === 'overlap' ? row.lexical_n : row.n),
        extra: row.n ? integer.format(row.rendered_set_changed) : 'N/A',
      })).map(row => key === 'overlap' && row.n ? {...row, value: row.value * 100} : row);
    }
    const byArm = new Map(Object.keys(v2).map(arm => [arm, new Map((data.rows ?? [])
      .filter(row => row.arm === arm).map(row => [row.alias, row]))]));
    return (data.v2?.summary.contrasts ?? []).filter(row => row.scope === 'all' || row.scope === 'eligible')
      .map(row => {
        const [experiment, reference] = row.contrast.split(' minus ');
        const name = `${experiment} − ${reference}${row.scope === 'eligible' ? ' · cas autorisés' : ''}`;
        const differences = [];
        for (const [alias, a] of byArm.get(experiment)) {
          if (row.scope === 'eligible' && !byArm.get('G').get(alias)?.eligible) continue;
          const b = byArm.get(reference).get(alias);
          if (available(a.lexical_rendered) && available(b?.lexical_rendered)) {
            differences.push(a.lexical_rendered - b.lexical_rendered);
          }
        }
        const n = differences.length;
        const gain = differences.filter(entry => entry > 1e-12).length;
        const loss = differences.filter(entry => entry < -1e-12).length;
        return {...value(name, n ? average(differences) * 100 : null, n),
          extra: n ? `${gain} / ${n - gain - loss} / ${loss}` : 'N/A'};
      });
  }

  function describe(s, key) {
    const target = $('metric-definition');
    let [name, , definition, legend, reading] = metrics[key];
    let lines = formulas[key]();
    if (s.campaign === 'v2' && key === 'overlap') {
      name = 'Evidence Term Overlap · proxy V2';
      reading = 'L’archive V2 utilise des ensembles de mots normalisés par NFKC et casse uniforme. D2 et D3 appliquent leur protocole avec exclusion des mots vides.';
    }
    if (s.campaign === 'd2' && key === 'llm') {
      definition = 'Nombre de tâches de génération distinctes dans le périmètre D2.';
      lines = [expression(symbol('A'), op('='), cardinality(symbol('J')))];
      legend = 'J est l’ensemble des identifiants de tâche de génération dans le périmètre.';
      reading = 'Des bras ayant le même prompt partagent une tâche de génération. Ce compte porte sur tous les bras du filtre.';
    }
    if (s.campaign === 'd3' && key === 'latency' && s.stage === 'retrieval') {
      reading = 'Temps réattribué après mutualisation des calculs. Les observations dont le reranking a été rejoué n’ont pas de durée comparable archivée.';
    }
    if (s.tab === 'statistics') {
      name = `Écart apparié · ${name}`;
      definition = `Variation de la métrique entre deux configurations sur les mêmes questions. ${definition}`;
      lines = [delta()];
      legend = 'Pour chaque paire i, a est la valeur du bras étudié et b celle du bras de référence. n compte les paires valides.';
      reading = 'Un écart positif signifie une valeur plus élevée pour le bras étudié. '
        + (s.campaign === 'd2' ? 'Les IC à 95 % proviennent du bootstrap percentile stratifié du Studio historique.'
          : 'Les archives de cette campagne fournissent des écarts descriptifs.');
    }
    const definitions = html('dl');
    definitions.append(html('dt', 'Définition'), html('dd', definition),
      html('dt', 'Formule'), displayFormula(lines, legend),
      html('dt', 'Interprétation'), html('dd', reading));
    if (s.tab === 'statistics' && s.campaign === 'd2') {
      definitions.append(html('dt', 'Intervalle de confiance à 95 %'),
        displayFormula([expression(math('msub', symbol('IC'), math('mtext', '95 %')), op('='),
          op('['), ciQuantile('0,025'), op(','), ciQuantile('0,975'), op(']'))],
        'Δ* désigne les écarts moyens issus des 20 000 rééchantillonnages des questions appariées, stratifiés par corpus et catégorie.'));
    }
    target.replaceChildren(html('h3', name), definitions);
  }

  function labelScope(s, data) {
    if (s.tab === 'classification') {
      const n = data.validation?.find(row => row.model === 'tfidf_logreg')?.n;
      $('result-scope').textContent = `Validation historique du classificateur · ${available(n) ? size(n, 'questions') : 'N/A'}`;
      return;
    }
    if (s.campaign === 'd2') {
      const n = data.d2?.scope?.questions;
      $('result-scope').textContent = `D2 · Qwen2.5-7B · ${n == null ? 'N/A' : size(n, 'questions sur 80')} · six configurations`;
    } else if (s.campaign === 'v2') {
      const n = new Set(data.rows?.map(row => row.alias)).size;
      $('result-scope').textContent = `V2 · Récupération exploratoire · ${data.rows ? size(n, 'questions sur 46') : 'N/A'} · six configurations`;
    } else if (s.stage === 'generation') {
      const n = new Set(data.generations?.map(row => row.case)).size;
      $('result-scope').textContent = `D3 · Pilote CPU Qwen2.5-1.5B GGUF · ${data.missing ? 'N/A' : size(n, 'cas du pilote dans ce filtre')} · cinq configurations · plafond 128 tokens`;
    } else {
      const n = data.rows ? new Set(data.rows.map(row => row.case)).size : allScope(s) ? data.summary?.cases.length : null;
      $('result-scope').textContent = `D3 · Récupération · ${n == null ? 'N/A' : size(n, 'questions sur 46')} · huit configurations`;
    }
  }
  function note(s, data) {
    if (data.failed || data.missing) return 'Les mesures demandées sont indisponibles pour ce périmètre.';
    if (s.tab === 'statistics') {
      if (s.campaign === 'd2') return 'Les comparaisons Budget seul et Routage seul sont les ablations historiques. Les intervalles sont descriptifs.';
      if (s.campaign === 'd3') return 'Les contrôles de fusion, de protection et de graphe portent sur les routes GraphRAG. Les deux comparaisons référencées à D2 couvrent toutes les routes.';
      return 'Les cas autorisés forment le sous-ensemble pour lequel V2 permet l’exploration. Les intervalles sont N/A.';
    }
    if (s.tab === 'classification') return '';
    if (s.campaign === 'd2' && s.tab === 'efficiency') return 'Les générations sont dédupliquées par tâche. Les durées et appels par configuration sont N/A.';
    if (s.campaign === 'v2' && s.tab === 'generation') return 'La campagne V2 porte sur la récupération. Les mesures de génération sont N/A.';
    if (s.campaign === 'd3' && s.stage === 'generation') return 'Le pilote archivé contient un seul cas complet apparié, en Novel et en synthèse contextuelle.';
    if (s.campaign === 'd3' && !data.rows) return data.summary
      ? 'Les données détaillées D3 sont indisponibles. Les agrégats globaux archivés restent consultables.'
      : 'Les archives de récupération D3 sont indisponibles.';
    return '';
  }

  function table(rows, headers, cells) {
    const header = html('tr');
    for (const name of headers) {
      const th = html('th', name);
      th.scope = 'col';
      header.append(th);
    }
    $('results-head').replaceChildren(header);
    $('results-body').replaceChildren(...rows.map((row, i) => {
      const entry = html('tr');
      entry.dataset.resultRow = i;
      const title = html('th', row.name);
      title.scope = 'row';
      entry.append(title, ...cells(row).map(text => html('td', text)));
      return entry;
    }));
  }
  function selectRow(index) {
    for (const row of $('results-body').rows) row.classList.toggle('ov-result-selected', Number(row.dataset.resultRow) === index);
    for (const button of $('results-plot').querySelectorAll('button')) {
      button.setAttribute('aria-pressed', String(Number(button.dataset.resultIndex) === index));
    }
  }
  function chartButton(text, index) {
    const button = html('button', text);
    button.type = 'button';
    button.dataset.resultIndex = index;
    button.setAttribute('aria-pressed', 'false');
    button.addEventListener('click', () => selectRow(index));
    return button;
  }
  function bars(rows, unit, display = measure => format(measure, unit)) {
    const target = $('results-plot');
    if (rows.every(row => !row.n)) {
      target.replaceChildren(html('p', 'N/A · aucune observation pour cette métrique.'));
      return;
    }
    const max = unit === '%' ? 1 : Math.max(...rows.filter(row => row.n).map(row => row.value)) || 1;
    target.replaceChildren(...rows.map((row, i) => {
      const line = html('div');
      line.className = 'ov-bar';
      const graphic = row.n ? html('meter') : html('span', '—');
      if (row.n) {
        graphic.min = 0;
        graphic.max = max;
        graphic.value = row.value;
        graphic.setAttribute('aria-label', `${row.name} · ${display(row.value)}`);
      }
      line.append(chartButton(row.name, i), graphic, html('strong', display(row.value)));
      return line;
    }));
  }
  function plot(rows, unit, scatter = false) {
    const target = $('results-plot');
    const valid = rows.map((row, index) => ({...row, index})).filter(row => row.n && (!scatter || row.x.n));
    if (!valid.length) {
      target.replaceChildren(html('p', 'N/A · aucune observation disponible.'));
      return;
    }
    const canvas = html('canvas');
    canvas.width = 720;
    canvas.height = scatter ? 280 : 76 + valid.length * 38;
    canvas.setAttribute('aria-label', scatter ? 'Recouvrement selon les tokens d’entrée. Valeurs dans le tableau.'
      : 'Écarts et intervalles lorsque disponibles. Valeurs dans le tableau.');
    const choices = html('div');
    choices.className = 'ov-plot-keys';
    for (const row of valid) choices.append(chartButton(`${row.index + 1} · ${row.name}`, row.index));
    target.replaceChildren(canvas, choices);
    const ctx = canvas.getContext('2d');
    const styles = getComputedStyle(document.documentElement);
    const axis = scatter ? Math.max(1, ...valid.map(row => row.x.value)) * 1.08 : Math.max(.001, ...valid
      .flatMap(row => [row.low, row.high, row.value]).filter(available).map(Math.abs)) * 1.12;
    const x = number => scatter ? 64 + number / axis * 590 : 356 + number / axis * 290;
    ctx.font = '16px system-ui';
    ctx.fillStyle = styles.getPropertyValue('--stu-muted');
    ctx.strokeStyle = styles.getPropertyValue('--stu-control-border');
    ctx.beginPath();
    ctx.moveTo(scatter ? 64 : x(0), 15);
    ctx.lineTo(scatter ? 64 : x(0), canvas.height - 36);
    if (scatter) ctx.lineTo(654, canvas.height - 36);
    ctx.stroke();
    if (scatter) {
      ctx.fillText('100 %', 8, 27);
      ctx.fillText('0', 54, canvas.height - 12);
      ctx.fillText(format(axis, 'tokens'), 537, canvas.height - 12);
    } else {
      ctx.fillText(format(-axis, unit), 65, canvas.height - 10);
      ctx.fillText('0', x(0) - 4, canvas.height - 10);
      ctx.textAlign = 'right';
      ctx.fillText(format(axis, unit), 661, canvas.height - 10);
      ctx.textAlign = 'left';
    }
    valid.forEach((row, i) => {
      const y = scatter ? canvas.height - 36 - row.value * (canvas.height - 62) : 38 + i * 38;
      const point = x(scatter ? row.x.value : row.value);
      ctx.strokeStyle = ctx.fillStyle = styles.getPropertyValue(`--stu-series-${row.index % 6}`);
      ctx.lineWidth = 2;
      if (!scatter) {
        const left = available(row.low) ? x(row.low) : x(0);
        const right = available(row.high) ? x(row.high) : point;
        ctx.beginPath();
        ctx.moveTo(left, y);
        ctx.lineTo(right, y);
        if (available(row.low)) {
          for (const end of [left, right]) { ctx.moveTo(end, y - 5); ctx.lineTo(end, y + 5); }
        }
        ctx.stroke();
      }
      ctx.beginPath();
      ctx.arc(point, y, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = styles.getPropertyValue('--stu-ink');
      ctx.fillText(String(row.index + 1), scatter ? Math.min(point + 9, 683) : 24, y + 5);
    });
  }

  function caseDelta() {
    const id = $('result-case').value;
    const rows = active?.data.rows;
    const a = rows?.find(row => row.case === id && row.arm === 'd2');
    const b = rows?.find(row => row.case === id && row.arm === 'd3');
    $('open-case').disabled = !(a && b);
    $('case-delta').textContent = a && b && available(a.evidence_term_overlap) && available(b.evidence_term_overlap)
      ? `D3 − D2 · ${format(100 * (b.evidence_term_overlap - a.evidence_term_overlap), 'pts')} · ${format(b.prompt_tokens - a.prompt_tokens, 'tokens')}` : '';
  }
  function traceCases(s, data) {
    $('result-trace').hidden = s.campaign !== 'd3' || !data.rows?.length || s.stage === 'generation' || s.tab === 'classification';
    const current = $('result-case').value;
    const cases = (data.rows ?? []).filter(row => row.arm === 'd3').map(row => new Option(row.case, row.case));
    $('result-case').replaceChildren(...cases);
    if (cases.some(option => option.value === current)) $('result-case').value = current;
    caseDelta();
  }

  function classification(data, key) {
    const models = [
      ['tfidf_logreg', 'TF-IDF + régression logistique'],
      ['majority', 'Baseline majoritaire'],
    ].map(([id, name]) => ({name, ...data.validation?.find(row => row.model === id)}));
    const showPercent = score => available(score) ? validationPercent.format(score) : 'N/A';
    const showTime = ms => available(ms) ? `${inferenceMs.format(ms)} ms` : 'N/A';
    const field = {accuracy: 'accuracy', f1: 'macro_f1', inference: 'inference_ms_per_question'}[key];
    $('results-count').textContent = 'Résultats du lot de validation historique';
    table(models, ['Modèle', 'Accuracy', 'Macro-F1', 'Questions de validation', 'Inférence par question'], row => [
      showPercent(row.accuracy), showPercent(row.macro_f1), available(row.n) ? integer.format(row.n) : 'N/A',
      showTime(row.inference_ms_per_question),
    ]);
    bars(models.map(row => value(row.name, row[field], row.n)), metrics[key][1], key === 'inference' ? showTime : showPercent);
  }

  function render() {
    if (!active) return;
    const {state: s, data} = active;
    const key = $('result-chart').value;
    if (!key) return;
    describe(s, key);
    labelScope(s, data);
    $('result-note').textContent = note(s, data);
    if (s.tab === 'classification') {
      classification(data, key);
      return;
    }
    traceCases(s, data);
    let unit = metrics[key][1];
    if (key === 'latency' && s.campaign === 'v2') unit = 'ms';
    if (s.tab === 'statistics') {
      const rows = contrasts(s, data, key);
      const deltaUnit = unit === '%' ? 'pts' : unit;
      $('results-count').textContent = 'Écarts et nombre de paires valides';
      const extra = s.campaign === 'd3' ? 'Ensembles de passages modifiés' : 'Hausse / égalité / baisse';
      table(rows, ['Comparaison appariée', 'Écart', 'Paires valides', 'IC à 95 %', extra], row => [
        format(row.value, deltaUnit), integer.format(row.n),
        available(row.low) && available(row.high) ? `[${format(row.low, deltaUnit)} · ${format(row.high, deltaUnit)}]` : 'N/A',
        row.extra ?? 'N/A',
      ]);
      plot(rows, deltaUnit);
    } else if (key === 'tradeoff') {
      const tokens = measures(s, data, 'input');
      const rows = measures(s, data, 'overlap').map((row, index) => ({...row, x: tokens[index]}));
      $('results-count').textContent = 'Valeurs et effectifs des deux axes';
      table(rows, ['Configuration', 'Recouvrement', 'n recouvrement', 'Tokens d’entrée', 'n tokens'], row => [
        format(row.value, '%'), row.n, format(row.x.value, 'tokens'), row.x.n,
      ]);
      plot(rows, '%', true);
    } else {
      const rows = measures(s, data, key);
      $('results-count').textContent = 'Valeurs et observations utilisées pour chaque configuration';
      table(rows, ['Configuration', 'Valeur', 'Observations utilisées'], row => [format(row.value, unit), integer.format(row.n)]);
      bars(rows, unit);
    }
  }

  async function load() {
    const s = settings();
    const current = ++request;
    const list = metricList(s);
    const metric = s.tab === 'classification' ? validationMetric : experimentMetric;
    $('result-chart').replaceChildren(...list.map(key => new Option(metrics[key][0], key)));
    if (list.includes(metric)) $('result-chart').value = metric;
    $('campaign-filters').hidden = s.tab === 'classification';
    $('results-intro').hidden = s.tab === 'classification';
    $('result-stage-label').hidden = s.campaign !== 'd3' || s.tab !== 'efficiency';
    $('result-view-label').hidden = s.campaign !== 'd3' || s.stage !== 'retrieval' || !['retrieval','efficiency'].includes(s.tab);
    $('result-scope').textContent = 'Chargement du périmètre…';
    $('result-panel').setAttribute('aria-busy','true');
    active = null;
    for (const id of ['results-head', 'results-body', 'results-plot', 'metric-definition', 'result-note', 'results-count']) $(id).replaceChildren();
    $('result-trace').hidden = true;
    let data;
    try { data = await getData(s); } catch { data = {failed: true}; }
    if (current !== request) return;
    active = {state: s, data};
    $('result-panel').removeAttribute('aria-busy');
    render();
  }
  function useTab(button) {
    tab = button.dataset.resultTab;
    for (const other of tabs) {
      other.setAttribute('aria-selected', String(other === button));
      other.tabIndex = other === button ? 0 : -1;
    }
    $('result-panel').setAttribute('aria-labelledby', button.id);
    load();
  }
  tabs.forEach((button, index) => {
    button.addEventListener('click', () => useTab(button));
    button.addEventListener('keydown', event => {
      const keys = {ArrowRight: (index + 1) % tabs.length, ArrowLeft: (index + tabs.length - 1) % tabs.length,
        Home: 0, End: tabs.length - 1};
      if (!(event.key in keys)) return;
      event.preventDefault();
      const next = tabs[keys[event.key]];
      next.focus();
      useTab(next);
    });
  });
  for (const id of ['campaign', 'domain', 'category', 'result-stage']) {
    $(id).addEventListener('change', () => { if (tab !== 'classification') load(); });
  }
  $('result-chart').addEventListener('change', () => {
    if (tab === 'classification') validationMetric = $('result-chart').value;
    else experimentMetric = $('result-chart').value;
    render();
  });
  $('result-view').addEventListener('change', render);
  $('result-case').addEventListener('change', caseDelta);
  $('open-case').addEventListener('click', () => {
    location.hash = 'demonstration';
    window.dispatchEvent(new CustomEvent('overview:d3-case', {detail: {case: $('result-case').value}}));
  });
  new MutationObserver(() => { if (!section.hidden) load(); }).observe(section, {attributes: true, attributeFilter: ['hidden']});
  new MutationObserver(() => { if (!section.hidden) render(); }).observe(document.documentElement,
    {attributes: true, attributeFilter: ['data-theme']});
  if (!section.hidden) load();
})();
