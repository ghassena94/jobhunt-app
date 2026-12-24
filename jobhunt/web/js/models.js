// The model choice, shared by Settings and the setup page: one <option> per model the chosen provider offers.
import { esc } from './util.js';

const MODEL_NOTE = { 'claude-fable-5-2': 'most capable (default)', 'claude-opus-5-5': 'strong, lower cost', 'claude-sonnet-5-5': 'fast, lower cost', 'claude-haiku-5-5': 'fastest, lowest cost',
  'gpt-6.2-sol': 'everyday work (default)', 'gpt-6.3-astra': 'most capable, uses more of your plan', 'gpt-6-luna': 'fast, also on Free and Go' };

export function modelOptions(settings) {
  return settings.models.map(m => `<option value="${esc(m)}" ${m === settings.model ? 'selected' : ''}>${esc(m)} — ${esc(MODEL_NOTE[m] || '')}</option>`).join('');
}
