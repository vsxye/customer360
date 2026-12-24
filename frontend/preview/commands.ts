import type { UiAction } from '../src/services/bankingWorkbenchApi';

type Dict = Record<string, string>;
type Active = {
  title: string;
  id: string;
  tile_id?: string;
  metric_id?: string;
};
type Style = {
  colors: Dict;
  terms: Dict;
  presets: Record<string, string[]>;
  targets: [string, string[]][];
};
const sections: Dict = {
  home: 'customer-360',
  'customer 360': 'customer-360',
  customer360: 'customer-360',
  c360: 'customer-360',
  rm: 'rm',
  'relationship manager': 'rm',
  ceo: 'ceo',
  executive: 'ceo',
  cfo: 'cfo',
  finance: 'cfo',
  treasury: 'cfo',
  marketing: 'marketing',
  mkt: 'marketing',
  credit: 'credit',
  'head of business': 'head-of-business',
  hob: 'head-of-business',
  agency: 'agency-banking',
  branch: 'agency-banking',
  'branch agency': 'agency-banking',
  'agency banking': 'agency-banking',
  agb: 'agency-banking',
};
function term(from: Dict, key: string) {
  return Object.hasOwn(from, key) ? from[key] : key;
}
export function normal(text: string, style: Style) {
  return text
    .normalize('NFKC')
    .replace(/"[^"]*"|#[a-f0-9]+|\b[a-z]+\b/gi, (word) => term(style.terms, word.toLowerCase()) || word)
    .trim()
    .replace(/\s+/g, ' ');
}

// A salutation can be the entire message or a prefix to a real request.
export function greeting(raw: string) {
  return /^(?:hi+|hey+|hello+|good (?:morning|afternoon|evening))(?: there)?(?=$|[\s,.!?])[\s,.!?]*/i.exec(
    raw,
  )?.[0];
}

// Keep the original case for user-supplied chart titles. This same wrapper
// applies to actions, layout and the adapter's local-command routing decision.
function stripIntro(text: string) {
  return text
    .trim()
    .replace(
      /^(?:(?:please|pls|plz|kindly|sure|ok(?:ay)?|yes|yeah|yep|now|then|also|instead|(?:can|could|would|will) (?:u|you))[\s,.!?]+){1,5}/i,
      '',
    );
}

function commandBody(text: string) {
  return stripIntro(text)
    .toLowerCase()
    .replace(/(?:[\s,]+(?:please|pls|plz|now|instead|thanks|again|this time)){0,3}[.!?\s]*$/, '');
}

const itemLimit =
  /^(?:only show top|show only top|limit (?:the (?:chart|graph|bars|items) )?to) (\d{1,2})(?: (?:items|rows|bars|points))?$/;
const maskFields =
  /^(?:mask|hide) (?:the )?(?:sensitive|private|customer|personal) (?:fields|information|details|data)$/;
const colorfulPalette =
  /^(?:use|apply|add) (?:a )?(?:colou?rful|multi-?colou?r|rainbow|vibrant) palette(?: (?:to|on|for) (?:all|every) (?:charts?|graphs?|widgets?))?$/;

// Only call this gate after finding an action. Display and render are also
// report verbs, so require a visual feature or an explicit existing target.
export function isDisplayCommand(original: string): boolean {
  const text = commandBody(original);
  if (
    /\b(?:where|group by|sort by|rank by|create a|custom widget)\b|(?:\band\b|\bthen\b|[,;])\s*(?:show|display|load|get|open|fetch|list|compare|calculate|find)\b/.test(
      text,
    )
  )
    return false;
  if (itemLimit.test(text) || maskFields.test(text) || colorfulPalette.test(text)) return true;
  if (
    /^(?:show|display) (?:the )?(?:data labels|labels|grid(?: ?lines)?|legend|area fill|smooth line)\b/.test(
      text,
    )
  )
    return true;
  if (
    /^(?:render|display) (?:it|(?:this|that)(?: (?:chart|graph|widget))?|the (?:current|last|latest) (?:chart|graph|widget)|(?:all|every) (?:charts?|graphs?|widgets?)) (?:as|in|with|using)\b/.test(
      text,
    )
  )
    return true;
  if (/^add (?:a |an )?(?:[a-z]+ ){1,6}gradient(?: (?:on|to|inside|across) .+)?$/.test(text))
    return !/\b(?:chart|graph|widget|report|table|with|for)\b.*\bgradient\b/.test(text);
  return /^(?:hide|remove|close|rename|retitle|reset|turn|enable|disable|make|switch|convert|use|change|apply|set|paint|colou?r|gradient|dark mode|light mode)\b/.test(
    text,
  );
}

