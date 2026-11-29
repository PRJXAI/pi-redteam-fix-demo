// Handle interactive setup locally before Pi expands the workflow prompt.
const setups = {
  '/fixes setup': {
    title: 'Model for remediation and report-review workers',
    key: 'model',
    command: 'model',
    label: 'Fixes',
    cancelled: 'Fixes setup cancelled. Model unchanged.',
  },
  '/redteam setup': {
    title: 'Model for offensive assessment workers',
    key: 'redteam_model',
    command: 'redteam-model',
    label: 'Redteam',
    cancelled: 'Redteam setup cancelled. Model unchanged.',
  },
};

// Pi's thinking levels, the same set the per-run model overrides pi-subagents resolves
// when it splits a `:level` suffix off a saved model.
const THINKING_LEVELS = ['off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'];

function supportedLevels(model) {
  if (!model)
    return THINKING_LEVELS.filter((level) => level !== 'max');
  if (model.reasoning === false)
    return ['off'];
  if (!model.thinkingLevelMap)
    return THINKING_LEVELS.filter((level) => level !== 'max');
  return THINKING_LEVELS.filter((level) => {
    const mapped = model.thinkingLevelMap?.[level];
    if (mapped === null)
      return false;
    if (level === 'xhigh' || level === 'max')
      return mapped !== undefined;
    return true;
  });
}

export default function fixesPicker(pi) {
  pi.on('input', async (event, ctx) => {
    if (ctx.mode !== 'tui' || event.source !== 'interactive') return;
    const command = event.text.trim().replace(/[ \t]+/g, ' ');
    if (!Object.hasOwn(setups, command)) return;
    const setup = setups[command];

    const preference = async (value) => {
      const args = value === undefined ? [setup.command] : [setup.command, value];
      const result = await pi.exec('python3', ['.pi/skills/fix-delivery/scripts/run.py', ...args], { cwd: ctx.cwd });
      if (result.code !== 0) throw new Error(result.stderr.trim() || `Could not access the workspace ${setup.key.replace('_', ' ')}.`);
      return JSON.parse(result.stdout)[setup.key] ?? 'inherit';
    };
    try {
      if (!ctx.isProjectTrusted()) throw new Error('Open setup in the trusted review workspace.');
      const current = await preference();
      const models = ctx.scopedModels.length ? ctx.scopedModels.map(entry => entry.model) : ctx.modelRegistry.getAvailable();
      const bySpec = new Map();
      for (const model of models)
        bySpec.set(`${model.provider}/${model.id}`, model);
      const specs = [...bySpec.keys()].sort();
      const keep = `Keep current: ${current}`;
      const choices = [keep, ...['inherit', ...specs].filter(spec => spec !== current)];
      const choice = await ctx.ui.select(setup.title, choices);
      if (choice === undefined) {
        ctx.ui.notify(setup.cancelled, 'info');
      } else if (choice === keep) {
        ctx.ui.notify(`${setup.label} model unchanged: ${current}`, 'info');
      } else {
        if (!choices.includes(choice)) throw new Error('Select a listed model.');
        let spec = choice;
        if (choice !== 'inherit' && bySpec.get(choice)?.reasoning !== false) {
          const levels = ['default', ...supportedLevels(bySpec.get(choice))];
          const level = await ctx.ui.select(`${setup.title} — thinking level`, levels);
          if (level === undefined) {
            ctx.ui.notify(setup.cancelled, 'info');
            return { action: 'handled' };
          }
          if (!levels.includes(level)) throw new Error('Select a listed thinking level.');
          if (level !== 'default') spec = `${choice}:${level}`;
        }
        const saved = await preference(spec);
        ctx.ui.notify(`${setup.label} model saved: ${saved}`, 'info');
      }
    } catch (error) {
      ctx.ui.notify(`${setup.label} setup: ${error.message ?? error}`, 'error');
    }
    return { action: 'handled' };
  });
}
