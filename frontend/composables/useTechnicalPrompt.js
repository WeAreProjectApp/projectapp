/**
 * Prompt for IA to fill the proposal JSON key `technicalDocument` (detalle técnico).
 * Separate from the commercial proposal prompt (useSellerPrompt).
 */
import { ref } from 'vue';
import prompts from '../../contracts/proposal-editor-prompts.json' with { type: 'json' };

const DEFAULT_PROMPT = prompts.technical.join('\n');

const STORAGE_KEY = 'projectapp-technical-prompt-override';

export function useTechnicalPrompt() {
  const promptText = ref(DEFAULT_PROMPT);
  const isEditing = ref(false);

  function loadSavedPrompt() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) promptText.value = saved;
    } catch (_e) { /* ignore */ }
  }

  function savePrompt(text) {
    promptText.value = text;
    try {
      localStorage.setItem(STORAGE_KEY, text);
    } catch (_e) { /* ignore */ }
  }

  function resetPrompt() {
    promptText.value = DEFAULT_PROMPT;
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch (_e) { /* ignore */ }
  }

  function copyPrompt() {
    if (typeof navigator !== 'undefined' && navigator.clipboard) {
      return navigator.clipboard.writeText(promptText.value);
    }
    return Promise.resolve();
  }

  function downloadPrompt() {
    const blob = new Blob([promptText.value], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'prompt-detalle-tecnico.md';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  return {
    promptText,
    isEditing,
    DEFAULT_PROMPT,
    loadSavedPrompt,
    savePrompt,
    resetPrompt,
    copyPrompt,
    downloadPrompt,
  };
}