// Split missing spaces only when the entire token belongs to a small display
// vocabulary. Unknown text, quoted identifiers and report names stay intact.
const displayTerms = new Set(
  (
    'show give display render make turn change set paint use apply color colour can could would you u please now ' +
    'all of the them this these those my our it in to with for as on into every each single one everything ' +
    'chart charts widget widgets graph graphs plot plots card cards tile tiles panel panels visual visuals'
  ).split(' '),
);

function expandDisplayWord(word: string, style: Style) {
  if (displayTerms.has(word) || Object.hasOwn(style.colors, word)) return word;
  const parts: (string | undefined)[] = [''];
  for (let end = 1; end <= word.length; end++) {
    for (let i = Math.max(0, end - 16); i < end; i++) {
      if (parts[i] === undefined) continue;
      const segment = term(style.terms, word.slice(i, end));
      if (!displayTerms.has(segment) && !Object.hasOwn(style.colors, segment)) continue;
      parts[end] = i ? parts[i] + ' ' + segment : segment;
      break;
    }
  }
  return parts[word.length] || word;
}

function commandText(raw: string, style: Style) {
  return commandBody(
    normal(
      raw
        .normalize('NFKC')
        .replace(/([a-z])[-_]+(?=[a-z])/gi, '$1 ')
        .replace(/\.{2,}/g, ' '),
      style,
    ).replace(/"[^"]*"|#[a-f0-9]+|\b[a-z]{4,64}\b/g, (word) =>
      /^[a-z]/.test(word) ? expandDisplayWord(word, style) : word,
    ),
  )
    .replace(/\s*(?:=>|->|:|→)\s*/g, ' ')
    .replace(/\b(?:widgts|wigdets|widgits|widjets|widgtes)\b/g, 'widgets')
    .replace(/\b(?:chrts|chrats)\b/g, 'charts')
    .replace(/\bgrphs\b/g, 'graphs');
}

