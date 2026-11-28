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
      const specs = [...new Set(models.map(({ provider, id }) => `${provider}/${id}`))].sort();
      const keep = `Keep current: ${current}`;
      const choices = [keep, ...['inherit', ...specs].filter(spec => spec !== current)];
      const choice = await ctx.ui.select(setup.title, choices);
      if (choice === undefined) {
        ctx.ui.notify(setup.cancelled, 'info');
      } else if (choice === keep) {
        ctx.ui.notify(`${setup.label} model unchanged: ${current}`, 'info');
      } else {
        if (!choices.includes(choice)) throw new Error('Select a listed model.');
        const saved = await preference(choice);
        ctx.ui.notify(`${setup.label} model saved: ${saved}`, 'info');
      }
    } catch (error) {
      ctx.ui.notify(`${setup.label} setup: ${error.message ?? error}`, 'error');
    }
    return { action: 'handled' };
  });
}