export function declinedEdit(raw: string, style: Style) {
  const text = commandText(raw, style);
  return (
    /\b(?:not|never|don['’]?t|except|excluding|without|but)\b/.test(text) &&
    /\b(?:make|change|turn|set|paint|colou?r|all in|(?:widget|chart|graph|panel|tile|plot)s?)\b/.test(text) &&
    (/\b(?:colou?r|paint|gradient|palette)\b/.test(text) ||
      /#[a-f0-9]{3,6}\b/.test(text) ||
      text.split(/\W+/).some((word) => Object.hasOwn(style.colors, word)))
  );
}

// Only exact canvas-management requests bypass report selection. A customer
// instruction containing "all" can never clear a workspace.
export function layout(text: string): UiAction | undefined {
  const clean = commandBody(text);
  if (
    /^(?:remove|rmv|clear|empty|hide|close|delete|wipe|reset) (?:(?:all|every|the|my|these|visible|open|of|current) )*(?:widgets|widgts|wigdets|charts|cards|graphs|panels|canvas|dashboard|board|workspace|every widget|every chart)(?: (?:from|on|in) (?:the |my |this )?(?:canvas|board|dashboard|screen))?$/.test(
      clean,
    )
  )
    return {
      type: 'clear_board',
      label: 'Cleared the widgets. Your conversation and selection are unchanged.',
    };
  const dest = clean.match(
    /^(?:go to|jump to|take me to|navigate to|switch(?: over)? to|change to|open|move to|switch|load|show) (?:the )?(.+?)(?: tab| dashboard| workspace| view)?$/,
  )?.[1];
  if (dest && Object.hasOwn(sections, dest))
    return {
      type: 'switch_dashboard',
      dashboard_id: sections[dest],
      label: 'Opening ' + dest.toUpperCase() + '.',
    };
}

function resolveColor(value: string, colors: Dict) {
  if (Object.hasOwn(colors, value)) return colors[value];
  if (value.startsWith('#'))
    return value.length === 4
      ? '#' +
          value
            .slice(1)
            .split('')
            .map((x) => x + x)
            .join('')
      : value;
  if (!/^(?:rgba?|hsla?)\([\d%,.\s-]+\)$/.test(value) || !CSS.supports('color', value)) return '';
  const ctx = document.createElement('canvas').getContext('2d');
  if (!ctx) return '';
  ctx.fillStyle = value;
  if (ctx.fillStyle.startsWith('#')) return ctx.fillStyle;
  const parts = ctx.fillStyle.match(/\d+/g)?.slice(0, 3);
  return parts?.length === 3 ? '#' + parts.map((s) => Number(s).toString(16).padStart(2, '0')).join('') : '';
}

// Match a whole visual target, not a substring such as "all" in "all loans".
// Only this closed family of requests may style existing widgets ahead of retrieval.
function colorChange(
  text: string,
  name: string,
  color: string,
  active: Active[],
  style: Style,
): UiAction | undefined {
  const verb =
    /^(show|give|display|render|make|change|set|turn|paint|(?:re)?colou?r|tint|shade|apply|use|highlight|switch|dye)\s+/.exec(
      text,
    );
  const show = !!verb && /^(show|give|display|render)$/.test(verb[1]);
  text = text.replace(/ colou?r$/, '');
  let target = text.slice(verb?.[0].length ?? 0).replace(/^me /, '');
  if (target.endsWith(' ' + name)) {
    target = target
      .slice(0, -(name.length + 1))
      .replace(/ (?:to be|to|into|in|as|with|using)$/, '')
      .replace(/ (?:the )?colou?rs?$/, '');
  } else if (target.startsWith(name + ' ')) {
    target = target.slice(name.length + 1).replace(/^(?:to|for|on|across) /, '');
  } else if (target === name && verb && !show) {
    target = 'it';
  } else return;
  target = target
    .replace(/^(?:the )?colou?rs? (?:of|for|on) /, '')
    .replace(/ (?:on|in) (?:the |this |my )?(?:dashboard|canvas|board|screen|tab)$/, '')
    .trim();
  const all =
    /^(?:(?:all(?: of)?|every|each(?: of)?) )?(?:(?:the|my|our|these|those|visible|current|open) ){0,3}(widgets|charts|graphs|plots|cards|panels|tiles|visuals)$/.exec(
      target,
    );
  const every =
    /^(?:every|each|all)(?: single)? (widget|chart|graph|plot|card|panel|visual|tile|one)(?: of them)?$/.exec(
      target,
    );
  const noun = all?.[1] || every?.[1];
  const kind = noun
    ? /^(chart|graph|plot)/.test(noun)
      ? 'charts'
      : 'widgets'
    : /^(?:them|those|these|these ones|those ones)$/.test(target)
      ? 'previous'
      : /^(?:everything|all|(?:all |all of |each of )(?:them|those|these)|(?:them|these|those) all|(?:the )?(?:entire|whole) (?:dashboard|board|canvas))$/.test(
            target,
          )
        ? 'widgets'
        : undefined;
  const paint = { color, color_name: name };
  if (kind) {
    const subject = kind === 'previous' ? 'the previous selection' : 'all ' + kind;
    if (/^(?:mono|monochrome|gr[ae]yscale)$/.test(name))
      return {
        type: 'reset_colors',
        target_kind: kind,
        label: 'Reset colors for ' + subject,
      };
    return {
      type: 'set_all_colors',
      scope: 'all',
      target_ids: [],
      target_kind: kind,
      ...paint,
      label: 'Set ' + subject + ' to ' + name,
    };
  }
  if (
    /^(?:it|this|that|(?:the )?(?:current|last|latest)|(?:(?:the|this|that|current|last|latest|selected) ){0,2}(?:one|chart|graph|widget|panel|plot|card|tile|visual))$/.test(
      target,
    )
  )
    return {
      type: 'set_widget_color',
      scope: 'latest',
      target_ids: [],
      ...paint,
      label: 'Set the current widget to ' + name,
    };

  // "Show NPL in red" requests a report. "Paint NPL red" edits a visible tile.
  if (show || !verb || /\b(?:series|background|gradient|palette|bars?|lines?|donut|pie|table)\b/.test(target))
    return;
  const plural = /^(?:all|every|each) /.test(target);
  const key = target
    .replace(/^(?:(?:all(?: of)?|only|each|every) )?(?:the )?/, '')
    .replace(/ (?:widget|chart|graph|panel|plot|card|tile|visual)s?$/, '')
    .replace(/^"|"$/g, '')
    .toLowerCase();
  const byName = active.filter(
    (entry) => entry.title && normal(entry.title, style).replace(/[-_]/g, ' ') === key,
  );
  const ids = style.targets.find(([hint]) => hint === key)?.[1] || [];
  const tiles = byName.length ? byName : active.filter((entry) => ids.includes(entry.metric_id || entry.id));
  return {
    type: 'set_widget_color',
    scope: 'widgets',
    target_ids: plural || tiles.length === 1 ? tiles.map((tile) => tile.tile_id || tile.id) : [],
    label: 'Set the selected widget to ' + name,
    ...paint,
  };
}

export function actions(raw: string, style: Style, active: Active[]): UiAction[] {
  if (declinedEdit(raw, style)) return [];
  const text = commandBody(normal(raw, style));
  // Masking is one-way here. Showing a private profile always needs staff
  // authorization and a fresh server-side check.
  if (maskFields.test(text)) return [{ type: 'set_pii_mask', value: true }];
  const limit = itemLimit.exec(text);
  if (limit)
    return [
      {
        type: 'set_chart_option',
        option: 'topN',
        scope: 'latest',
        value: Math.max(1, Math.min(50, +limit[1])),
      },
    ];
  const result: UiAction[] = [];
  const all = /\b(?:all|every) (?:the )?(?:charts?|widgets?|graphs?|cards?|plots?)\b/.test(text);
  const selected = active.filter((item) => item.title && text.includes(item.title.toLowerCase()));
  const hints = style.targets.find(([hint]) => (' ' + text + ' ').includes(' ' + hint + ' '))?.[1] || [];
  const matches = selected.length
    ? selected
    : active.filter((item) => hints.includes(item.metric_id || item.id));
  const scope: Partial<UiAction> = all
    ? { scope: 'all' }
    : matches.length && !/^(?:show|plot|display|open|load|draw)\b/.test(text)
      ? { scope: 'widgets', target_ids: matches.map((m) => m.tile_id || m.id) }
      : { scope: 'latest' };
  if (
    /^(?:remove|close|hide) (?:it|(?:this|that|(?:the )?(?:last|latest|current))(?: (?:widget|chart|card|panel|graph|tile))?)$/.test(
      text,
    ) ||
    (matches.length &&
      /^(?:remove|close|hide)\b.*\b(?:chart|widget|card|panel|graph)$/.test(text) &&
      !/\b(?:legend|labels|grid|gridlines|series)\b/.test(text))
  )
    return [{ type: 'remove_widget', ...scope }];
  const title = stripIntro(raw).match(/^(?:rename|retitle) .+? (?:to|as) ["“]?([^"”]{1,96})["”]?$/i)?.[1];
  if (title) return [{ type: 'rename_widget', ...scope, value: title }];
  if (/^(?:enable|disable|turn on|turn off) (?:the )?animations?$/.test(text))
    return [
      {
        type: 'set_accessibility',
        key: 'reducedMotion',
        value: /^(?:disable|turn off)/.test(text),
      },
    ];
  if (colorfulPalette.test(text))
    return [
      {
        type: 'set_palette',
        scope: 'all',
        load_all: false,
        palette: ['#2563eb', '#059669', '#d97706', '#dc2626', '#7c3aed', '#0891b2', '#ea580c', '#be123c'],
      },
    ];
  const preset = Object.keys(style.presets).find(
    (k) => text.includes(k + ' gradient') || text.includes('gradient ' + k),
  );
  const multi = Object.keys(style.colors).filter((key) => /^[a-z]+ [a-z]+$/.test(key));
  const pattern = new RegExp(
    /#[\da-f]{3}(?:[\da-f]{3})?\b|(?:rgba?|hsla?)\([\d%,.\s-]+\)|/.source +
      (multi.length ? '\\b(?:' + multi.join('|') + ')\\b|' : '') +
      /\b[a-z]+\b/.source,
    'g',
  );
  const edit = commandText(raw, style);
  const values = [...edit.matchAll(pattern)]
    .map(([name]) => ({ name, color: resolveColor(name, style.colors) }))
    .filter(({ color }) => color)
    .slice(0, 16);
  const colors = preset ? style.presets[preset] : values.map(({ color }) => color);
  if (!preset && values.length === 1) {
    const color = colorChange(edit, values[0].name, values[0].color, active, style);
    if (color) return [color];
  }
  if (/\b(?:reset|clear|remove) (?:the |all )?(?:colors?|colours?|gradient|palette)\b/.test(text))
    result.push({ type: 'reset_colors', scope: 'all' });
  else if (
    colors.length &&
    !/\b(?:not|never|don't|red flags?|gold loans?|blue chips?|in the red|in the black)\b/.test(text) &&
    /\b(?:colou?r|paint|make|turn|set|gradient|palette|background|in|apply|change)\b/.test(text)
  ) {
    if (/\bbackground\b/.test(text)) result.push({ type: 'set_background', color: colors[0] });
    else if (colors.length > 1)
      result.push({
        type: /\bpalette\b/.test(text) && !preset ? 'set_palette' : 'set_gradient',
        palette: colors,
        direction: /\b(horizontal|vertical|diagonal)\b/.exec(text)?.[1] as UiAction['direction'],
        spread: /\bacross\b/.test(text) ? 'across' : /\binside\b/.test(text) ? 'inside' : undefined,
        ...scope,
      });
    else {
      const series = text.match(/\bseries (\d{1,2})\b/)?.[1];
      if (series && +series > 0)
        result.push({
          type: 'set_series_color',
          series_index: +series - 1,
          color: colors[0],
          ...scope,
        });
      else if (
        /^(?:show|display|plot|open|load|draw|give)\b/.test(edit) &&
        (edit.endsWith(' in ' + values[0].name) || edit.endsWith(' with ' + values[0].name))
      )
        result.push({
          type: 'set_widget_color',
          color: colors[0],
          scope: 'latest',
        });
    }
  }
  if (/^(?:make|turn|switch|convert|change|use|display|render)\b/.test(text)) {
    const kind = text.match(
      /\b(horizontal bar|stacked bar|combo|bar|line|donut|doughnut|pie|table|tabular(?: view)?)\b/,
    )?.[1];
    if (kind)
      result.push({
        type: 'set_chart_type',
        ...scope,
        chart_type: (/^(?:pie|doughnut)$/.test(kind)
          ? 'donut'
          : kind.startsWith('tabular')
            ? 'table'
            : kind.replace(' ', '-')) as UiAction['chart_type'],
      });
  }
  const options = {
    'data labels': 'showLabels',
    labels: 'showLabels',
    legend: 'showLegend',
    grid: 'showGrid',
    gridlines: 'showGrid',
    'grid lines': 'showGrid',
    'area fill': 'areaFill',
    'smooth line': 'smoothLine',
  } as const;
  for (const match of text.matchAll(
    /\b(show|display|hide|enable|disable|turn on|turn off) (?:the )?(data labels|labels|legend|grid ?lines|grid|area fill|smooth line)\b/g,
  )) {
    result.push({
      type: 'set_chart_option',
      ...scope,
      option: options[match[2] as keyof typeof options],
      value: /show|display|enable|turn on/.test(match[1]),
    });
  }
  if (/\b(?:full|half)[ -]width\b/.test(text))
    result.push({
      type: 'set_widget_size',
      size: /full[ -]width/.test(text) ? 'full' : 'half',
      ...scope,
    });
  if (/\b(?:dark|light) mode\b/.test(text))
    result.push({
      type: 'set_theme',
      value: /dark/.test(text) ? 'dark' : 'light',
    });
  if (/\b(?:high contrast|reduced motion)\b/.test(text))
    result.push({
      type: 'set_accessibility',
      key: /contrast/.test(text) ? 'highContrast' : 'reducedMotion',
      value: !/\b(?:disable|off|stop)\b/.test(text),
    });
  return result;
}

type Rank = [string, number][];
type Pair = { words: Record<string, number>; chars: Record<string, number> };
type Model = {
  stems: Dict;
  stop: string[];
  boards: Record<string, Record<string, Pair>>;
};

// Word and character weights are fitted in Python. Preserve literal report names
// and use confidence from absolute evidence, never the relative RRF score.
export function rankReports(catalog: Rank, query: string, key: string, model: Model): Rank {
  const labels = model?.boards[key];
  if (!labels || catalog[0]?.[1] >= 0.999) return catalog;
  const stop = new Set(model.stop);
  const terms = (
    query
      .slice(0, 900)
      .replaceAll('p&l', 'pnl')
      .match(/[a-z]+/g) || []
  )
    .filter((w) => w.length > 1 && !stop.has(w))
    .map((w) => term(model.stems, w))
    .slice(0, 48);
  const words = new Set(terms),
    chars = new Set<string>();
  for (const [i, s] of terms.entries()) {
    if (i) words.add(terms[i - 1] + ' ' + s);
    const padded = ' ' + s + ' ';
    for (let j = 0; j < s.length; j++) chars.add(padded.slice(j, j + 3));
  }
  const sorted = (list: Rank) =>
    list.filter((x) => x[1] > 0).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const vote = (features: Set<string>, channel: keyof Pair) =>
    sorted(
      catalog.map(([id]) => {
        const weights = labels[id][channel];
        let score = 0;
        for (const f of features) if (Object.hasOwn(weights, f)) score += weights[f];
        return [id, score];
      }),
    );
  const wordRanks = vote(words, 'words'),
    charRanks = vote(chars, 'chars');
  const scores = new Map(catalog),
    totals = new Map<string, number>();
  for (const [coef, list] of [
    [(catalog[0]?.[1] ?? 0) >= 0.7 ? 1.5 : 0.65, catalog],
    [1, wordRanks.filter(([, v]) => v >= 0.2 * wordRanks[0][1])],
    [0.8, charRanks.filter(([, v]) => v >= 0.2 * charRanks[0][1])],
  ] as const) {
    let pos = 0,
      last = -1;
    for (const [i, [id, s]] of list.entries()) {
      if (s <= 0) continue;
      if (s !== last) pos = i + 1;
      last = s;
      totals.set(id, (totals.get(id) || 0) + coef / (10 + pos));
    }
  }
  const leader = wordRanks[0]?.[0];
  if (leader && leader === charRanks[0]?.[0]) {
    const unique = [...new Set(terms)];
    const matched = unique.filter((t) => labels[leader].words[t] >= 0.3).length;
    if (matched >= 2 && matched >= unique.length / 2) {
      const margin = Math.min(...[wordRanks, charRanks].map((r) => 1 - (r[1]?.[1] || 0) / r[0][1]));
      const signal = 0.49 + (0.24 * matched) / unique.length + 0.19 * margin;
      scores.set(leader, Math.max(scores.get(leader) || 0, signal));
    }
  }
  const fused = sorted([...totals]);
  return fused.length ? fused.map(([id]) => [id, scores.get(id) || 0]) : catalog;
}
